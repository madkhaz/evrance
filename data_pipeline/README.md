# Data pipeline

`build_station_demand.py` turns the raw 15-minute occupancy of the Belib' stations into the cleaned hourly,
daily and weekly demand tables in `data/processed/`.

```bash
pip install -r data_pipeline/requirements.txt
python data_pipeline/build_station_demand.py \
    --train data/raw/train.rds \
    --meteo data/raw/meteo_train.rds \
    --registry data/raw/consolidation_transport_irve_statique.csv \
    --out data/processed
```

It runs in about 10 seconds and prints:

```
readings in period: 960,596
stations matched to the registry within 30 m: 77
invalid hours (frozen or charging not reported): 301 of 2640
stuck station-hours: 3634 at 33 stations
valid share: 0.881
```

## Steps

1. Keep 3 July 00:00 to 20 October 2020 23:45 and put the 91 stations on a 15-minute grid; fill a missing reading
   from the last one for at most one hour.
2. Average the four readings of each hour (Eq. 3.1).
3. Mark network-wide invalid hours: the whole network unchanged for 2 hours or more (frozen feed), or at most one plug
   charging in the whole network for 3 hours or more (charging not reported).
4. Mark stuck station readings: the same non-zero number of plugs charging for 24 hours or more, or every working plug
   charging for 12 hours or more.
5. Compute energy, its upper bound and the demand weight on valid hours (Eq. 3.2, 3.3).
6. Match each station to the IRVE registry within 30 m for its rated power; classify stations by plug-time out of service.
7. Write daily and weekly sums over valid hours, and hourly weather in Paris time.

All thresholds are constants at the top of the script. With the 2026 registry, the outputs have exactly the content of
the committed files.
