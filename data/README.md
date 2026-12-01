# Data

Real occupancy of the 91 public charging stations of Belib', the City of Paris network (three plugs each),
recorded every 15 minutes from 3 July to 20 October 2020 and averaged to hours. The period ends before the second
COVID-19 lockdown. Every row is one station in one hour, day or week; nothing is averaged across stations.

`processed/` is produced by [`../data_pipeline/build_station_demand.py`](../data_pipeline/) from the files in `raw/`.

## Files in `processed/`

| File | Rows | One row is |
|---|---|---|
| `stations.csv` | 91 | a station |
| `station_demand_hourly.csv` | 240,240 | a station in one hour (2,640 hours per station) |
| `station_demand_daily.csv` | 10,010 | a station on one day |
| `station_demand_weekly.csv` | 1,547 | a station in one week, Monday to Sunday |
| `weather_paris_hourly.csv` | 2,832 | one hour (Paris local time), from 25 June so the first 168-hour window has weather |

Join on `station_id`. Timestamps are Paris local time.

### `stations.csv`

| Column | Meaning |
|---|---|
| `station_id` | S001 to S091, in the order of the Belib' numbers (the numbers themselves have gaps, so S-numbers differ from them) |
| `belib_id` | original id, e.g. `FR*V75*EBELI*16*1` |
| `latitude`, `longitude`, `area`, `postcode` | location; `area` is north, south, east or west as in the source |
| `plugs` | 3 |
| `rated_power_kw_per_plug` | from the IRVE registry (see below) |
| `power_source` | `IRVE registry 2026, same location` (77 stations) or `default (median of matched)` (14 stations, 22 kW) |
| `share_out_of_service` | share of plug-time out of service over the period |
| `status` | `in service`, `mostly out of service` (above 50 %, 13 stations) or `never in service` (7 stations) |

### `station_demand_hourly.csv`

| Column | Meaning |
|---|---|
| `timestamp_local`, `day_of_week` (0 = Monday), `hour` | the hour |
| `plugs_charging` | mean plugs charging over the four 15-minute readings (Eq. 3.1); 0.25 means one plug for 15 minutes |
| `plugs_plugged_not_charging` | mean plugs occupied by a car that is not charging (state Passive) |
| `plugs_out_of_service` | mean plugs out of service (state Other) |
| `plugs_in_service` | 3 − `plugs_out_of_service` |
| `energy_kwh` | `plugs_charging` × rated power × 1 h (Eq. 3.2); empty when the hour is invalid |
| `energy_upper_kwh` | (charging + plugged-in) × rated power × 1 h, an upper bound; empty when invalid |
| `demand_weight` | `plugs_charging` ÷ `plugs_in_service`, 0 to 1 (Eq. 3.3); empty when invalid or no plug in service |
| `invalid_feed` | 1 if the network feed froze or stopped reporting charging in that hour |
| `suspect_stuck` | 1 if the station's reading was stuck (see below) |
| `valid` | 1 unless `invalid_feed` or `suspect_stuck` |

### Daily and weekly files

Sums of `energy_kwh` and `energy_upper_kwh` over the valid hours, the number of valid hours, the peak hourly
energy and, for days, the mean demand weight. `energy_kwh_full_day_est` (and `_full_week_est`) scale the energy to the
whole period, and are given only when at least 20 of 24 hours (80 % of a complete week) are valid.

## Cleaning rules

| Rule | Threshold | Effect |
|---|---|---|
| Gap filling | a missing 15-minute reading is copied from the last one, for at most 1 hour | 960,596 of 960,960 readings present |
| Frozen feed | every plug of the network unchanged for 2 hours or more | hour invalid for all stations |
| Charging not reported | network shows at most 1 plug charging for 3 hours or more | hour invalid for all stations |
| | | the two rules: 301 of 2,640 hours (11.4 %) |
| Stuck station | the same non-zero number of plugs charging for 24 hours or more, or every working plug charging for 12 hours or more | 3,634 station-hours at 33 stations |

A real charge cannot last that long: at 22 kW, 24 hours would be over 500 kWh for one plug. In total 88.1 % of
station-hours are valid.

## Rated power: an approximation

The source has no power data. Each station takes the power of the nearest Belib' point in the national IRVE
registry (2026) within 30 m; 77 of 91 stations match, the other 14 take the median of the matched ones (22 kW).

- Belib' equipment was replaced after 2021. In 2020 each station had two 22 kW points and one 3 kW point behind a
  36 kW grid connection, so kWh figures are estimates.
- Where the registry lists several points with different powers at one site, the nearest one is taken; this gives
  4 kW to 32 stations. `demand_weight` does not depend on the rated power, which is why the model and the app use it.

## Sources

See [`raw/README.md`](raw/README.md) for downloads and [`../DATA_LICENSE.md`](../DATA_LICENSE.md) for licences.
