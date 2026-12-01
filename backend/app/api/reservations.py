from datetime import datetime, timedelta
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import User, Reservation, Connector, Station, OccupationState, Vehicle, StationType
from app.schemas.schemas import ReservationCreate, ReservationOut
from app.services.pricing_resolver import resolve_price_per_kwh
from app.services.access import is_restricted, RESTRICTED_MESSAGE
from app.services.charging_time import estimate_charging_minutes
from app.services.priority import weighting_mode, priority_rank, MAX_WAIT_MINUTES
from app.inference.demand_service import record_real_activity
from app.ocpp_csms.csms import get_connected_charge_point, build_peak_cap_profile

router = APIRouter(prefix="/reservations", tags=["reservations"])


def _to_out(reservation: Reservation, db: Session) -> ReservationOut:
    station = db.query(Station).get(reservation.station_id)
    vehicle = db.query(Vehicle).get(reservation.vehicle_id) if reservation.vehicle_id else None
    return ReservationOut(
        id=reservation.id,
        station_id=reservation.station_id,
        station_name=station.nom_station if station else "Unknown station",
        connector_id=reservation.connector_id,
        start_time=reservation.start_time,
        end_time=reservation.end_time,
        status=reservation.status,
        battery_pct_at_reservation=reservation.battery_pct_at_reservation,
        target_pct=reservation.target_pct,
        energy_needed_kWh=reservation.energy_needed_kWh,
        is_peak_hour=reservation.is_peak_hour,
        price_per_kwh_used=reservation.price_per_kwh_used,
        total_cost=reservation.total_cost,
        vehicle_make=vehicle.make if vehicle else None,
        vehicle_model=vehicle.model if vehicle else None,
        estimated_duration_minutes=reservation.estimated_duration_minutes,
    )


