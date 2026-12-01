"""
One-time (or repeatable) import of REAL French IRVE stations into the app
database, so the map has actual data to show.

Loads a radius of real stations around a center point (default: Lyon,
matching the app's default map view) from the two real IRVE CSVs, joins
them static+dynamic exactly as we did during model development, and
inserts them as Station/Connector rows with station_type=PUBLIC_IRVE.

Run from the fyp595_backend folder:

    DATABASE_URL="sqlite:///./fyp595.db" python scripts/import_irve.py \
        --statique /path/to/consolidation_transport_irve_statique.csv \
        --dynamique /path/to/consolidation-nationale-irve-dynamique-...csv \
        --center-lat 45.75 --center-lon 4.85 --radius-km 15 --limit 300

Safe to re-run: skips stations already imported (matched on
id_station_itinerance).
"""
import argparse
import random
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from sqlalchemy.orm import sessionmaker

from app.database import engine
from app.models.models import Base, Station, Connector, StationType, PdcState, OccupationState
from app.services.region_lookup import nearest_region, domain_for_implantation


PRICE_PATTERNS = [
    re.compile(r"par défaut\s*:\s*([\d.,]+)\s*€\s*par\s*kwh", re.IGNORECASE),
    re.compile(r"([\d.,]+)\s*€\s*(?:TTC)?\s*le\s*kwh", re.IGNORECASE),
    re.compile(r"([\d.,]+)\s*€\s*par\s*kwh", re.IGNORECASE),
]


