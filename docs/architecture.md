# Architecture

![System architecture](figures/system_architecture.png)

## Layers

| Layer | Technology | Where |
|---|---|---|
| Client | Flutter app (Android, web); OpenStreetMap through `flutter_map` | `app/` |
| Application | FastAPI REST API, 26 endpoints | `backend/app/api/` |
| Decision services | Charging time, pricing, availability, ranking, priority, access, privacy | `backend/app/services/` |
| AI inference | Per-station demand table (typical week of the attention LSTM's forecasts) | `backend/app/inference/station_demand.py` |
| OCPP | OCPP 1.6J central system on WebSocket port 9000 | `backend/app/ocpp_csms/` |
| Data | SQLAlchemy over SQLite (default) or PostgreSQL | `backend/app/models/models.py`, `backend/app/database.py` |

The forecasting model is trained offline (`model/`). The backend does not run the network at booking time: it reads
`backend/data/station_demand_forecast.csv`, 71 stations × 168 weekday-hours, produced by
`model/export_app_forecast.py`.

## Database

![Entity-relationship diagram](figures/er_diagram.png)

Five main entities, User, Vehicle, Station (public charge point or shared home charger), Connector and Reservation, plus an occupancy log of connector status changes.
Optional personal fields (date of birth, gender) are consent-gated and never read by any decision logic.

| Table | Main fields |
|---|---|
| `users` | e-mail, bcrypt password hash, car, battery capacity, priority category, optional date of birth and gender with consent time |
| `vehicles` | owner, make, model, year, battery capacity, primary flag |
| `stations` | type (public IRVE or home charger), name, coordinates, access condition, free flag, published price, region, `is_hidden`, `id_station_itinerance` (Belib' id), owner, approval status and weekly availability for home chargers |
| `connectors` | station, charger type, rated power, live occupancy and state, busy-until time, OCPP charge point id |
| `reservations` | user, connector, vehicle, start and end, battery from/to, energy, duration, peak flag, price used, total cost, status (confirmed, completed, cancelled, bumped) |
| `occupancy_logs` | connector, time, occupancy and state, one row per status change |

Columns added after the first release are added to an existing SQLite file at start-up (`app/db_migrate.py`).

## One booking, step by step

![Reservation request handling](figures/reservation_request_handling.png)

1. The app sends `POST /reservations` with the station, connector, start time and battery range.
2. Access: a public point marked *Accès réservé* is refused (`services/access.py`).
3. Availability: if the connector is busy, a driver with a priority category or a battery below 20 % may queue when it
   frees within 60 minutes; a queued booking of lower rank is replaced and marked `bumped` (`api/reservations.py`).
4. Energy and duration from the car's battery capacity and the charging curve (`services/charging_time.py`).
5. Price: free, published, or demand-scaled band price, times the off-peak factor (`services/pricing_resolver.py`).
6. The booking is stored; the CSMS sends `ReserveNow` and, at peak, `SetChargingProfile` (`ocpp_csms/csms.py`).

## Station suggestions

![Suggestion algorithm](figures/station_suggestion_algorithm.png)

`GET /stations/suggest` keeps public points that are open to all and verified home chargers, picks the best
connector of each (free, or the busy one that frees soonest within 60 minutes), and ranks them by the weighted score
of Eq. 3.18 with weights chosen by Eq. 3.19.

## Priority

![Priority logic](figures/priority_logic.png)

## Privacy by design

![Privacy by design](figures/privacy_by_design.png)

Date of birth and gender are optional, need explicit consent, can be deleted
(`DELETE /auth/users/{id}/personal-data`) and are never passed to pricing, ranking, queueing or booking.
`backend/tests/live_signup_and_access.py` checks that two drivers who differ only in these fields get identical
results.

## Legacy regional model

Before the per-station model, the project forecast demand per French region and usage domain from Advenir session
records (Lyon pilot). That model is still in `backend/app/inference/demand_service.py` and the `/ai/*` endpoints,
and pricing falls back to it for public stations outside the 71 Paris stations. It is not used for the Paris stations
and is not part of the final thesis results.
