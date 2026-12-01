"""
Resolves (make, model, year) -> battery_capacity_kWh using the real
open-ev-data lookup table (data/ev_battery_lookup.csv, 595 real
make/model/year combos across 65 makes).

Used ONCE at signup to populate User.battery_capacity_kWh, so drivers
never have to know their own battery size, and it's never re-queried
on every reservation.
"""
import pandas as pd
from functools import lru_cache
from pathlib import Path

LOOKUP_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "ev_battery_lookup.csv"


@lru_cache(maxsize=1)
def _load_lookup() -> pd.DataFrame:
    return pd.read_csv(LOOKUP_PATH)


def list_makes() -> list[str]:
    df = _load_lookup()
    return sorted(df['make_name'].unique().tolist())


def list_models(make_name: str) -> list[str]:
    df = _load_lookup()
    return sorted(df[df['make_name'] == make_name]['model_name'].unique().tolist())


def list_years(make_name: str, model_name: str) -> list[int]:
    df = _load_lookup()
    rows = df[(df['make_name'] == make_name) & (df['model_name'] == model_name)]
    return sorted(rows['year'].unique().tolist())


def resolve_battery_capacity(make_name: str, model_name: str, year: int) -> float | None:
    """
    Returns real battery_capacity_kWh for an exact (make, model, year) match.
    Falls back to the closest available year for that make/model if the
    exact year isn't in the table (e.g. a very new model-year not yet added).
    Returns None if the make/model itself isn't found at all.
    """
    df = _load_lookup()
    rows = df[(df['make_name'] == make_name) & (df['model_name'] == model_name)]
    if rows.empty:
        return None

    exact = rows[rows['year'] == year]
    if not exact.empty:
        return float(exact.iloc[0]['battery_capacity_net_kwh'])

    # fall back to nearest year for the same make/model
    rows = rows.copy()
    rows['year_diff'] = (rows['year'] - year).abs()
    closest = rows.sort_values('year_diff').iloc[0]
    return float(closest['battery_capacity_net_kwh'])
