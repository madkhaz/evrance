"""
Real OCPP 1.6J Central System (CSMS), using the `ocpp` PyPI library —
the same package used in real-world OCPP projects, not a hand-rolled
protocol. Runs as a WebSocket server (default port 9000) alongside the
FastAPI REST API.

Handles messages FROM charge points:
  - BootNotification  -> accept, register the charge point
  - Heartbeat         -> respond with current time
  - StatusNotification -> updates the matching Connector's live status
    in the database (this is the REAL mechanism that should drive
    occupancy — replacing the admin-script simulation for any charge
    point that's actually connected via OCPP)
  - Authorize         -> accepts any RFID/id tag (no real auth backend
    in this project — everything is accepted)
  - StartTransaction / StopTransaction / MeterValues -> logged

Sends messages TO charge points (triggered by the REST API):
  - ReserveNow         -> sent when a reservation is booked, if that
    connector has a live OCPP connection
  - SetChargingProfile -> available for the scheduler to call (not
    wired to a specific trigger yet — see README)

IMPORTANT — what's real vs simulated here:
The MESSAGES are 100% real OCPP 1.6 JSON-RPC, validated by the `ocpp`
library against the real OCPP 1.6 schema. What's simulated is the
charge point ON THE OTHER END — since there's no physical hardware,
`scripts/simulate_charge_point.py` plays that role, using the same
`ocpp` library's client-side ChargePoint class. Swap that script for
real hardware (or a certified OCPP charge point simulator) and the
CSMS side needs no changes — that's the point of using the real
protocol instead of inventing a simpler one.
"""
import asyncio
import logging
from datetime import datetime, timezone

from ocpp.v16 import ChargePoint as CP
from ocpp.v16 import call, call_result
from ocpp.v16.enums import (
    Action, RegistrationStatus, AuthorizationStatus,
    RemoteStartStopStatus, ReservationStatus,
)
from ocpp.routing import on

logger = logging.getLogger("ocpp_csms")

# charge_point_id -> ChargePoint instance, for connected charge points.
# Populated when a charge point connects; used by the REST API to send
# real OCPP commands (ReserveNow, SetChargingProfile) to a specific one.
CONNECTED_CHARGE_POINTS: dict[str, "CentralSystemChargePoint"] = {}


class CentralSystemChargePoint(CP):
    """Server-side handlers for messages a real/simulated charge point sends us."""

    @on(Action.boot_notification)
    async def on_boot_notification(self, charge_point_vendor, charge_point_model, **kwargs):
        logger.info(f"[OCPP] BootNotification from {self.id}: "
                    f"{charge_point_vendor} {charge_point_model}")
        return call_result.BootNotification(
            current_time=datetime.now(timezone.utc).isoformat(),
            interval=30,  # heartbeat interval in seconds
            status=RegistrationStatus.accepted,
        )

    @on(Action.heartbeat)
    async def on_heartbeat(self, **kwargs):
        return call_result.Heartbeat(current_time=datetime.now(timezone.utc).isoformat())

    @on(Action.authorize)
    async def on_authorize(self, id_tag, **kwargs):
        logger.info(f"[OCPP] Authorize from {self.id}: id_tag={id_tag}")
        return call_result.Authorize(id_tag_info={"status": AuthorizationStatus.accepted})

    @on(Action.status_notification)
    async def on_status_notification(self, connector_id, error_code, status, **kwargs):
        logger.info(f"[OCPP] StatusNotification from {self.id} connector {connector_id}: {status}")
        _update_connector_from_ocpp_status(self.id, connector_id, status)
        return call_result.StatusNotification()

    @on(Action.start_transaction)
    async def on_start_transaction(self, connector_id, id_tag, meter_start, timestamp, **kwargs):
        logger.info(f"[OCPP] StartTransaction from {self.id} connector {connector_id}")
        return call_result.StartTransaction(
            transaction_id=1,
            id_tag_info={"status": AuthorizationStatus.accepted},
        )

    @on(Action.stop_transaction)
    async def on_stop_transaction(self, meter_stop, timestamp, transaction_id, **kwargs):
        logger.info(f"[OCPP] StopTransaction from {self.id}: transaction {transaction_id}")
        return call_result.StopTransaction()

    @on(Action.meter_values)
    async def on_meter_values(self, connector_id, meter_value, **kwargs):
        logger.info(f"[OCPP] MeterValues from {self.id} connector {connector_id}")
        return call_result.MeterValues()

    # ---------- Commands the CSMS sends TO the charge point ----------

    async def send_reserve_now(self, connector_id: int, expiry_iso: str,
                                id_tag: str, reservation_id: int) -> bool:
        """Real OCPP 1.6 ReserveNow.req. Returns True if the charge
        point accepted the reservation."""
        request = call.ReserveNow(
            connector_id=connector_id,
            expiry_date=expiry_iso,
            id_tag=id_tag,
            reservation_id=reservation_id,
        )
        response = await self.call(request)
        logger.info(f"[OCPP] ReserveNow -> {self.id}: status={response.status}")
        return response.status == ReservationStatus.accepted

    async def send_set_charging_profile(self, connector_id: int, charging_profile) -> bool:
        """Real OCPP 1.6 SetChargingProfile.req — e.g. to cap power
        during peak hours as part of the peak-shifting scheduler."""
        request = call.SetChargingProfile(
            connector_id=connector_id,
            cs_charging_profiles=charging_profile,
        )
        response = await self.call(request)
        logger.info(f"[OCPP] SetChargingProfile -> {self.id}: status={response.status}")
        return response.status == "Accepted"


