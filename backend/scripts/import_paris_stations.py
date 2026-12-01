"""
Puts the 71 Paris Belib stations of the per-station demand model on the map,
and hides every other public (IRVE) station.

  - stations come from data/paris_model_stations.csv (real coordinates, 3 plugs,
    rated power per plug from the IRVE registry)
  - each station gets 3 connectors at its rated power, in service and free
  - other public stations (e.g. the Lyon import) are HIDDEN, not deleted:
    is_hidden = True keeps them in the database but off the map and out of suggestions
  - home chargers listed by users are not touched

Run from the backend folder:
    python -m scripts.import_paris_stations              # import + hide the rest
    python -m scripts.import_paris_stations --unhide-all # show every station again
"""
import argparse
from pathlib import Path

import pandas as pd

from app.database import SessionLocal, engine
from app.db_migrate import ensure_columns
from app.models.models import Base, Station, Connector, StationType, PdcState, OccupationState
from app.services.region_lookup import nearest_region

CSV = Path(__file__).resolve().parent.parent / "data" / "paris_model_stations.csv"


def insee_from_postcode(pc: int) -> str:
    """Paris postcode 750XX -> INSEE commune code 751XX (arrondissement)."""
    return f"751{int(pc) % 100:02d}"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--unhide-all", action="store_true"); a = ap.parse_args()
    Base.metadata.create_all(bind=engine); ensure_columns(engine, Base.metadata)
    db = SessionLocal()
    try:
        if a.unhide_all:
            n = db.query(Station).update({Station.is_hidden: False}); db.commit(); print(f"{n} stations visible again"); return
        st = pd.read_csv(CSV); ids = set(st.belib_id); created = updated = 0
        for r in st.itertuples(index=False):
            s = db.query(Station).filter(Station.id_station_itinerance == r.belib_id).first()
            fields = dict(station_type=StationType.PUBLIC_IRVE, nom_station=f"Belib' {r.station_id} · Paris {int(r.postcode)}", nbre_pdc=int(r.plugs),
                          adresse=f"Paris {int(r.postcode)}", code_insee_commune=insee_from_postcode(r.postcode), latitude=float(r.latitude), longitude=float(r.longitude),
                          condition_acces="Accès libre", region=nearest_region(float(r.latitude), float(r.longitude)), demand_domain="Collectivité",
                          gratuit=False, price_per_kwh=None, reservation=True, horaires="24/7", is_hidden=False)
            if s is None:
                s = Station(id_station_itinerance=r.belib_id, **fields); db.add(s); db.flush(); created += 1
            else:
                for k, v in fields.items(): setattr(s, k, v)
                updated += 1
            if len(s.connectors) != int(r.plugs):
                for c in list(s.connectors): db.delete(c)
                db.flush()
                for k in range(1, int(r.plugs) + 1):
                    pid = f"{r.belib_id}*{k}"
                    db.add(Connector(station_id=s.id, id_pdc_itinerance=pid, puissance_nominale=float(r.rated_power_kw_per_plug),
                                     prise_type_2=True, prise_type_ef=float(r.rated_power_kw_per_plug) <= 4.0,
                                     current_state=PdcState.EN_SERVICE, current_occupation=OccupationState.LIBRE, ocpp_charge_point_id=pid))
        hidden = db.query(Station).filter(Station.station_type == StationType.PUBLIC_IRVE, ~Station.id_station_itinerance.in_(ids)).update({Station.is_hidden: True}, synchronize_session=False)
        db.commit()
        print(f"Paris model stations: {created} created, {updated} updated | other public stations hidden: {hidden}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
