# Backend: FastAPI API and OCPP 1.6J central system

Python service that stores users, vehicles, stations and reservations, prices and ranks stations from the
per-station demand forecast, and controls charge points through OCPP 1.6J.

## Run

```bash
python -m venv .venv
. .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.import_paris_stations
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- API documentation: http://127.0.0.1:8000/docs
- OCPP central system: `ws://<host>:9000/<charge_point_id>` (started with the API)
- Database: SQLite file `fyp595.db` in this folder by default. Set `DATABASE_URL` to use another database, for
  example PostgreSQL with `docker compose up` (see `docker-compose.yml`; needs `requirements-postgres.txt`).

`scripts.import_paris_stations` puts the 71 Paris Belib' stations of the model on the map, each with three
connectors at its rated power, and hides any other public station (hidden, not deleted). It is safe to run every
time. Undo with `python -m scripts.import_paris_stations --unhide-all`.

## Layout

```
app/
├── main.py                 FastAPI app, routers, CORS, starts the OCPP server
├── database.py             engine and session (SQLite by default)
├── db_migrate.py           adds missing columns to an older database file at start-up
├── models/models.py        SQLAlchemy tables
├── schemas/schemas.py      request and response models
├── api/
│   ├── auth.py             sign-up (car -> battery capacity), login, personal-data deletion
│   ├── vehicles.py         a driver's vehicles
│   ├── stations.py         map: stations, connectors, live status, forecast demand
│   ├── suggestions.py      ranked suggestions (Eq. 3.15-3.19)
│   ├── reservations.py     booking, queueing, preemption, cancellation, OCPP commands
│   ├── home_chargers.py    shared home-charger listings
│   ├── connectors.py       operator simulation of a connector's status
│   └── ai.py               legacy regional model endpoints
├── services/
│   ├── charging_time.py    energy and duration with the taper above 80 % (Eq. 3.10-3.12)
│   ├── pricing_resolver.py order: free -> published -> demand-scaled band, times time-of-use
│   ├── dynamic_pricing.py  French price bands by power tier (Eq. 3.14)
│   ├── tou_pricing.py      peak 06:00-22:00, off-peak factor 0.1507/0.1966 (Eq. 3.13)
│   ├── availability.py     when a busy connector frees (Eq. 3.16)
│   ├── priority.py         weighting tiers and priority ranks (Eq. 3.19, Table 3.13)
│   ├── geo.py              haversine distance (Eq. 3.15)
│   ├── access.py           "Accès réservé" public points are not offered or bookable
│   ├── demographics.py     optional date of birth and gender, consent; never used by decisions
│   ├── passwords.py        bcrypt hashing
│   ├── ev_lookup.py        battery capacity from make, model and year
│   └── region_lookup.py    region and usage domain (legacy regional model)
├── inference/
│   ├── station_demand.py           per-station demand lookup (typical week, Paris time)
│   ├── station_attention_lstm.pt   shared per-station model (kept for reference; the API reads the table)
│   ├── demand_service.py           legacy regional model (fallback outside Paris)
│   └── demand_*.pt                 legacy regional model weights
└── ocpp_csms/
    ├── csms.py             message handlers, ReserveNow, SetChargingProfile (Eq. 3.21)
    └── server.py           WebSocket server on port 9000
data/
├── paris_model_stations.csv      the 71 stations (from model/export_app_forecast.py)
├── station_demand_forecast.csv   71 x 168 weekday-hours: demand weight, index, level
├── ev_battery_lookup.csv         65 makes, 595 make-model-year entries (open-ev-data)
└── (legacy regional model data: real_demand_timeseries.csv, lstm_dataset_*.npz, weather files)
scripts/                    command-line tools, see below
tests/live_signup_and_access.py   live checks of sign-up, privacy, access and queueing
```

## How demand reaches the price

`station_demand(station, at_time)` converts the booking time to Paris local time, finds its weekday-hour and returns
the station's `demand_weight`, `demand_index` and `demand_level`. The index positions the price inside the band of the
connector's power (Eq. 3.14); the level is shown to the driver. A station without a forecast uses a neutral 0.5.

## Scripts

Run from this folder.

| Script | Purpose |
|---|---|
| `python -m scripts.import_paris_stations` | Import the 71 model stations, hide other public stations (`--unhide-all` to undo) |
| `python scripts/simulate_charge_point.py --charge-point-id <id>` | Simulated OCPP 1.6J charge point (see `docs/ocpp.md`) |
| `python scripts/link_ocpp_charge_point.py --connector-id N --charge-point-id ID` | Link a connector to a charge point |
| `python scripts/admin_set_station_status.py --connector-id N --status occupe --minutes 30` | Mark a connector busy from outside the app |
| `python scripts/admin_manage_stations.py --list` / `--delete ID` | List or delete stations |
| `python scripts/simulate_load.py` | Sign up test drivers and book many reservations against a running API |
| `python scripts/compare_dynamic_pricing.py` | Compare prices of comparable stations |
| `python scripts/import_irve.py --statique ... --dynamique ...` | Import public points from the national IRVE files around a point (first used for Lyon) |
| `build_sequences_*.py`, `train_attention_lstm.py`, `train_lstm_real.py`, `region_demographics.py` | Legacy regional model |

## Tests

With the API running and the Paris stations imported:

```bash
python tests/live_signup_and_access.py fyp595.db
```

It checks optional date of birth and gender with consent, bcrypt hashing, restricted public points, the queue-booking
rules, and that date of birth and gender never change a suggestion, a price or a booking outcome.

## Development settings

CORS allows any origin and the API identifies the driver by a `user_id` query parameter, without a login token.
Restrict CORS and add authentication before any deployment.
