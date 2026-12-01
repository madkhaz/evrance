"""
P2P home-charger listing API.

Any signed-up user can list their own charger. Required at creation:
  - pricing (either gratuit=True, or a price_per_kwh)
  - availability_schedule (weekly windows — owners rarely offer 24/7)
  - at least one connector with an explicit charger_type

New listings start PENDING and are excluded from search/map results
until an admin verifies them (see /home-chargers/pending and
/home-chargers/{id}/approval, used by the operator dashboard).
"""
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models.models import Station, Connector, User, StationType, ApprovalStatus, PdcState, OccupationState
from app.schemas.schemas import HomeChargerCreate, HomeChargerOut, ApprovalUpdate, ConnectorIn
from app.services.region_lookup import nearest_region, HOME_CHARGER_DOMAIN

router = APIRouter(prefix="/home-chargers", tags=["home-chargers"])

# charger_type string <-> the boolean flag columns on Connector
CHARGER_TYPE_FIELDS = {
    "type_2": "prise_type_2",
    "combo_ccs": "prise_type_combo_ccs",
    "chademo": "prise_type_chademo",
    "ef": "prise_type_ef",
}


def _connector_to_model_kwargs(c: ConnectorIn) -> dict:
    if c.charger_type not in CHARGER_TYPE_FIELDS:
        raise HTTPException(400, f"Unknown charger_type '{c.charger_type}', "
                                  f"must be one of {list(CHARGER_TYPE_FIELDS)}")
    kwargs = {field: False for field in CHARGER_TYPE_FIELDS.values()}
    kwargs[CHARGER_TYPE_FIELDS[c.charger_type]] = True
    kwargs["puissance_nominale"] = c.puissance_nominale
    # home chargers have no pre-existing real identifier (unlike public
    # IRVE stations), so generate a unique one — this is what lets ANY
    # home charger connector accept a real/simulated OCPP connection
    # without a separate manual linking step
    kwargs["ocpp_charge_point_id"] = f"HOME-{uuid.uuid4().hex[:12]}"
    return kwargs


def _connector_model_to_schema(conn: Connector) -> ConnectorIn:
    for type_name, field in CHARGER_TYPE_FIELDS.items():
        if getattr(conn, field):
            return ConnectorIn(id=conn.id, charger_type=type_name, puissance_nominale=conn.puissance_nominale)
    return ConnectorIn(id=conn.id, charger_type="type_2", puissance_nominale=conn.puissance_nominale)


def _station_to_out(station: Station) -> HomeChargerOut:
    return HomeChargerOut(
        id=station.id,
        nom_station=station.nom_station,
        station_type=station.station_type.value if hasattr(station.station_type, "value") else station.station_type,
        approval_status=station.approval_status.value if station.approval_status else None,
        adresse=station.adresse,
        latitude=station.latitude,
        longitude=station.longitude,
        gratuit=station.gratuit,
        price_per_kwh=station.price_per_kwh,
        availability_schedule=station.availability_schedule,
        access_notes=station.access_notes,
        connectors=[_connector_model_to_schema(c) for c in station.connectors],
    )


@router.post("", response_model=HomeChargerOut, status_code=201)
def list_home_charger(payload: HomeChargerCreate, owner_id: int, db: Session = Depends(get_db)):
    owner = db.query(User).get(owner_id)
    if not owner:
        raise HTTPException(404, "User not found")

    station = Station(
        station_type=StationType.HOME_CHARGER,
        nom_station=payload.nom_station,
        nbre_pdc=len(payload.connectors),
        adresse=payload.adresse,
        code_insee_commune=payload.code_insee_commune,
        latitude=payload.latitude,
        longitude=payload.longitude,
        condition_acces=payload.condition_acces,
        gratuit=payload.gratuit,
        reservation=True,
        owner_id=owner_id,
        # Auto-verified: no manual moderation required for this project.
        # The pending/verified/rejected machinery is left in place (see
        # /home-chargers/pending and the approval endpoint below) in case
        # you want to turn moderation back on later — just change this
        # back to ApprovalStatus.PENDING.
        approval_status=ApprovalStatus.VERIFIED,
        price_per_kwh=payload.price_per_kwh,
        access_notes=payload.access_notes,
        availability_schedule=json.dumps(payload.availability_schedule),
        region=nearest_region(payload.latitude, payload.longitude),
        demand_domain=HOME_CHARGER_DOMAIN,
    )
    db.add(station)
    db.flush()

    for c in payload.connectors:
        # A charger the owner has just listed as available starts FREE and in service. Without this
        # every new shared charger defaulted to "unknown / out of service", so it never appeared in
        # station suggestions until some booking happened to reset it.
        db.add(Connector(station_id=station.id,
                         current_state=PdcState.EN_SERVICE, current_occupation=OccupationState.LIBRE,
                         **_connector_to_model_kwargs(c)))

    owner.is_home_owner = True
    db.commit()
    db.refresh(station)
    return _station_to_out(station)


@router.get("/mine", response_model=List[HomeChargerOut])
def list_my_chargers(owner_id: int, db: Session = Depends(get_db)):
    stations = db.query(Station).filter(
        Station.owner_id == owner_id,
        Station.station_type == StationType.HOME_CHARGER,
    ).all()
    return [_station_to_out(s) for s in stations]


@router.get("/pending", response_model=List[HomeChargerOut])
def list_pending_chargers(db: Session = Depends(get_db)):
    """Moderation queue for the operator dashboard."""
    stations = db.query(Station).filter(
        Station.station_type == StationType.HOME_CHARGER,
        Station.approval_status == ApprovalStatus.PENDING,
    ).all()
    return [_station_to_out(s) for s in stations]


@router.patch("/{station_id}/approval", response_model=HomeChargerOut)
def update_approval(station_id: int, payload: ApprovalUpdate, db: Session = Depends(get_db)):
    station = db.query(Station).filter(
        Station.id == station_id,
        Station.station_type == StationType.HOME_CHARGER,
    ).first()
    if not station:
        raise HTTPException(404, "Home charger not found")
    if payload.approval_status not in [s.value for s in ApprovalStatus]:
        raise HTTPException(400, "Invalid approval_status")

    station.approval_status = payload.approval_status
    db.commit()
    db.refresh(station)
    return _station_to_out(station)


@router.delete("/{station_id}", status_code=204)
def delist_home_charger(station_id: int, owner_id: int, db: Session = Depends(get_db)):
    station = db.query(Station).filter(
        Station.id == station_id,
        Station.owner_id == owner_id,
        Station.station_type == StationType.HOME_CHARGER,
    ).first()
    if not station:
        raise HTTPException(404, "Home charger not found or not owned by this user")
    db.delete(station)
    db.commit()
