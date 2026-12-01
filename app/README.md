# App: Evrance driver application (Flutter)

![Account and home](../docs/screenshots/account_and_home.png)

## Run

The backend must be running first (see `../backend/README.md`).

```bash
flutter create --project-name fyp595_app --platforms=android,web .   # once: adds the platform folders
flutter pub get
flutter run -d chrome           # browser
flutter run                     # Android emulator or phone
```

`flutter create` only adds the missing platform folders; it does not overwrite `lib/` or `pubspec.yaml`.
On Android, run `python ../tools/patch_android_manifest.py android/app/src/main/AndroidManifest.xml` once so the
app may call the local backend over plain HTTP (the launcher does this for you).

### Backend address

Set in `lib/services/api_service.dart`:

| Where the app runs | Address |
|---|---|
| Android emulator | `http://10.0.2.2:8000` (default on Android) |
| Browser, desktop, iOS simulator | `http://localhost:8000` (default elsewhere) |
| Real phone | your computer's address on the same Wi-Fi, e.g. `http://192.168.1.20:8000` |

## Screens

| Screen | File | What it does |
|---|---|---|
| Sign-up | `screens/signup_screen.dart` | Car make, model and year (battery capacity looked up on the server); optional priority category; optional date of birth and gender with consent |
| Login | `screens/login_screen.dart` | E-mail and password |
| Home | `screens/home_screen.dart` | Primary vehicle, battery capacity, shortcuts |
| Map | `screens/map_screen.dart` | The 71 Paris stations coloured by forecast demand (blue low, white mid, red high); station sheet with plugs, live status and demand label |
| Best station for me | `screens/best_station_screen.dart` | Ranked suggestions with distance, price, demand label and the weighting mode |
| Reserve | `screens/reserve_screen.dart` | Date, time, battery range; energy, duration, tariff period; the server computes the price at booking |
| My reservations | `screens/reservations_screen.dart` | Upcoming and past bookings, cancellation |
| My vehicles | `screens/my_vehicles_screen.dart` | Add, delete, mark primary |
| Offer my charger | `screens/list_charger_screen.dart` | Address, coordinates, type, power, price or free, weekly availability |
| My chargers | `screens/my_chargers_screen.dart` | Listed home chargers and their status |

Shared code: `services/api_service.dart` (all HTTP calls), `services/app_state.dart` (signed-in driver and location),
`models/models.dart`, `theme/app_theme.dart` (blue, white and red of the French flag), `widgets/` (demand pill,
legend, header).

![Map and best station](../docs/screenshots/map_and_best_station.png)

## Notes

- The location is simulated at the centre of Paris (48.8566, 2.3522) so that the Paris stations are in range.
- The app was run on the Android emulator and in Chrome during the project; check `flutter doctor` if a newer
  Flutter version reports package conflicts.
