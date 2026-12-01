#!/usr/bin/env bash
# Evrance launcher for macOS / Linux: backend setup, Paris stations, backend server, Flutter app.
# Usage:  ./start_evrance.sh          (iOS simulator / desktop: set baseUrl to http://localhost:8000 in api_service.dart)
set -e
cd "$(dirname "$0")"
ROOT="$(pwd)"; BACKEND="$ROOT/backend"; APP="$ROOT/app"; PORT=8000; PY="$BACKEND/.venv/bin/python"

[ -f "$BACKEND/app/main.py" ] || { echo "[X] backend folder not found next to this script"; exit 1; }
[ -f "$APP/pubspec.yaml" ] || { echo "[X] app folder not found next to this script"; exit 1; }
command -v python3 >/dev/null || { echo "[X] python3 not found"; exit 1; }
command -v flutter >/dev/null || { echo "[X] flutter not found on PATH"; exit 1; }

echo "[1/6] Python environment";  [ -x "$PY" ] || python3 -m venv "$BACKEND/.venv"
echo "[2/6] Backend libraries"
if [ ! -f "$BACKEND/.venv/installed.ok" ]; then
  echo "    first run: installing, this takes several minutes (PyTorch is large)"
  "$PY" -m pip install --upgrade pip && "$PY" -m pip install -r "$BACKEND/requirements.txt" && touch "$BACKEND/.venv/installed.ok"
else echo "    already installed"; fi

echo "[3/6] Paris stations and demand model"; (cd "$BACKEND" && "$PY" -m scripts.import_paris_stations)

echo "[4/6] Starting the backend on port $PORT (log: backend.log)"
(cd "$BACKEND" && "$PY" -m uvicorn app.main:app --host 0.0.0.0 --port $PORT > "$ROOT/backend.log" 2>&1) &
BACK_PID=$!; trap 'echo; echo "stopping backend"; kill $BACK_PID 2>/dev/null' EXIT
for i in $(seq 1 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT/docs" && break; sleep 2
  [ "$i" = 60 ] && { echo "[X] backend did not start, see backend.log"; exit 1; }; done
echo "    backend running: http://127.0.0.1:$PORT/docs"

echo "[5/6] Flutter packages"; cd "$APP"
[ -d android ] || flutter create --project-name fyp595_app --platforms=android,ios,macos,web .
"$PY" "$ROOT/tools/patch_android_manifest.py" "android/app/src/main/AndroidManifest.xml"
flutter pub get

echo "[6/6] Running the app"; flutter devices; read -r -p "Start the emulator/simulator if needed, then press Enter " _
flutter run
