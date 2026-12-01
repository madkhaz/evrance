# Evrance: EV charging reservations driven by per-station demand forecasts

Evrance is a reservation-based electric-vehicle charging system. It forecasts the demand of every public
charging station one hour ahead, prices each booking from that forecast and the time of day, recommends
stations according to the driver's situation, and controls charge points through OCPP 1.6J.

It was built and evaluated on real open data: the occupancy of the 91 stations of **Belib'**, the public
charging network of the City of Paris, recorded every 15 minutes from 3 July to 20 October 2020.

> Final Year Project FYP595, Department of Electronics and Computer Engineering, City University (Lebanon), Spring 2026.
> Student: Ahmad Khaznadar. Supervisor: Dr Riham Ginzarly.

![Map and recommendations](docs/screenshots/map_and_best_station.png)

## Contents

- [What it does](#what-it-does)
- [Results](#results)
- [Repository layout](#repository-layout)
- [Quick start](#quick-start)
- [Reproducing the study](#reproducing-the-study)
- [How it works](#how-it-works)
- [Data and licences](#data-and-licences)
- [Limitations](#limitations)
- [Citing](#citing)

## What it does

| Feature | How |
|---|---|
| Per-station demand forecast | An attention LSTM (2 layers, 32 units) trained on all 71 working stations, then fine-tuned for each station |
| Demand on the map | Every station is coloured Low, Mid or High for the current hour, from its forecast |
| Dynamic pricing | The price moves inside the real French price band for the charger's power according to forecast demand, and the EDF off-peak ratio lowers it at night |
| Real charging time | Energy from the car's real battery capacity; power tapers above 80 % state of charge |
| Station recommendation | Distance, price and waiting time are combined with weights that depend on the battery level and on a self-declared priority |
| Priority and queueing | Emergency vehicles, healthcare workers on duty and drivers with an accessibility need may queue for a busy charger and take a queued slot from a lower rank |
| OCPP 1.6J central system | `ReserveNow` for every booking, `SetChargingProfile` capping peak-hour sessions at half power; a simulated charge point stands in for hardware |
| Shared home chargers | Drivers can list their own charger with a price and weekly availability |
| Privacy by design | Date of birth and gender are optional, consent-gated and never read by pricing, ranking or booking |

## Results

Next-hour forecast on the unseen third month (3 September to 2 October 2020), 37,747 valid station-hours:

| Model | R² | MAE (kWh per station-hour) |
|---|---|---|
| Same hour last week | −0.360 | 5.51 |
| Station weekly profile | −0.017 | 5.24 |
| Persistence (last hour) | 0.436 | 2.92 |
| Ridge regression | 0.538 | 3.34 |
| Attention LSTM, shared | 0.521 | 3.28 |
| **Attention LSTM, per station** | **0.525** | **3.22** |

- The per-station model beats persistence at 62 of the 69 stations whose demand varies; the median station R² is 0.40, the best is 0.74.
- A day ahead (forecast at midnight, without the latest hours) the per-station model reaches R² 0.159, so the application uses the next-hour forecasts.
- Data cleaning: 301 of 2,640 hours (11.4 %) had a frozen or silent feed, and 3,634 station-hours at 33 stations showed stuck charging. These hours are never used as targets.

Full tables: [`results/`](results/). Per-station example: [`results/figures/station_S016_month3.png`](results/figures/station_S016_month3.png).

## Repository layout

```
evrance/
├── backend/            FastAPI API, OCPP 1.6J central system, pricing, ranking, priority (Python)
├── app/                Driver application (Flutter)
├── data_pipeline/      Raw 15-minute occupancy -> cleaned hourly demand per station
├── model/              Training of the shared and per-station attention LSTM, export to the backend
├── data/
│   ├── raw/            Where to put the downloaded source files (not committed)
│   └── processed/      Cleaned tables used by the model (committed, ODbL)
├── results/            Metrics and forecasts reported in the thesis
├── docs/               Architecture, API, algorithms, OCPP, figures and screenshots
├── tools/              Helper used by the launcher (Android manifest patch)
├── start_evrance.bat   One-click launcher (Windows)
└── start_evrance.sh    Launcher (macOS / Linux)
```

Each folder has its own README.

## Quick start

Requirements: Python 3.11 or 3.12, Flutter 3.x with an Android emulator or Chrome.

**One click (Windows):** double-click `start_evrance.bat`. It creates a Python environment, installs the
backend, imports the 71 Paris stations, starts the API on port 8000 and the OCPP server on port 9000,
prepares the Flutter project and runs the app. On macOS or Linux run `./start_evrance.sh`.

**By hand:**

```bash
# backend
cd backend
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.import_paris_stations      # the 71 Paris stations of the model
uvicorn app.main:app --host 0.0.0.0 --port 8000
# API docs: http://127.0.0.1:8000/docs

# app (second terminal)
cd app
flutter create --project-name fyp595_app --platforms=android,web .   # adds the platform folders once
flutter pub get
flutter run -d chrome          # or an Android emulator
```

The app calls `http://10.0.2.2:8000` on the Android emulator and `http://localhost:8000` in a browser
(see `app/lib/services/api_service.dart`). For a real phone, use your computer's address on the same Wi-Fi.

To see OCPP messages, run a simulated charge point in a third terminal (see [`docs/ocpp.md`](docs/ocpp.md)):

```bash
cd backend
python scripts/simulate_charge_point.py --charge-point-id "FR*V75*EBELI*1*1*1"
```

## Reproducing the study

Every table the application uses can be rebuilt from the public sources. Steps 1 and 3 were checked to
reproduce the committed files exactly.

```bash
# 1. data: 15-minute occupancy -> hourly demand per station   (about 10 s)
pip install -r data_pipeline/requirements.txt
python data_pipeline/build_station_demand.py \
    --train data/raw/train.rds --meteo data/raw/meteo_train.rds \
    --registry data/raw/consolidation_transport_irve_statique.csv \
    --out data/processed

# 2. model: shared attention LSTM, then one fine-tuned copy per station   (CPU: about 1 h in total)
pip install -r model/requirements.txt
python model/train_station_lstm.py --data-dir data/processed --out-dir results_station_lstm
python model/train_per_station.py  --data-dir data/processed --out-dir results_per_station

# 3. export the typical-week demand table read by the backend
python model/export_app_forecast.py \
    --forecast results_per_station/month3_forecast_vs_actual_per_station.csv \
    --data-dir data/processed \
    --out backend/data/station_demand_forecast.csv \
    --stations-out backend/data/paris_model_stations.csv
```

Where to download the raw files: [`data/raw/README.md`](data/raw/README.md).

## How it works

![System architecture](docs/figures/system_architecture.png)

- [`docs/architecture.md`](docs/architecture.md): layers, components and the path of one booking
- [`docs/algorithms.md`](docs/algorithms.md): every equation of the thesis, where it is in the code, and its source
- [`docs/api.md`](docs/api.md): the 26 REST endpoints
- [`docs/ocpp.md`](docs/ocpp.md): OCPP 1.6J messages, peak-hour power cap, testing with the simulated charge point
- [`data/README.md`](data/README.md): data dictionary and cleaning rules
- [`model/README.md`](model/README.md): model, training settings and outputs

## Data and licences

- **Code:** MIT licence, see [`LICENSE`](LICENSE).
- **Belib' occupancy data** (EDF R&D and City of Paris, Zenodo record 8280566) and the tables derived from it in
  `data/processed/` and `results/`: **Open Database License (ODbL 1.0)**. See [`DATA_LICENSE.md`](DATA_LICENSE.md).
- **IRVE charge-point registry** (data.gouv.fr): Licence Ouverte 2.0.
- **Vehicle battery capacities** (`backend/data/ev_battery_lookup.csv`): from open-ev-data.

## Limitations

- Energy is estimated from occupancy and rated power; the source has no metered energy. The rated power of
  each plug comes from the 2026 registry, not from the 2020 equipment.
- Forecasts in the app replay a typical week of the model's forecasts for September 2020; they are not live.
- No physical charge point was available: OCPP was verified with a simulated charge point that exchanges real OCPP 1.6J messages.
- Priority categories are self-declared and not verified.
- Development settings: CORS allows any origin and there is no login token. Do not expose this API publicly as is.

## Citing

See [`CITATION.cff`](CITATION.cff). Please also cite the dataset:

> Y. Amara-Ouali et al., "Forecasting electric vehicle charging station occupancy: Smarter Mobility Data Challenge,"
> *Journal of Data-centric Machine Learning Research*, 2024.
