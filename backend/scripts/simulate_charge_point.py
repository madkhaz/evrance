"""
Simulated charge point — connects to our CSMS and speaks REAL OCPP 1.6J,
using the same `ocpp` library's client-side ChargePoint class. This
plays the role of physical hardware for testing/demo purposes; the
protocol messages it sends and receives are genuine OCPP 1.6, not a
simplified stand-in — swap this script for real hardware (or a
certified OCPP test tool) and the CSMS side needs no changes.

Usage:
    python scripts/simulate_charge_point.py --charge-point-id CP001 --host localhost --port 9000

Then, from another terminal, book a reservation via the REST API
against a connector whose ocpp_charge_point_id is "CP001" (set it
directly in the DB, or via a small helper — see README) and watch
this script print the real ReserveNow message it receives.
"""
import argparse
import asyncio
import logging
from datetime import datetime, timezone

import websockets
from ocpp.v16 import ChargePoint as CP
from ocpp.v16 import call, call_result
from ocpp.v16.enums import (
    Action, RegistrationStatus, ChargePointStatus, ChargePointErrorCode,
    ReservationStatus,
)
from ocpp.routing import on, after

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("simulated_charge_point")


class SimulatedChargePoint(CP):
    async def send_boot_notification(self):
        request = call.BootNotification(
            charge_point_model="FYP595-Simulator",
            charge_point_vendor="FYP595",
        )
        response = await self.call(request)
        logger.info(f"BootNotification -> status={response.status}, "
                    f"interval={response.interval}s")
        return response

    async def send_status_notification(self, status: str, connector_id: int = 1):
        request = call.StatusNotification(
            connector_id=connector_id,
            error_code=ChargePointErrorCode.no_error,
            status=status,
        )
        await self.call(request)
        logger.info(f"StatusNotification -> connector {connector_id}: {status}")

    async def heartbeat_loop(self, interval: int):
        while True:
            await asyncio.sleep(interval)
            await self.call(call.Heartbeat())
            logger.info("Heartbeat sent")

    # ---------- Handlers for commands the CSMS sends US ----------

    @on(Action.reserve_now)
    async def on_reserve_now(self, connector_id, expiry_date, id_tag, reservation_id, **kwargs):
        logger.info(f"*** Received REAL OCPP ReserveNow: connector={connector_id}, "
                    f"reservation_id={reservation_id}, id_tag={id_tag}, expires={expiry_date}")
        # accept, then report ourselves as Reserved via StatusNotification
        # (a real charge point would do exactly this)
        asyncio.create_task(self.send_status_notification(ChargePointStatus.reserved, connector_id))
        return call_result.ReserveNow(status=ReservationStatus.accepted)

    @on(Action.set_charging_profile)
    async def on_set_charging_profile(self, connector_id, cs_charging_profiles, **kwargs):
        logger.info(f"*** Received REAL OCPP SetChargingProfile: connector={connector_id}, "
                    f"profile={cs_charging_profiles}")
        return call_result.SetChargingProfile(status="Accepted")

    @on(Action.remote_start_transaction)
    async def on_remote_start_transaction(self, id_tag, **kwargs):
        logger.info(f"*** Received REAL OCPP RemoteStartTransaction: id_tag={id_tag}")
        return call_result.RemoteStartTransaction(status="Accepted")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--charge-point-id", default="CP001")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=9000)
    args = ap.parse_args()

    uri = f"ws://{args.host}:{args.port}/{args.charge_point_id}"
    async with websockets.connect(uri, subprotocols=["ocpp1.6"]) as ws:
        cp = SimulatedChargePoint(args.charge_point_id, ws)

        # run the message-receiving loop concurrently with our own actions
        asyncio.create_task(cp.start())

        boot = await cp.send_boot_notification()
        await cp.send_status_notification(ChargePointStatus.available)

        logger.info(f"Simulated charge point '{args.charge_point_id}' connected and ready. "
                    f"Book a reservation against a connector with "
                    f"ocpp_charge_point_id='{args.charge_point_id}' to see real OCPP "
                    f"messages arrive here.")

        await cp.heartbeat_loop(boot.interval)


if __name__ == "__main__":
    asyncio.run(main())
