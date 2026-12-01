"""
Station-level demand from the per-station attention LSTM (Paris Belib).

The app's demand model was retrained on hourly demand PER STATION (71 Paris
stations with records, see station_lstm_app_model/train_per_station.py):
each station's model starts from the shared AttentionLSTM and is fine-tuned
on that station's own hours. Its next-hour forecasts for the unseen 3rd month
(3 Sep to 2 Oct 2020) are summarised here as a typical week per station:

  demand_weight = forecast plugs charging / plugs in service    (0..1)
                  averaged per weekday and hour (168 slots per station)
  demand_index  = rank of that weight among all station-hours  (0 = quietest, 1 = busiest)
  demand_level  = low  (< 0.03)   mid  (0.03 to 0.12)   high (>= 0.12)
                  (the tertiles of all station-hours, so each level occurs about a third of the time)

A booking time is mapped to the same weekday and hour in Paris local time
("typical week" replay of the model's forecasts). demand_index feeds the
dynamic-pricing equation; demand_level is shown to the user.
"""
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

DATA = Path(__file__).resolve().parent.parent.parent / "data"
TABLE_PATH = DATA / "station_demand_forecast.csv"
PARIS = ZoneInfo("Europe/Paris")
LEVEL_LABEL = {"low": "Low demand", "mid": "Mid demand", "high": "High demand"}
SOURCE = "per-station attention LSTM, next-hour forecasts (Paris Belib, typical week)"


@lru_cache(maxsize=1)
def _table() -> dict:
    """{belib_id: {how: (weight, index, level)}} loaded once."""
    if not TABLE_PATH.exists():
        return {}
    t = pd.read_csv(TABLE_PATH)
    out = {}
    for r in t.itertuples(index=False):
        out.setdefault(r.belib_id, {})[int(r.how)] = (float(r.demand_weight), float(r.demand_index), str(r.demand_level))
    return out


def _paris_how(at_time: datetime) -> int:
    """weekday*24+hour in Paris local time. Naive datetimes are treated as UTC (the backend stores UTC)."""
    if at_time.tzinfo is None:
        at_time = at_time.replace(tzinfo=timezone.utc)
    local = at_time.astimezone(PARIS)
    return local.weekday() * 24 + local.hour


def has_forecast(station) -> bool:
    return bool(station is not None and station.id_station_itinerance in _table())


def station_demand(station, at_time: datetime | None = None) -> dict | None:
    """Forecast demand of this station at `at_time` (default: now), or None if the station has no model."""
    tab = _table().get(getattr(station, "id_station_itinerance", None))
    if not tab:
        return None
    how = _paris_how(at_time or datetime.utcnow())
    weight, index, level = tab[how]
    return {"demand_weight": round(weight, 4), "demand_index": round(index, 4), "demand_level": level,
            "demand_label": LEVEL_LABEL[level], "demand_source": SOURCE}
