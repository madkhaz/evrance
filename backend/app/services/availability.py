"""
Finds when a currently-busy connector will become free again — checks
BOTH real sources: an active reservation's end_time, and an
admin-simulated busy_until — whichever applies. Extracted here so the
map endpoint and the station-suggestion endpoint always agree on the
same real "free at" time for a given connector, rather than each
computing it separately.
"""
from sqlalchemy.orm import Session

from app.models.models import Connector, Reservation, OccupationState


def reserved_until_for(connector: Connector, db: Session):
    """Returns None if the connector isn't currently busy (occupe/reserve)."""
    if connector.current_occupation not in (OccupationState.RESERVE, OccupationState.OCCUPE):
        return None

    reservation = db.query(Reservation).filter(
        Reservation.connector_id == connector.id,
        Reservation.status == "confirmed",
    ).order_by(Reservation.end_time.asc()).first()
    if reservation:
        return reservation.end_time

    return connector.busy_until
