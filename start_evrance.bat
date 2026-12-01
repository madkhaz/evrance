@echo off
setlocal
title Evrance launcher
cd /d "%~dp0"

rem ---- folders (this file sits next to backend and app) ----
set "BACKEND=%~dp0backend"
set "APP=%~dp0app"
set "PORT=8000"

echo.
echo  ===========================================
echo    Evrance - starting backend and app
echo  ===========================================
echo.

if not exist "%BACKEND%\app\main.py" ( echo [X] backend folder not found next to this file. & pause & exit /b 1 )
if not exist "%APP%\pubspec.yaml" ( echo [X] app folder not found next to this file. & pause & exit /b 1 )
where python >nul 2>nul || ( echo [X] Python not found. Install Python 3.11 from python.org and tick "Add python.exe to PATH". & pause & exit /b 1 )
where flutter >nul 2>nul || ( echo [X] Flutter not found on PATH. Install Flutter and add its bin folder to PATH. & pause & exit /b 1 )

rem ---- 1. python environment (created once) ----
echo [1/6] Python environment
for /f "delims=" %%v in ('python -c "import sys; print(sys.version.split()[0] + ' at ' + sys.executable)"') do echo     your Python: %%v
call :find_venv_python
if not defined PY (
  if exist "%BACKEND%\.venv" (
    echo     removing an incomplete environment from an earlier run
    rmdir /s /q "%BACKEND%\.venv"
  )
  python -m venv "%BACKEND%\.venv"
  call :find_venv_python
)
if not defined PY (
  echo     [!] this Python could not create a working environment: using your installed Python directly
  for /f "delims=" %%p in ('python -c "import sys; print(sys.executable)"') do set "PY=%%p"
  if not exist "%BACKEND%\.venv" mkdir "%BACKEND%\.venv"
)
echo     using: %PY%
"%PY%" --version || ( echo [X] Python at "%PY%" does not run. & pause & exit /b 1 )

rem ---- 2. backend libraries (skipped when they can already be imported) ----
echo [2/6] Backend libraries
"%PY%" -c "import fastapi, uvicorn, sqlalchemy, pandas, numpy, torch, sklearn, ocpp, websockets, bcrypt, holidays" >nul 2>nul && (
  echo     already installed
  goto libs_ok
)
echo     installing, this takes several minutes ^(PyTorch is large^)
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install -r "%BACKEND%\requirements.txt" || ( echo [X] Installing the libraries failed, see the messages above. & pause & exit /b 1 )
:libs_ok

rem ---- 3. stations of the per-station demand model (safe to run every time) ----
echo [3/6] Paris stations and demand model
pushd "%BACKEND%"
"%PY%" -m scripts.import_paris_stations || ( echo [X] Station import failed. & popd & pause & exit /b 1 )
popd

rem ---- 4. backend server in its own window (also starts the OCPP server on port 9000) ----
echo [4/6] Starting the backend on port %PORT% (new window - keep it open)
start "Evrance backend" /D "%BACKEND%" cmd /k ""%PY%" -m uvicorn app.main:app --host 0.0.0.0 --port %PORT%"

set /a tries=0
:wait_backend
set /a tries+=1
curl -s -o nul http://127.0.0.1:%PORT%/docs && goto backend_up
if %tries% geq 60 ( echo [X] The backend did not start. Look at the "Evrance backend" window for the error. & pause & exit /b 1 )
timeout /t 2 /nobreak >nul
goto wait_backend
:backend_up
echo     backend running: http://127.0.0.1:%PORT%/docs

rem ---- 5. flutter project (creates the platform folders only if they are missing) ----
echo [5/6] Flutter packages
pushd "%APP%"
if not exist "android" (
  echo     no android folder: creating the platform folders
  call flutter create --project-name fyp595_app --platforms=android,ios,windows,web . || ( echo [X] flutter create failed. & popd & pause & exit /b 1 )
)
"%PY%" "%~dp0tools\patch_android_manifest.py" "android\app\src\main\AndroidManifest.xml"
call flutter pub get || ( echo [X] flutter pub get failed. & popd & pause & exit /b 1 )

rem ---- 6. run the app ----
echo [6/6] Running the app
echo.
call flutter devices
echo.
echo  Open the Android emulator now if it is not running (Android Studio ^> Device Manager ^> Play),
echo  then press any key. The app talks to the backend at http://10.0.2.2:%PORT% (emulator address).
pause >nul
call flutter run
popd
echo.
echo  App closed. The backend keeps running in its own window; close that window to stop it.
pause

exit /b 0

rem ---- helper: find python.exe inside the environment (Scripts\ on standard Windows Python, bin\ on MSYS2/some Anaconda) ----
:find_venv_python
set "PY="
if exist "%BACKEND%\.venv\Scripts\python.exe" set "PY=%BACKEND%\.venv\Scripts\python.exe"
if not defined PY if exist "%BACKEND%\.venv\bin\python.exe" set "PY=%BACKEND%\.venv\bin\python.exe"
if not defined PY if exist "%BACKEND%\.venv\bin\python" set "PY=%BACKEND%\.venv\bin\python"
exit /b 0
