"""
Suggests the best available stations, ranked by a real combination of
distance, price, and (when relevant) wait time — not just "nearest" or
just "cheapest" alone.

Three real weighting tiers for distance vs price (see
app/services/priority.py):
  - Low battery, or self-declared priority status -> RELIABILITY mode,
    distance weighted more heavily
  - High battery -> PRICE mode, price weighted more heavily
  - Everything in between, or no battery given -> BALANCED, equal weight

BUSY STATIONS — real inclusion rule:
A connector that's currently busy is NOT automatically excluded. If it
becomes free again within MAX_WAIT_MINUTES (default 60 — "a small
interval like 1 hour"), it's still included, but with a real wait-time
penalty added to its score (see WAIT_PENALTY_WEIGHT below), and the
response tells the app exactly when it becomes available
(available_at) so the driver can see "busy until HH:MM" rather than
the station just silently disappearing from the list. A connector
busy for longer than MAX_WAIT_MINUTES, or with no known free time, is
excluded — recommending a station with an unknown or long wait isn't
useful.
"""
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.models.models import Station, StationType, ApprovalStatus, User, OccupationState
from app.services.geo import haversine_km
from app.services.pricing_resolver import resolve_price_per_kwh
from app.inference.station_demand import station_demand
from app.services.priority import weights_for, weighting_mode, reason_for, MAX_WAIT_MINUTES
from app.services.availability import reserved_until_for
from app.services.access import is_restricted

router = APIRouter(prefix="/stations", tags=["stations"])

# A busy connector is still worth suggesting if it frees up soon — but
# "soon" needs a real limit, or a station busy for the rest of the day
# would still show up. 60 minutes matches the "small interval like 1hr"
# requirement directly.
# Kept as a plain constant reference for the module docstring above —
# the real value now lives in app/services/priority.py so both this
# file and reservations.py agree on it.

# How much a minute of waiting counts against a station's score,
# relative to the normalised (0-1) distance/price terms. A connector
# with the maximum tolerated wait (60 min) adds a 0.4 penalty — enough
# to meaningfully push it down the ranking below an available station
# of similar distance/price, without excluding it outright the way the
# old logic did.
WAIT_PENALTY_WEIGHT = 0.4


@router.get("/suggest")
def suggest_best_stations(
    lat: float,
    lon: float,
    user_id: Optional[int] = None,
    current_battery_pct: Optional[float] = Query(None, ge=0, le=100),
    limit: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
):
    """
    Returns up to `limit` stations, ranked best-first by a weighted
    combination of real distance (km, haversine), real price (€/kWh,
    the same resolve_price_per_kwh() used at actual booking time), and
    — for busy-but-soon-available connectors — a real wait-time
    penalty. See the module docstring for the exact rule.
    """
    priority_category = None
    if user_id is not None:
        user = db.query(User).get(user_id)
        if user:
            priority_category = user.priority_category

    weights = weights_for(priority_category, current_battery_pct)
    mode = weighting_mode(priority_category, current_battery_pct)
    reason = reason_for(priority_category, current_battery_pct)

    stations = db.query(Station).filter((Station.is_hidden.is_(None)) | (Station.is_hidden == False)).filter(  # noqa: E712
        (Station.station_type == StationType.PUBLIC_IRVE) |
        ((Station.station_type == StationType.HOME_CHARGER) &
         (Station.approval_status == ApprovalStatus.VERIFIED))
    ).all()

    now = datetime.utcnow()
    candidates = []
    for station in stations:
        if is_restricted(station):
            continue  # 'Accès réservé' points are not offered to the public
        # Pick the best usable connector at this station: prefer an
        # available one; if none are available, consider the busy one
        # that frees up soonest (only if within MAX_WAIT_MINUTES).
        best_connector = None
        best_wait_minutes = 0.0
        best_available_at = None

        for c in station.connectors:
            if c.current_occupation == OccupationState.LIBRE:
                if best_connector is None or best_wait_minutes > 0:
                    best_connector, best_wait_minutes, best_available_at = c, 0.0, None
                continue

            free_at = reserved_until_for(c, db)
            if free_at is None:
                continue  # busy with no known end time — can't include it
            wait_minutes = (free_at - now).total_seconds() / 60.0
            if wait_minutes < 0 or wait_minutes > MAX_WAIT_MINUTES:
                continue  # already expired (lazy-expiry hasn't run yet) or too long a wait

            if best_connector is None or (best_wait_minutes > 0 and wait_minutes < best_wait_minutes):
                best_connector, best_wait_minutes, best_available_at = c, wait_minutes, free_at

        if best_connector is None:
            continue

        distance_km = haversine_km(lat, lon, station.latitude, station.longitude)
        price, is_peak, _ = resolve_price_per_kwh(station, best_connector, now)
        if price is None:
            continue  # can't rank a station with no resolvable price

        candidates.append({
            "station_id": station.id,
            "station_name": station.nom_station,
            "station_type": station.station_type.value,
            "connector_id": best_connector.id,
            "distance_km": round(distance_km, 2),
            "price_per_kwh": round(price, 4),
            "is_peak_hour": is_peak,
            "is_available_now": best_wait_minutes == 0,
            "wait_minutes": round(best_wait_minutes, 1),
            "available_at": best_available_at.isoformat() if best_available_at else None,
            # forecast demand (per-station LSTM); it already acts on the score through the price
            **{k: v for k, v in (station_demand(station, now) or {}).items() if k != "demand_source"},
        })

    if not candidates:
        return {"weighting_mode": mode, "weights_used": weights, "reason": reason, "suggestions": []}

    max_distance = max(c["distance_km"] for c in candidates) or 1.0
    max_price = max(c["price_per_kwh"] for c in candidates) or 1.0

    for c in candidates:
        norm_distance = c["distance_km"] / max_distance
        norm_price = c["price_per_kwh"] / max_price
        norm_wait = c["wait_minutes"] / MAX_WAIT_MINUTES  # 0 if available now
        base_score = weights["distance"] * norm_distance + weights["price"] * norm_price
        wait_penalty = WAIT_PENALTY_WEIGHT * norm_wait
        c["score"] = round(base_score + wait_penalty, 4)

    candidates.sort(key=lambda c: c["score"])  # lower score = better

    return {
        "weighting_mode": mode,  # "reliability" | "price" | "balanced"
        "weights_used": weights,
        "reason": reason,
        "max_wait_minutes": MAX_WAIT_MINUTES,
        "priority_applied": mode == "reliability",  # backward compatibility
        "suggestions": candidates[:limit],
    }
