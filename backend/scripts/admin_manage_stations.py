"""
Admin cleanup tool — lists every station in the database (with owner
info) and can delete any of them by ID, regardless of who owns it.

Since fyp595.db persists across server restarts (that's what lets you
log back in and keep your data), anything created during earlier
testing — including by the automated test scripts in this project
(simulate_load.py, or any of the live tests run during development)
— stays in the database until explicitly removed. This is the tool
for finding and removing that leftover data.

Usage:
    python scripts/admin_manage_stations.py --list
    python scripts/admin_manage_stations.py --delete 5
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import sessionmaker
from app.database import engine
from app.models.models import Station, User, StationType


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="List every station with its owner")
    ap.add_argument("--delete", type=int, help="Delete a station by ID (cascades to its connectors)")
    args = ap.parse_args()

    Session = sessionmaker(bind=engine)
    db = Session()

    if args.delete:
        station = db.query(Station).get(args.delete)
        if not station:
            print(f"No station with id {args.delete}")
            return
        name = station.nom_station
        db.delete(station)
        db.commit()
        print(f"Deleted station {args.delete} ('{name}') and its connectors.")
        return

    # default to --list if nothing else specified
    stations = db.query(Station).order_by(Station.id).all()
    print(f"{len(stations)} stations total:\n")
    for s in stations:
        owner_email = None
        if s.owner_id:
            owner = db.query(User).get(s.owner_id)
            owner_email = owner.email if owner else f"(deleted user {s.owner_id})"
        kind = "HOME CHARGER" if s.station_type == StationType.HOME_CHARGER else "public IRVE"
        print(f"  id={s.id:<4} [{kind}] '{s.nom_station}' "
              f"owner={owner_email or '-'} status={s.approval_status}")


if __name__ == "__main__":
    main()