def _update_connector_from_ocpp_status(charge_point_id: str, connector_id: int, ocpp_status: str):
    """
    Maps a real OCPP StatusNotification status onto our Connector model.
    This is what makes a connected charge point's REAL status drive the
    app — same DB fields the admin-script simulation writes to, but now
    from an actual (or simulated-but-real-protocol) charge point.
    """
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
    from app.database import SessionLocal
    from app.models.models import Connector, OccupationState, PdcState

    # real OCPP 1.6 ChargePointStatus values -> our OccupationState
    status_map = {
        "Available": OccupationState.LIBRE,
        "Preparing": OccupationState.OCCUPE,
        "Charging": OccupationState.OCCUPE,
        "SuspendedEVSE": OccupationState.OCCUPE,
        "SuspendedEV": OccupationState.OCCUPE,
        "Finishing": OccupationState.OCCUPE,
        "Reserved": OccupationState.RESERVE,
        "Unavailable": OccupationState.INCONNU,
        "Faulted": OccupationState.INCONNU,
    }
    state_map = {
        "Unavailable": PdcState.HORS_SERVICE,
        "Faulted": PdcState.HORS_SERVICE,
    }

    db = SessionLocal()
    try:
        connector = db.query(Connector).filter(
            Connector.ocpp_charge_point_id == charge_point_id
        ).first()
        if connector:
            connector.current_occupation = status_map.get(ocpp_status, OccupationState.INCONNU)
            connector.current_state = state_map.get(ocpp_status, PdcState.EN_SERVICE)
            db.commit()
            logger.info(f"[OCPP] Connector {connector.id} updated from real status: {ocpp_status}")
        else:
            logger.warning(f"[OCPP] No connector found with ocpp_charge_point_id={charge_point_id}")
    finally:
        db.close()


async def get_connected_charge_point(charge_point_id: str):
    return CONNECTED_CHARGE_POINTS.get(charge_point_id)


def build_peak_cap_profile(profile_id: int, connector_power_kw: float,
                            cap_fraction: float = 0.5) -> dict:
    """
    Builds a real OCPP 1.6 ChargingProfile dict that caps power to
    `cap_fraction` of the connector's nominal power. Used to actually
    throttle a session booked during peak hours — not just charging
    the driver more (the TOU pricing), but reducing real grid load
    during the busy window.

    Purpose tx_default_profile applies to any transaction on this
    connector; Kind absolute + a single schedule period starting at 0
    means "this limit applies from the moment charging starts."
    """
    limit_watts = round(connector_power_kw * cap_fraction * 1000)
    return {
        "chargingProfileId": profile_id,
        "stackLevel": 0,
        "chargingProfilePurpose": "TxDefaultProfile",
        "chargingProfileKind": "Absolute",
        "chargingSchedule": {
            "chargingRateUnit": "W",
            "chargingSchedulePeriod": [
                {"startPeriod": 0, "limit": limit_watts},
            ],
        },
    }