@router.post("", response_model=ReservationOut, status_code=201)
async def create_reservation(payload: ReservationCreate, user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).get(user_id)
    if not user:
        raise HTTPException(404, "User not found")

    connector = db.query(Connector).get(payload.connector_id)
    if not connector:
        raise HTTPException(404, "Connector not found")

    station = db.query(Station).get(payload.station_id)
    if not station:
        raise HTTPException(404, "Station not found")
    if is_restricted(station):
        raise HTTPException(403, RESTRICTED_MESSAGE)

    # A connector already marked occupe/reserve is not automatically
    # bookable — but it is no longer a flat rejection for everyone.
    # First, auto-clear a busy period that's already expired (real
    # reservation end_time passed, or admin-simulated busy_until
    # passed) — a PAST busy state should never block a NEW booking.
    now = datetime.utcnow()
    queued_start_time = None  # set below if this booking queues behind a busy connector
    if connector.current_occupation in (OccupationState.OCCUPE, OccupationState.RESERVE):
        backing_reservation = db.query(Reservation).filter(
            Reservation.connector_id == connector.id,
            Reservation.status == "confirmed",
        ).order_by(Reservation.end_time.asc()).first()

        still_busy = False
        busy_until = None
        if backing_reservation and backing_reservation.end_time > now:
            still_busy = True
            busy_until = backing_reservation.end_time
        elif connector.busy_until and connector.busy_until > now:
            still_busy = True
            busy_until = connector.busy_until
        elif not backing_reservation and not connector.busy_until:
            # busy with no known end time at all (e.g. set manually with
            # no duration) — treat as still busy, can't prove otherwise
            still_busy = True

        if still_busy:
            # REAL PREEMPTION BETWEEN RANKED CATEGORIES: if what's
            # currently blocking this connector is itself just a future
            # QUEUED reservation (not an active, currently-in-progress
            # charging session — that can never be bumped, it's
            # physically happening) made by a LOWER-ranked user, a
            # higher-ranked new request can bump it and take that
            # earlier slot instead. Two requests of EQUAL rank (e.g.
            # two emergency vehicles, or two regular low-battery
            # requests) never bump each other — first-come-first-served
            # stands, exactly as it always has.
            bumped = False
            if backing_reservation and backing_reservation.start_time > now:
                holder = db.query(User).get(backing_reservation.user_id)
                holder_rank = priority_rank(holder.priority_category if holder else None)
                requester_rank = priority_rank(user.priority_category)
                if requester_rank > holder_rank:
                    backing_reservation.status = "bumped"
                    db.commit()
                    bumped = True

            if bumped:
                # Re-check: is anything ELSE still actually blocking
                # (a genuinely active session, or another confirmed
                # reservation left behind)? In the common case nothing
                # is, and the connector is simply free for this booking.
                remaining = db.query(Reservation).filter(
                    Reservation.connector_id == connector.id,
                    Reservation.status == "confirmed",
                ).order_by(Reservation.end_time.asc()).first()
                if remaining and remaining.end_time > now:
                    queued_start_time = max(payload.start_time, remaining.end_time)
                elif connector.busy_until and connector.busy_until > now:
                    queued_start_time = max(payload.start_time, connector.busy_until)
                else:
                    connector.current_occupation = OccupationState.LIBRE
                    connector.busy_until = None
                    db.commit()
                    queued_start_time = payload.start_time
            else:
                # No preemption — fall back to the existing queue-or-reject
                # rule from the earlier priority change.
                wait_minutes = ((busy_until - now).total_seconds() / 60.0) if busy_until else None
                mode = weighting_mode(user.priority_category, payload.battery_pct_at_reservation)
                can_queue = (
                    mode == "reliability"
                    and busy_until is not None
                    and wait_minutes is not None
                    and 0 <= wait_minutes <= MAX_WAIT_MINUTES
                )

                if can_queue:
                    # Real queue-jump: this reservation starts right when the
                    # connector actually frees up, never overlapping the
                    # current occupant, regardless of the time the user asked
                    # for (a normal reservation still uses their real
                    # requested time if it's already later than that).
                    queued_start_time = max(payload.start_time, busy_until)
                else:
                    until_str = f" until {busy_until.strftime('%H:%M on %d/%m')}" if busy_until else ""
                    raise HTTPException(
                        400,
                        f"This station is currently busy{until_str} — "
                        f"you can reserve it once that ends."
                    )
        else:
            # expired busy period — clear it so this and future
            # requests see it as free
            connector.current_occupation = OccupationState.LIBRE
            connector.busy_until = None
            if backing_reservation:
                backing_reservation.status = "completed"
            db.commit()

    # The real start time this booking actually uses — either the
    # user's own requested time (normal case), or the queued time just
    # computed above (priority/low-battery booking on a busy connector).
    effective_start_time = queued_start_time or payload.start_time

    # One active reservation at a time per user — must cancel the
    # existing one before booking another.
    existing = db.query(Reservation).filter(
        Reservation.user_id == user_id,
        Reservation.status == "confirmed",
    ).first()
    if existing:
        raise HTTPException(
            400,
            f"You already have an active reservation (id {existing.id}) — "
            f"cancel it before booking another."
        )

    # Which vehicle's real battery capacity to use — supports users
    # with more than one car. Defaults to the primary vehicle (or the
    # legacy User.battery_capacity_kWh field) if none specified.
    if payload.vehicle_id is not None:
        vehicle = db.query(Vehicle).filter(
            Vehicle.id == payload.vehicle_id, Vehicle.owner_id == user_id
        ).first()
        if not vehicle:
            raise HTTPException(404, "Vehicle not found or not owned by this user")
        battery_capacity = vehicle.battery_capacity_kWh
        vehicle_id = vehicle.id
    else:
        primary = db.query(Vehicle).filter(
            Vehicle.owner_id == user_id, Vehicle.is_primary == True  # noqa: E712
        ).first()
        battery_capacity = primary.battery_capacity_kWh if primary else user.battery_capacity_kWh
        vehicle_id = primary.id if primary else None

    energy_needed = battery_capacity * (
        (payload.target_pct - payload.battery_pct_at_reservation) / 100.0
    )
    energy_needed = max(energy_needed, 0.0)  # guard against target <= current

    # REAL charging duration — not a fixed 1-hour slot. Uses the real
    # power taper above 80% SoC (see app/services/charging_time.py),
    # so e.g. 80% -> 100% genuinely takes longer than 20% -> 40% even
    # though both are the same number of percentage points / kWh.
    # This is the backend's authoritative end_time — whatever the
    # client sent for end_time is not used.
    estimated_minutes = estimate_charging_minutes(
        battery_capacity_kWh=battery_capacity,
        current_pct=payload.battery_pct_at_reservation,
        target_pct=payload.target_pct,
        connector_power_kw=connector.puissance_nominale,
    )
    computed_end_time = effective_start_time + timedelta(minutes=max(estimated_minutes, 1.0))

    # Real French TOU + demand-scaled pricing — shared logic (see
    # app/services/pricing_resolver.py), also used by the station
    # suggestion endpoint so both features always agree on price.
    price_used, peak, demand_used_for_pricing = resolve_price_per_kwh(
        station, connector, effective_start_time
    )
    total_cost = round(price_used * energy_needed, 2) if price_used is not None else None

    reservation = Reservation(
        user_id=user_id,
        station_id=payload.station_id,
        connector_id=payload.connector_id,
        vehicle_id=vehicle_id,
        start_time=effective_start_time,
        end_time=computed_end_time,
        battery_pct_at_reservation=payload.battery_pct_at_reservation,
        target_pct=payload.target_pct,
        energy_needed_kWh=round(energy_needed, 2),
        is_peak_hour=peak,
        price_per_kwh_used=price_used,
        total_cost=total_cost,
        estimated_duration_minutes=estimated_minutes,
    )
    db.add(reservation)

    # Mark the connector reserved immediately so it shows up (red pin) on
    # the map right away. Simplification for this project: this happens
    # the instant the booking is made, regardless of how far in the future
    # start_time is, and there's no background job to auto-release it once
    # end_time passes — a real OCPP-integrated system would instead flip
    # this from a live StatusNotification / reservation-expiry job. Use
    # the /reservations/{id}/cancel endpoint below to free it manually.
    connector.current_occupation = OccupationState.RESERVE

    db.commit()
    db.refresh(reservation)

    # Send a REAL OCPP 1.6 ReserveNow command if this connector has a
    # live OCPP WebSocket connection (see app/ocpp_csms/). Best-effort:
    # most connectors in this project have no real/simulated charge
    # point connected, so this silently does nothing for those — the
    # DB-level reservation above is what the app actually relies on.
    # Connect scripts/simulate_charge_point.py to a connector's
    # ocpp_charge_point_id to see this actually fire.
    if connector.ocpp_charge_point_id:
        cp = await get_connected_charge_point(connector.ocpp_charge_point_id)
        if cp:
            try:
                await cp.send_reserve_now(
                    connector_id=1,  # OCPP connector numbering is 1-based per charge point
                    expiry_iso=computed_end_time.isoformat(),
                    id_tag=str(user_id),
                    reservation_id=reservation.id,
                )
            except Exception:
                pass  # charge point rejected/timed out — DB reservation still stands

            # PEAK-HOUR POWER CAPPING: this is the mechanism that actually
            # ACTS on peak shifting, not just charges more for it. A real
            # OCPP 1.6 SetChargingProfile command caps this connector's
            # power to 50% of nominal for the duration of a peak-hour
            # booking, genuinely reducing grid load during the busy
            # window — separate from (and in addition to) the TOU price
            # nudge shown to the driver.
            if peak:
                try:
                    profile = build_peak_cap_profile(
                        profile_id=reservation.id,
                        connector_power_kw=connector.puissance_nominale,
                        cap_fraction=0.5,
                    )
                    await cp.send_set_charging_profile(connector_id=1, charging_profile=profile)
                except Exception:
                    pass  # charge point rejected/timed out — reservation still stands, uncapped

    # Feed this REAL reservation into the demand time series automatically
    # — this is what lets the model learn from actual app usage, not just
    # the original historical Advenir data. Best-effort: a failure here
    # (e.g. station has no region yet) never blocks the reservation itself.
    if station.region and station.demand_domain:
        try:
            record_real_activity(station.region, station.demand_domain, effective_start_time)
        except Exception:
            pass

    return _to_out(reservation, db)


@router.get("/mine", response_model=List[ReservationOut])
def list_my_reservations(user_id: int, db: Session = Depends(get_db)):
    reservations = db.query(Reservation).filter(
        Reservation.user_id == user_id
    ).order_by(Reservation.start_time.desc()).all()
    return [_to_out(r, db) for r in reservations]


@router.post("/{reservation_id}/cancel", response_model=ReservationOut)
def cancel_reservation(reservation_id: int, db: Session = Depends(get_db)):
    reservation = db.query(Reservation).get(reservation_id)
    if not reservation:
        raise HTTPException(404, "Reservation not found")

    reservation.status = "cancelled"

    connector = db.query(Connector).get(reservation.connector_id)
    if connector:
        connector.current_occupation = OccupationState.LIBRE

    db.commit()
    db.refresh(reservation)
    return _to_out(reservation, db)
