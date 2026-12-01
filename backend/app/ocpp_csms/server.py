"""
Starts the real OCPP 1.6J WebSocket server. A charge point connects to
ws://<host>:9000/<charge_point_id> — that URL path convention (charge
point ID as the path) is the standard OCPP way of identifying which
charge point is connecting, same as real CSMS implementations use.
"""
import asyncio
import logging
import websockets

from .csms import CentralSystemChargePoint, CONNECTED_CHARGE_POINTS

logger = logging.getLogger("ocpp_csms")

OCPP_HOST = "0.0.0.0"
OCPP_PORT = 9000


async def _on_connect(websocket):
    # path is available via websocket.request.path (websockets >=13) —
    # fall back to the older attribute name for older versions
    path = getattr(getattr(websocket, "request", None), "path", None) or getattr(websocket, "path", "/")
    charge_point_id = path.strip("/").split("/")[-1] or "unknown"

    if websocket.subprotocol != "ocpp1.6":
        logger.warning(f"Rejecting {charge_point_id}: client didn't request ocpp1.6 subprotocol")
        return

    cp = CentralSystemChargePoint(charge_point_id, websocket)
    CONNECTED_CHARGE_POINTS[charge_point_id] = cp
    logger.info(f"[OCPP] Charge point connected: {charge_point_id}")

    try:
        await cp.start()
    except websockets.exceptions.ConnectionClosed:
        logger.info(f"[OCPP] Charge point disconnected: {charge_point_id}")
    finally:
        CONNECTED_CHARGE_POINTS.pop(charge_point_id, None)


async def start_ocpp_server():
    server = await websockets.serve(
        _on_connect,
        OCPP_HOST,
        OCPP_PORT,
        subprotocols=["ocpp1.6"],
    )
    logger.info(f"[OCPP] CSMS listening on ws://{OCPP_HOST}:{OCPP_PORT}")
    return server