def parse_price_per_kwh(tarification_text) -> float | None:
    """
    Extracts a real €/kWh figure from the free-text `tarification` field
    where present (e.g. "0.37 €TTC le kWh", "par défaut : 0.41667€ par
    kwh de charge"). Returns None for entries that are just generic
    disclaimer text with no actual number ("tarifs peuvent varier...").
    """
    if not isinstance(tarification_text, str):
        return None
    for pattern in PRICE_PATTERNS:
        m = pattern.search(tarification_text)
        if m:
            try:
                return round(float(m.group(1).replace(",", ".")), 4)
            except ValueError:
                continue
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--statique", required=True)
    ap.add_argument("--dynamique", required=True)
    ap.add_argument("--center-lat", type=float, default=45.75)
    ap.add_argument("--center-lon", type=float, default=4.85)
    ap.add_argument("--radius-km", type=float, default=15.0)
    ap.add_argument("--limit", type=int, default=300, help="max stations to import")
    ap.add_argument("--busy-seed", type=int, default=42,
                     help="random seed for the simulated busy-until durations (see note below)")
    args = ap.parse_args()
    rng = random.Random(args.busy_seed)

    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    print("Loading real IRVE static data...")
    stat = pd.read_csv(args.statique, low_memory=False, usecols=[
        'id_pdc_itinerance', 'id_station_itinerance', 'nom_station', 'implantation_station',
        'code_insee_commune', 'puissance_nominale', 'prise_type_2', 'prise_type_combo_ccs',
        'prise_type_chademo', 'gratuit', 'condition_acces', 'reservation', 'tarification',
        'consolidated_longitude', 'consolidated_latitude', 'adresse_station',
    ]).drop_duplicates(subset='id_pdc_itinerance')

    print("Loading real IRVE dynamic data...")
    dyn = pd.read_csv(args.dynamique, low_memory=False)
    dyn = dyn.sort_values('horodatage').drop_duplicates(subset='id_pdc_itinerance', keep='last')

    merged = stat.merge(dyn[['id_pdc_itinerance', 'etat_pdc', 'occupation_pdc']],
                         on='id_pdc_itinerance', how='inner')
    merged = merged.dropna(subset=['puissance_nominale', 'consolidated_latitude', 'consolidated_longitude'])
    merged = merged[merged['puissance_nominale'] > 0]

    # filter to a radius around the demo center (bounding box, same
    # approximation used elsewhere in this project)
    deg = args.radius_km / 111.0
    merged = merged[
        merged['consolidated_latitude'].between(args.center_lat - deg, args.center_lat + deg) &
        merged['consolidated_longitude'].between(args.center_lon - deg, args.center_lon + deg)
    ]
    print(f"{len(merged)} real connectors found within {args.radius_km}km of "
          f"({args.center_lat}, {args.center_lon})")

    if merged.empty:
        print("No stations found in that radius — try a larger --radius-km "
              "or different --center-lat/--center-lon.")
        return

    # group by station (one station can have multiple connectors/PDCs)
    grouped = merged.groupby('id_station_itinerance')
    imported, skipped = 0, 0

    for station_id, group in grouped:
        if imported >= args.limit:
            break
        if pd.isna(station_id):
            continue

        existing = db.query(Station).filter(
            Station.id_station_itinerance == station_id).first()
        if existing:
            skipped += 1
            continue

        first = group.iloc[0]
        region = nearest_region(float(first['consolidated_latitude']), float(first['consolidated_longitude']))
        demand_domain = domain_for_implantation(
            first['implantation_station'] if pd.notna(first.get('implantation_station')) else None)

        station = Station(
            station_type=StationType.PUBLIC_IRVE,
            id_station_itinerance=station_id,
            nom_station=first['nom_station'] if pd.notna(first['nom_station']) else station_id,
            nbre_pdc=len(group),
            adresse=first.get('adresse_station', '') or '',
            code_insee_commune=str(first['code_insee_commune']) if pd.notna(first['code_insee_commune']) else None,
            latitude=float(first['consolidated_latitude']),
            longitude=float(first['consolidated_longitude']),
            condition_acces=first['condition_acces'] if pd.notna(first['condition_acces']) else None,
            gratuit=bool(first['gratuit']) if pd.notna(first['gratuit']) else False,
            reservation=bool(first['reservation']) if pd.notna(first['reservation']) else False,
            tarification=first['tarification'] if pd.notna(first.get('tarification')) else None,
            price_per_kwh=parse_price_per_kwh(first.get('tarification')),
            region=region,
            demand_domain=demand_domain,
        )
        db.add(station)
        db.flush()

        for _, row in group.iterrows():
            occ_raw = str(row['occupation_pdc']).lower() if pd.notna(row['occupation_pdc']) else 'inconnu'
            occ = occ_raw if occ_raw in [e.value for e in OccupationState] else 'inconnu'
            state_raw = str(row['etat_pdc']).lower() if pd.notna(row['etat_pdc']) else 'hors_service'
            state = state_raw if state_raw in [e.value for e in PdcState] else 'hors_service'

            # The real IRVE dynamic snapshot tells us a connector's
            # occupancy AT IMPORT TIME, but — being a real live snapshot,
            # not a booking system — it has no concept of when that
            # session will end. Without an end time, the app can't show
            # "busy until HH:MM" for these connectors, and the
            # station-suggestion endpoint excludes any busy connector
            # with no known free time (see app/api/suggestions.py).
            # A plausible simulated duration (10-90 minutes from import
            # time) is assigned here so real-imported busy stations
            # behave the same way as admin-simulated or reservation-busy
            # ones — this duration is stated explicitly as simulated,
            # not real, since the real dataset does not provide it.
            busy_until = None
            if occ in (OccupationState.OCCUPE.value, OccupationState.RESERVE.value):
                busy_until = datetime.utcnow() + timedelta(minutes=rng.randint(10, 90))

            db.add(Connector(
                station_id=station.id,
                id_pdc_itinerance=row['id_pdc_itinerance'],
                puissance_nominale=float(row['puissance_nominale']),
                prise_type_2=bool(row['prise_type_2']) if pd.notna(row['prise_type_2']) else False,
                prise_type_combo_ccs=bool(row['prise_type_combo_ccs']) if pd.notna(row['prise_type_combo_ccs']) else False,
                prise_type_chademo=bool(row['prise_type_chademo']) if pd.notna(row['prise_type_chademo']) else False,
                current_state=state,
                current_occupation=occ,
                busy_until=busy_until,
                # every real IRVE connector already has a genuine unique
                # identifier — use it directly as the OCPP charge point
                # ID, so any connector can be OCPP-connected without a
                # separate manual linking step
                ocpp_charge_point_id=row['id_pdc_itinerance'],
            ))
        imported += 1

    db.commit()
    print(f"\nImported {imported} real stations, skipped {skipped} already present.")


if __name__ == "__main__":
    main()
