# OCPP 1.6J central system

The backend runs an OCPP 1.6J central system (CSMS) next to the REST API. It is built with the Python
[`ocpp`](https://pypi.org/project/ocpp/) library and listens on **WebSocket port 9000**. A charge point connects to

```
ws://<host>:9000/<charge_point_id>
```

The charge point ID in the path tells the CSMS which charge point is speaking, as in commercial central systems.

![OCPP sequence](figures/ocpp_sequence_peak_booking.png)

## Messages

| Message | Direction | What the CSMS does |
|---|---|---|
| BootNotification | charge point → CSMS | Accepts and registers the charge point (heartbeat interval 30 s) |
| Heartbeat | charge point → CSMS | Returns the current time |
| Authorize | charge point → CSMS | Accepts the id tag |
| StatusNotification | charge point → CSMS | Updates the live status of the matching connector in the database |
| StartTransaction / StopTransaction | charge point → CSMS | Records the session |
| MeterValues | charge point → CSMS | Logged |
| ReserveNow | CSMS → charge point | Sent for every booking on a connector whose charge point is connected; expiry = end of the booking |
| SetChargingProfile | CSMS → charge point | Sent for a booking that starts in peak hours (06:00–22:00): a `TxDefaultProfile`, kind `Absolute`, unit W, one period starting at 0 s with a limit of half the rated power (Eq. 3.21) |

Commands are best effort: if the charge point is offline or rejects a command, the booking is still confirmed.

## Which connector is which charge point

Each connector has an `ocpp_charge_point_id`. The Paris import gives connector *k* of station `FR*V75*EBELI*<n>*1`
the ID `FR*V75*EBELI*<n>*1*<k>`. Other connectors can be linked by hand:

```bash
python scripts/link_ocpp_charge_point.py --connector-id 5 --charge-point-id CP001
```

## Try it without hardware

1. Start the backend (`uvicorn app.main:app --port 8000`); the log shows `CSMS listening on ws://0.0.0.0:9000`.
2. In a second terminal, inside `backend/`, start a simulated charge point for connector 1 of station S001:

   ```bash
   python scripts/simulate_charge_point.py --charge-point-id "FR*V75*EBELI*1*1*1"
   ```

   It sends BootNotification and StatusNotification (Available) and then waits.
3. Book that connector for a peak hour, from the app or with the request in [`api.md`](api.md).

The simulator then prints, for a 22 kW connector:

```
*** Received REAL OCPP ReserveNow: connector=1, reservation_id=2, id_tag=1, expires=2026-11-26T10:12:00+00:00
StatusNotification -> connector 1: Reserved
*** Received REAL OCPP SetChargingProfile: connector=1, profile={... 'charging_rate_unit': 'W',
    'charging_schedule_period': [{'start_period': 0, 'limit': 11000}]}
```

This exchange was run against this repository before release. The messages are genuine OCPP 1.6J JSON-RPC
frames; to use real hardware, point the charge point's central-system URL at `ws://<host>:9000/<its id>` and link
its ID to a connector.

## Operator simulation without OCPP

To show a station as busy without a charge point, set a connector's state from the command line (not from the
app):

```bash
python scripts/admin_set_station_status.py --list
python scripts/admin_set_station_status.py --connector-id 5 --status occupe --minutes 30
```

or call `PATCH /connectors/{id}/simulate`.
