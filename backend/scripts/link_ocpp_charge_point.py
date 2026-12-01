"""
Links a Connector to an OCPP charge point ID, so real ReserveNow
commands get sent to it when a reservation is booked.

New connectors get this automatically now (public IRVE connectors use
their real id_pdc_itinerance; home chargers get an auto-generated ID)
— this script is for retrofitting connectors created before that, or
for manually overriding a specific connector's ID.

Usage:
    python scripts/link_ocpp_charge_point.py --connector-id 1 --charge-point-id CP001
    python scripts/link_ocpp_charge_point.py --all   # assign an ID to every connector missing one
"""
import argparse
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import sessionmaker
from app.database import engine
from app.models.models import Connector, Station, StationType


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--connector-id", type=int)
    ap.add_argument("--charge-point-id")
    ap.add_argument("--all", action="store_true",
                     help="Assign an OCPP ID to every connector that doesn't have one yet")
    args = ap.parse_args()

    Session = sessionmaker(bind=engine)
    db = Session()

    if args.all:
        connectors = db.query(Connector).filter(Connector.ocpp_charge_point_id.is_(None)).all()
        print(f"Found {len(connectors)} connectors without an OCPP ID.")
        for connector in connectors:
            station = db.query(Station).get(connector.station_id)
            if station and station.station_type == StationType.PUBLIC_IRVE and connector.id_pdc_itinerance:
                # public stations: use their real IRVE identifier
                connector.ocpp_charge_point_id = connector.id_pdc_itinerance
            else:
                # home chargers or anything without a real identifier
                connector.ocpp_charge_point_id = f"HOME-{uuid.uuid4().hex[:12]}"
        db.commit()
        print(f"Linked {len(connectors)} connectors.")
        return

    if not args.connector_id or not args.charge_point_id:
        print("Provide --connector-id and --charge-point-id, or use --all.")
        sys.exit(1)

    connector = db.query(Connector).get(args.connector_id)
    if not connector:
        print(f"No connector with id {args.connector_id}")
        return

    connector.ocpp_charge_point_id = args.charge_point_id
    db.commit()
    print(f"Linked connector {args.connector_id} -> OCPP charge point '{args.charge_point_id}'")


if __name__ == "__main__":
    main()
