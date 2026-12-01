"""
FYP595 backend — single entrypoint wiring together:
  - auth (signup with mandatory car -> real battery capacity)
  - home_chargers (P2P listing, moderation)
  - stations (unified map: public IRVE + verified home chargers)
  - reservations (energy_needed_kWh computed from real car + battery %)
  - ai (live LSTM inference + real-data ingestion + retrain)
  - a real OCPP 1.6J CSMS (WebSocket, port 9000) — see app/ocpp_csms/

Run locally:
    DATABASE_URL=sqlite:///./fyp595.db uvicorn app.main:app --reload

Run with Docker Compose (Postgres): see docker-compose.yml
"""
import logging
from fastapi import FastAPI
from app.database import engine
from app.models.models import Base
from app.db_migrate import ensure_columns
from app.api import auth, home_chargers, stations, reservations, ai, connectors, vehicles, suggestions
from app.ocpp_csms.server import start_ocpp_server

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="FYP595 — EV Charging Reservation (France)", version="0.1.0")

# Lets the app talk to the backend when it runs in a browser (flutter run -d chrome).
# Development setting: any origin is allowed. Restrict allow_origins before deploying.
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

Base.metadata.create_all(bind=engine)
ensure_columns(engine, Base.metadata)  # adds columns an older database file is missing

app.include_router(auth.router)
app.include_router(home_chargers.router)
app.include_router(stations.router)
app.include_router(reservations.router)
app.include_router(ai.router)
app.include_router(connectors.router)
app.include_router(vehicles.router)
app.include_router(suggestions.router)

_ocpp_server = None


@app.on_event("startup")
async def _launch_ocpp_server():
    global _ocpp_server
    _ocpp_server = await start_ocpp_server()


@app.get("/health")
def health():
    return {"status": "ok"}
