"""
Support for more than one vehicle per user. Every user gets a primary
vehicle automatically at signup (mirroring the mandatory car profile);
this API lets them add more, list them all, and remove non-primary
ones. Reservations pick which vehicle's real battery capacity to use
for the energy calculation (see app/api/reservations.py).
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models.models import User, Vehicle
from app.schemas.schemas import VehicleCreate, VehicleOut
from app.services.ev_lookup import resolve_battery_capacity

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.post("", response_model=VehicleOut, status_code=201)
def add_vehicle(payload: VehicleCreate, owner_id: int, db: Session = Depends(get_db)):
    owner = db.query(User).get(owner_id)
    if not owner:
        raise HTTPException(404, "User not found")

    capacity = resolve_battery_capacity(payload.make, payload.model, payload.year)
    if capacity is None:
        raise HTTPException(
            400,
            f"Unknown vehicle '{payload.make} {payload.model} {payload.year}' — "
            f"pick from the supported make/model list."
        )

    vehicle = Vehicle(
        owner_id=owner_id,
        make=payload.make,
        model=payload.model,
        year=payload.year,
        battery_capacity_kWh=capacity,
        is_primary=False,  # only the signup-created vehicle is primary
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle


@router.get("/mine", response_model=List[VehicleOut])
def list_my_vehicles(owner_id: int, db: Session = Depends(get_db)):
    return db.query(Vehicle).filter(Vehicle.owner_id == owner_id).order_by(
        Vehicle.is_primary.desc(), Vehicle.created_at.asc()
    ).all()


@router.delete("/{vehicle_id}", status_code=204)
def delete_vehicle(vehicle_id: int, owner_id: int, db: Session = Depends(get_db)):
    vehicle = db.query(Vehicle).filter(
        Vehicle.id == vehicle_id, Vehicle.owner_id == owner_id
    ).first()
    if not vehicle:
        raise HTTPException(404, "Vehicle not found or not owned by this user")
    if vehicle.is_primary:
        raise HTTPException(400, "Can't delete your primary vehicle — set another one as "
                                  "primary first (not yet supported) or keep it.")
    db.delete(vehicle)
    db.commit()
