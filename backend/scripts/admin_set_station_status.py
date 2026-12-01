"""
Admin tool — set a connector's occupancy/state from OUTSIDE the app
(command line), standing in for a real OCPP status message. This is
intentionally NOT exposed anywhere in the Flutter app; only an operator
running this script (or hitting PATCH /connectors/{id}/simulate
directly in Swagger at /docs) can change a station's live status.

Usage:
    python scripts/admin_set_station_status.py --connector-id 5 --status occupe --minutes 30
    python scripts/admin_set_station_status.py --connector-id 5 --status libre
    python scripts/admin_set_station_status.py --list   # see all connector ids + current status

Marking a connector occupe/reserve now sets a real end time (default
60 minutes) — the app will show "busy until HH:MM" and it auto-frees
once that time passes, same as a real reservation. Reserving a busy
connector is correctly rejected until then (see the reservations.py
fix — this used to be missing entirely).

Requires the backend to be running (default http://localhost:8000).
"""
import argparse
import sys
import httpx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--connector-id", type=int)
    ap.add_argument("--status", choices=["libre", "occupe", "reserve", "inconnu"])
    ap.add_argument("--state", choices=["en_service", "hors_service"], default="en_service")
    ap.add_argument("--minutes", type=int, default=60,
                     help="How many minutes this connector stays busy for (occupe/reserve only)")
    ap.add_argument("--list", action="store_true", help="List all stations/connectors and their current status")
    args = ap.parse_args()

    client = httpx.Client(base_url=args.base_url, timeout=30)

    if args.list:
        r = client.get("/stations/map")
        r.raise_for_status()
        for station in r.json():
            print(f"\n[{station['station_type']}] {station['nom_station']} (station id {station['id']})")
            for c in station["connectors"]:
                until = f" (until {c['reserved_until']})" if c.get('reserved_until') else ""
                print(f"    connector id {c['id']}: {c['charger_type']} "
                      f"{c['puissance_nominale']}kW -> {c['current_occupation']}{until} "
                      f"| ocpp_charge_point_id={c.get('ocpp_charge_point_id')}")
        return

    if args.connector_id is None or args.status is None:
        print("Provide --connector-id and --status (or use --list to see available ids).")
        sys.exit(1)

    r = client.patch(f"/connectors/{args.connector_id}/simulate", json={
        "current_occupation": args.status,
        "current_state": args.state,
        "until_minutes": args.minutes,
    })
    if r.status_code >= 400:
        print(f"Failed ({r.status_code}): {r.text}")
        sys.exit(1)
    print("Updated:", r.json())


if __name__ == "__main__":
    main()
