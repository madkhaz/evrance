"""
Build the per-station hourly, daily and weekly demand tables of the Paris Belib' network
from the raw 15-minute occupancy data (EDF R&D, Smarter Mobility Data Challenge,
Zenodo record 8280566, ODbL).

Inputs
  --train     train.rds from the Zenodo record (15-minute plug states of the 91 stations)
  --meteo     meteo_train.rds from the Zenodo record (Paris-Le Bourget weather, UTC, deg F)
  --registry  consolidation_transport_irve_statique.csv, the national IRVE charge-point
              registry (data.gouv.fr), used only for the rated power of each plug
  --out       output folder

Outputs (in --out)
  stations.csv                 one row per station: id, coordinates, rated power, status
  station_demand_hourly.csv    one row per station and hour (91 x 2,640 = 240,240 rows)
  station_demand_daily.csv     one row per station and day
  station_demand_weekly.csv    one row per station and week (Monday to Sunday)
  weather_paris_hourly.csv     hourly temperature in Paris local time

Every rule below is the one described in Section 3.3 of the report.

Usage
  python build_station_demand.py --train train.rds --meteo meteo_train.rds \
      --registry consolidation_transport_irve_statique.csv --out ../data/processed
"""
import argparse
import os

import numpy as np
import pandas as pd

START, END = "2020-07-03 00:00", "2020-10-20 23:45"     # 110 days, before the second lockdown
STATES = ["Available", "Charging", "Passive", "Other"]  # plug states of the source, 3 plugs per station
PLUGS = 3
FILL_LIMIT = 4            # a missing reading is filled from the last one for at most 1 hour (4 x 15 min)
FROZEN_READINGS = 8       # whole network unchanged for 2 hours or more -> frozen feed
NO_CHARGING_HOURS = 3     # network shows at most 1 plug charging for 3 hours or more -> charging not reported
STUCK_SAME_HOURS = 24     # same non-zero charging count for 24 hours or more -> stuck station reading
STUCK_ALL_HOURS = 12      # every working plug charging for 12 hours or more -> stuck station reading
MATCH_RADIUS_M = 30       # registry point accepted as the same location within 30 m


def runs(mask: pd.Series, min_len: int) -> pd.Series:
    """True on every element of a run of consecutive True values of length >= min_len."""
    m = mask.to_numpy(bool)
    out = np.zeros(len(m), bool)
    i = 0
    while i < len(m):
        if m[i]:
            j = i
            while j < len(m) and m[j]:
                j += 1
            if j - i >= min_len:
                out[i:j] = True
            i = j
        else:
            i += 1
    return pd.Series(out, index=mask.index)


def run_length(s: pd.Series) -> pd.Series:
    """Length of the run of identical consecutive values that each element belongs to."""
    groups = (s != s.shift()).cumsum()
    return s.groupby(groups).transform("size")


def haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * np.arcsin(np.sqrt(h))


def load_occupancy(path):
    import pyreadr
    df = list(pyreadr.read_r(path).values())[0]
    df["date"] = pd.to_datetime(df["date"])
    df = df[(df.date >= START) & (df.date <= END)]
    print(f"readings in period: {len(df):,}")
    return df


