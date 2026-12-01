"""
Turn the per-station next-hour forecasts of the unseen month into the demand table the
backend reads: one typical week (168 weekday-hours) per station (Section 3.4.5 of the report).

  demand_weight = forecast plugs charging / plugs in service, clipped to 0..1   (Equation 3.3)
                  averaged per weekday and hour (Paris local time, Monday = 0)
  demand_index  = rank of the weight among all station-hours, from 0 to 1         (Equation 3.4)
  demand_level  = low (< 0.03), mid (0.03 to 0.12), high (>= 0.12)                (Equation 3.4)

A weekday-hour with no hour in service takes the station's mean over its other slots; a station
with no hour in service at all gets 0.

Usage
  python export_app_forecast.py \
      --forecast results_per_station/month3_forecast_vs_actual_per_station.csv \
      --data-dir ../data/processed --out ../backend/data/station_demand_forecast.csv \
      --stations-out ../backend/data/paris_model_stations.csv
"""
import argparse
import os

import numpy as np
import pandas as pd

LOW, HIGH = 0.03, 0.12


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--forecast", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out", required=True, help="demand table read by the backend (station_demand_forecast.csv)")
    ap.add_argument("--stations-out", help="optional: also write the 71 model stations (paris_model_stations.csv)")
    a = ap.parse_args()

    f = pd.read_csv(a.forecast, parse_dates=["timestamp"])
    h = pd.read_csv(os.path.join(a.data_dir, "station_demand_hourly.csv"), parse_dates=["timestamp_local"],
                    usecols=["station_id", "timestamp_local", "plugs_in_service"])
    st = pd.read_csv(os.path.join(a.data_dir, "stations.csv"))
    x = f.merge(h, left_on=["station_id", "timestamp"], right_on=["station_id", "timestamp_local"], how="left")
    x["how"] = x.timestamp.dt.dayofweek * 24 + x.timestamp.dt.hour
    x["w"] = (x.next_hour_plugs / x.plugs_in_service.where(x.plugs_in_service > 0)).clip(0, 1)

    stations = sorted(f.station_id.unique())
    full = pd.MultiIndex.from_product([stations, range(168)], names=["station_id", "how"])
    g = x.groupby(["station_id", "how"]).w.mean().reindex(full).reset_index()
    g["w"] = g.w.fillna(g.groupby("station_id").w.transform("mean")).fillna(0.0)

    g["demand_weight"] = g.w.round(4)
    w = g.demand_weight
    g["demand_index"] = w.rank(pct=True, method="average").round(4)
    g["demand_level"] = np.select([w < LOW, w < HIGH], ["low", "mid"], "high")
    g["weekday"], g["hour"] = g.how // 24, g.how % 24
    g = g.merge(st[["station_id", "belib_id"]], on="station_id")
    g[["station_id", "belib_id", "how", "weekday", "hour", "demand_weight", "demand_index", "demand_level"]] \
        .to_csv(a.out, index=False)
    print(f"{len(stations)} stations x 168 weekday-hours -> {a.out}")
    if a.stations_out:
        cols = ["station_id", "belib_id", "latitude", "longitude", "area", "postcode", "plugs",
                "rated_power_kw_per_plug", "status"]
        st[st.station_id.isin(stations)][cols].to_csv(a.stations_out, index=False)
        print(f"{len(stations)} model stations -> {a.stations_out}")
    print(g.demand_level.value_counts(normalize=True).round(3).to_dict())


if __name__ == "__main__":
    main()
