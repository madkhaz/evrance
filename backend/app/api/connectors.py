"""
Simulation endpoint — lets you manually set a connector's occupancy and
state, standing in for a real OCPP StatusNotification message from
actual hardware. This is what makes it possible to demo/test "station
becomes busy" or "station goes offline" scenarios without a physical
charge point.
"""
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import Connector, OccupationState, PdcState
from app.schemas.schemas import ConnectorSimulateUpdate

router = APIRouter(prefix="/connectors", tags=["simulation"])


@router.patch("/{connector_id}/simulate")
def simulate_connector_status(connector_id: int, payload: ConnectorSimulateUpdate,
                               db: Session = Depends(get_db)):
    connector = db.query(Connector).get(connector_id)
    if not connector:
        raise HTTPException(404, "Connector not found")

    if payload.current_occupation not in [e.value for e in OccupationState]:
        raise HTTPException(400, f"Invalid current_occupation, must be one of "
                                  f"{[e.value for e in OccupationState]}")
    if payload.current_state not in [e.value for e in PdcState]:
        raise HTTPException(400, f"Invalid current_state, must be one of "
                                  f"{[e.value for e in PdcState]}")

    connector.current_occupation = payload.current_occupation
    connector.current_state = payload.current_state

    # a simulated busy period gets a real end time, same as a real
    # reservation, so it shows "busy until HH:MM" and auto-expires
    if payload.current_occupation in (OccupationState.OCCUPE.value, OccupationState.RESERVE.value):
        minutes = payload.until_minutes or 60
        connector.busy_until = datetime.utcnow() + timedelta(minutes=minutes)
    else:
        connector.busy_until = None

    db.commit()
    db.refresh(connector)

    return {
        "connector_id": connector.id,
        "current_occupation": connector.current_occupation,
        "current_state": connector.current_state,
        "busy_until": connector.busy_until.isoformat() if connector.busy_until else None,
    }