def station_table(df, registry_path):
    st = (df.groupby("Station")[["Latitude", "Longitude", "area", "Postcode"]].first().reset_index())
    # station ids S001..S091 follow the order of the Belib' numbers (FR*V75*EBELI*<n>*1)
    st["n"] = st.Station.str.extract(r"EBELI\*(\d+)\*").astype(int)
    st = st.sort_values("n").reset_index(drop=True)
    st["station_id"] = [f"S{i:03d}" for i in range(1, len(st) + 1)]

    reg = pd.read_csv(registry_path, low_memory=False,
                      usecols=["nom_amenageur", "nom_operateur", "nom_enseigne", "puissance_nominale",
                               "consolidated_longitude", "consolidated_latitude"])
    name = (reg.nom_enseigne.astype(str) + " " + reg.nom_operateur.astype(str) + " " + reg.nom_amenageur.astype(str)).str.lower()
    belib = reg[name.str.contains("belib")].reset_index(drop=True)
    power, source = [], []
    for r in st.itertuples():
        d = haversine_m(r.Latitude, r.Longitude, belib.consolidated_latitude.values, belib.consolidated_longitude.values)
        i = int(np.argmin(d))
        if d[i] <= MATCH_RADIUS_M:
            # power of the nearest registry point; a site that mixes 22 kW and smaller points
            # keeps the power of the nearest one (known approximation, see data/README.md)
            power.append(float(belib.puissance_nominale.iloc[i])); source.append("IRVE registry 2026, same location")
        else:
            power.append(np.nan); source.append("default (median of matched)")
    st["rated_power_kw_per_plug"] = power
    st["rated_power_kw_per_plug"] = st.rated_power_kw_per_plug.fillna(st.rated_power_kw_per_plug.median())
    st["power_source"] = source
    print(f"stations matched to the registry within {MATCH_RADIUS_M} m: {sum(x.startswith('IRVE') for x in source)}")
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True); ap.add_argument("--meteo", required=True)
    ap.add_argument("--registry", required=True); ap.add_argument("--out", default="processed")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)

    df = load_occupancy(a.train)
    st = station_table(df, a.registry)
    idmap = dict(zip(st.Station, st.station_id))

    # 1. 15-minute grid, short gaps filled from the last reading
    grid = pd.date_range(START, END, freq="15min")
    raw = {c: df.pivot(index="date", columns="Station", values=c).reindex(grid) for c in STATES}
    q15 = {c: raw[c].ffill(limit=FILL_LIMIT) for c in STATES}

    # 2. hourly means (Equation 3.1): hence values such as 0.25 = one plug charging for 15 minutes
    hourly = {c: q15[c].groupby(q15[c].index.floor("h")).mean() for c in STATES}
    hours = hourly["Charging"].index

    # 3. network-wide invalid hours
    network = pd.concat([raw[c] for c in STATES], axis=1).ffill()
    unchanged = network.diff().abs().sum(axis=1) == 0                       # identical to the previous reading
    frozen = runs(unchanged, FROZEN_READINGS)
    frozen_h = frozen.groupby(frozen.index.floor("h")).any()
    no_charging_h = runs(hourly["Charging"].sum(axis=1) <= 1, NO_CHARGING_HOURS)
    invalid_feed = (frozen_h | no_charging_h).reindex(hours)
    print(f"invalid hours (frozen or charging not reported): {int(invalid_feed.sum())} of {len(hours)}")

    # 4. per-station stuck readings, hourly table
    rows = []
    for s in hourly["Charging"].columns:
        c, p, o = hourly["Charging"][s], hourly["Passive"][s], hourly["Other"][s]
        in_service = PLUGS - o
        same_nonzero = (run_length(c) >= STUCK_SAME_HOURS) & (c > 0)
        all_busy = (c >= in_service) & (in_service >= 1)
        all_busy = all_busy & (run_length(all_busy) >= STUCK_ALL_HOURS)
        stuck = same_nonzero | all_busy
        P = float(st.loc[st.Station == s, "rated_power_kw_per_plug"].iloc[0])
        t = pd.DataFrame({
            "station_id": idmap[s], "ts": hours,
            "plugs_charging": c.values, "plugs_plugged_not_charging": p.values,
            "plugs_out_of_service": o.values, "plugs_in_service": in_service.values,
            "invalid_feed": invalid_feed.values.astype(int), "suspect_stuck": stuck.values.astype(int)})
        t["valid"] = ((t.invalid_feed == 0) & (t.suspect_stuck == 0)).astype(int)
        ok = t.valid == 1
        t["energy_kwh"] = np.where(ok, t.plugs_charging * P * 1.0, np.nan)                                   # Eq. 3.2
        t["energy_upper_kwh"] = np.where(ok, (t.plugs_charging + t.plugs_plugged_not_charging) * P, np.nan)  # Eq. 3.2
        t["demand_weight"] = np.where(ok & (t.plugs_in_service > 0), t.plugs_charging / t.plugs_in_service.where(t.plugs_in_service > 0), np.nan)  # Eq. 3.3
        rows.append(t)
    h = pd.concat(rows).sort_values(["station_id", "ts"]).reset_index(drop=True)
    print(f"stuck station-hours: {int(h.suspect_stuck.sum())} at {h.loc[h.suspect_stuck == 1, 'station_id'].nunique()} stations")
    print(f"valid share: {h.valid.mean():.3f}")

    # 5. station status from plug-time out of service
    oos = h.groupby("station_id").plugs_out_of_service.mean() / PLUGS
    st["share_out_of_service"] = st.station_id.map(oos).round(4)
    st["status"] = np.select([st.share_out_of_service >= 1, st.share_out_of_service > 0.5],
                             ["never in service", "mostly out of service"], "in service")
    st["Latitude"], st["Longitude"] = [st[c].map(lambda v: round(float(v), 6)) for c in ("Latitude", "Longitude")]
    st.rename(columns={"Station": "belib_id", "Latitude": "latitude", "Longitude": "longitude",
                       "Postcode": "postcode"}).assign(plugs=PLUGS)[
        ["station_id", "belib_id", "latitude", "longitude", "area", "postcode", "plugs",
         "rated_power_kw_per_plug", "power_source", "share_out_of_service", "status"]
    ].to_csv(os.path.join(a.out, "stations.csv"), index=False)

    # 6. write hourly
    out = h.copy()
    out.insert(1, "timestamp_local", out.ts.dt.strftime("%Y-%m-%d %H:%M"))
    out.insert(2, "day_of_week", out.ts.dt.dayofweek)        # 0 = Monday
    out.insert(3, "hour", out.ts.dt.hour)
    cols = ["station_id", "timestamp_local", "day_of_week", "hour", "plugs_charging", "plugs_plugged_not_charging",
            "plugs_out_of_service", "plugs_in_service", "energy_kwh", "energy_upper_kwh", "demand_weight",
            "valid", "invalid_feed", "suspect_stuck"]
    out = out[cols]
    for c in ["plugs_charging", "plugs_plugged_not_charging", "plugs_out_of_service", "plugs_in_service",
              "energy_kwh", "energy_upper_kwh", "demand_weight"]:
        out[c] = out[c].round(4)
    out.to_csv(os.path.join(a.out, "station_demand_hourly.csv"), index=False)

    # 7. daily and weekly sums over valid hours
    h["date"] = h.ts.dt.date
    d = h.groupby(["station_id", "date"]).agg(valid_hours=("valid", "sum"), energy_kwh=("energy_kwh", "sum"),
                                              energy_upper_kwh=("energy_upper_kwh", "sum"),
                                              peak_hour_energy_kwh=("energy_kwh", "max"),
                                              mean_demand_weight=("demand_weight", "mean")).reset_index()
    d["energy_kwh_full_day_est"] = np.where(d.valid_hours >= 20, d.energy_kwh * 24 / d.valid_hours.clip(lower=1), np.nan)
    d.round(3).to_csv(os.path.join(a.out, "station_demand_daily.csv"), index=False)
    h["week_start"] = (h.ts - pd.to_timedelta(h.ts.dt.dayofweek, unit="D")).dt.date
    w = h.groupby(["station_id", "week_start"]).agg(days=("date", "nunique"), valid_hours=("valid", "sum"),
                                                    energy_kwh=("energy_kwh", "sum"), energy_upper_kwh=("energy_upper_kwh", "sum"),
                                                    peak_hour_energy_kwh=("energy_kwh", "max")).reset_index()
    w["energy_kwh_full_week_est"] = np.where((w.days == 7) & (w.valid_hours >= 0.8 * 168),
                                             w.energy_kwh * 168 / w.valid_hours.clip(lower=1), np.nan)
    w.round(3).to_csv(os.path.join(a.out, "station_demand_weekly.csv"), index=False)

    # 8. weather: deg F -> deg C, UTC -> Paris local time, hourly mean
    import pyreadr
    m = list(pyreadr.read_r(a.meteo).values())[0]
    m["ts"] = pd.to_datetime(m["valid"]).dt.tz_localize("UTC").dt.tz_convert("Europe/Paris").dt.tz_localize(None)
    m["temp_c"] = (m["tmpf"] - 32) * 5 / 9
    wx = m.set_index("ts").temp_c.resample("h").mean().round(2)
    # from 8 days before the first hour, so that the first 168-hour model window has weather inputs
    wx = wx.reindex(pd.date_range("2020-06-25 00:00", "2020-10-20 23:00", freq="h"))
    wx.rename_axis("timestamp_local").reset_index().to_csv(os.path.join(a.out, "weather_paris_hourly.csv"), index=False)
    print("written to", a.out)


if __name__ == "__main__":
    main()
