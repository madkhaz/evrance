# Data licences

## Belib' occupancy data and derived tables (ODbL 1.0)

The files below are derived from the Belib' occupancy dataset published by EDF R&D for the Smarter Mobility
Data Challenge (Zenodo record 8280566, https://doi.org/10.5281/zenodo.8280566), itself built from Paris Data,
and are made available under the **Open Database License (ODbL) 1.0**
(https://opendatacommons.org/licenses/odbl/1-0/):

- `data/processed/stations.csv`
- `data/processed/station_demand_hourly.csv`
- `data/processed/station_demand_daily.csv`
- `data/processed/station_demand_weekly.csv`
- `data/processed/weather_paris_hourly.csv` (Paris-Le Bourget weather distributed with the same record)
- `results/month3_forecast_vs_actual_per_station.csv`, `results/per_station_metrics.csv`
- `backend/data/paris_model_stations.csv`, `backend/data/station_demand_forecast.csv`

Under ODbL you may share and adapt these databases, provided that you attribute the source, share any adapted
database under the same licence, and keep it open.

Attribution: *Belib' occupancy data, EDF R&D / Paris Data, Smarter Mobility Data Challenge (Amara-Ouali et al.,
2024), Zenodo 8280566, ODbL.*

## IRVE charge-point registry (Licence Ouverte 2.0)

The rated power of each plug comes from the national consolidated IRVE registry published on data.gouv.fr by
Etalab under the Licence Ouverte / Open Licence 2.0.

## Vehicle battery capacities

`backend/data/ev_battery_lookup.csv` is built from the open-ev-data vehicle database; see that project for its licence.

## Legacy regional data

`backend/data/real_demand_timeseries.csv`, `backend/data/lstm_dataset_*.npz`, `backend/data/weather_6regions.csv`
and `backend/data/lyon_weather.csv` belong to the earlier regional model (Advenir session data from ADEME, open
weather archives). They are kept only because the backend falls back to that model for stations outside Paris.
