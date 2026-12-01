"""
Single endpoint the Flutter map screen calls: returns BOTH official
IRVE stations and verified P2P home chargers as one list, distinguished
by station_type so the app can pin them differently (e.g. a house icon
vs a standard charger icon) but plot them on the same map.

Home chargers only appear once approval_status == verified — pending
listings stay invisible to other users until moderated.

Also handles BUSY-PERIOD EXPIRY lazily: there's no background job, so
each time this endpoint is called:
  - any connector marked "reserve" whose backing REAL reservation's
    end_time has passed gets freed back to "libre" (reservation marked
    "completed")
  - any connector whose ADMIN-SIMULATED busy period (busy_until, set
    via /connectors/{id}/simulate) has passed also gets freed back to
    "libre"
This keeps the map accurate without needing a scheduler, for both real
and simulated busy states.
"""
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models.models import Station, StationType, ApprovalStatus, Connector, Reservation, OccupationState
from app.schemas.schemas import MapStation, MapConnector
from app.api.home_chargers import CHARGER_TYPE_FIELDS
from app.services.region_lookup import nearest_region, DEFAULT_PUBLIC_DOMAIN
from app.services.availability import reserved_until_for
from app.inference.station_demand import station_demand

router = APIRouter(prefix="/stations", tags=["stations"])


def _charger_type_of(conn) -> str:
    for type_name, field in CHARGER_TYPE_FIELDS.items():
        if getattr(conn, field):
            return type_name
    return "type_2"


def _expire_past_reservations(db: Session):
    """Frees any connector whose active reservation's end_time has
    passed, and marks that reservation completed. Also frees any
    connector whose admin-simulated busy_until has passed. Called at
    the top of every /stations/map request."""
    now = datetime.utcnow()

    expired_reservations = db.query(Reservation).filter(
        Reservation.status == "confirmed",
        Reservation.end_time <= now,
    ).all()
    for reservation in expired_reservations:
        reservation.status = "completed"
        connector = db.query(Connector).get(reservation.connector_id)
        if connector and connector.current_occupation == OccupationState.RESERVE:
            connector.current_occupation = OccupationState.LIBRE
            connector.busy_until = None

    expired_simulated = db.query(Connector).filter(
        Connector.busy_until.isnot(None),
        Connector.busy_until <= now,
    ).all()
    for connector in expired_simulated:
        connector.current_occupation = OccupationState.LIBRE
        connector.busy_until = None

    if expired_reservations or expired_simulated:
        db.commit()


def _reserved_until_for(connector: Connector, db: Session):
    """Thin wrapper kept for call-site compatibility — the real logic
    now lives in app/services/availability.py so it's shared with the
    station-suggestion endpoint."""
    return reserved_until_for(connector, db)


def _to_map_station(station: Station, db: Session, at: Optional[datetime] = None) -> MapStation:
    d = station_demand(station, at) or {}
    return MapStation(
        demand_weight=d.get("demand_weight"),
        demand_index=d.get("demand_index"),
        demand_level=d.get("demand_level"),
        demand_label=d.get("demand_label"),
        id=station.id,
        nom_station=station.nom_station,
        station_type=station.station_type.value if hasattr(station.station_type, "value") else station.station_type,
        owner_id=station.owner_id,
        # fallback for any station created before region/demand_domain
        # existed on the model — computed live rather than showing null
        region=station.region or nearest_region(station.latitude, station.longitude),
        demand_domain=station.demand_domain or DEFAULT_PUBLIC_DOMAIN,
        latitude=station.latitude,
        longitude=station.longitude,
        gratuit=station.gratuit,
        price_per_kwh=station.price_per_kwh,
        condition_acces=station.condition_acces,
        connectors=[
            MapConnector(
                id=c.id,
                charger_type=_charger_type_of(c),
                puissance_nominale=c.puissance_nominale,
                current_occupation=c.current_occupation.value if c.current_occupation else None,
                reserved_until=_reserved_until_for(c, db),
                ocpp_charge_point_id=c.ocpp_charge_point_id,
            )
            for c in station.connectors
        ],
    )


@router.get("/map", response_model=List[MapStation])
def get_map_stations(
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    radius_km: float = Query(5.0, description="Bounding-box radius in km"),
    include_home_chargers: bool = True,
    at: Optional[datetime] = Query(None, description="time for the demand forecast (default now)"),
    db: Session = Depends(get_db),
):
    _expire_past_reservations(db)

    q = db.query(Station).filter((Station.is_hidden.is_(None)) | (Station.is_hidden == False))  # noqa: E712

    if include_home_chargers:
        q = q.filter(
            (Station.station_type == StationType.PUBLIC_IRVE) |
            (
                (Station.station_type == StationType.HOME_CHARGER) &
                (Station.approval_status == ApprovalStatus.VERIFIED)
            )
        )
    else:
        q = q.filter(Station.station_type == StationType.PUBLIC_IRVE)

    if lat is not None and lon is not None:
        deg = radius_km / 111.0  # ~1 deg latitude ~= 111km; swap for PostGIS ST_DWithin at scale
        q = q.filter(
            Station.latitude.between(lat - deg, lat + deg),
            Station.longitude.between(lon - deg, lon + deg),
        )

    return [_to_map_station(s, db, at) for s in q.all()]
