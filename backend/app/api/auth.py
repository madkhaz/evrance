from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.models.models import User, Vehicle
from app.schemas.schemas import UserSignup, UserLogin, UserOut
from app.services.ev_lookup import resolve_battery_capacity, list_makes, list_models, list_years
from app.services.passwords import check_policy, hash_password, verify_password, is_hashed

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/car-options/makes")
def get_makes():
    return list_makes()


@router.get("/car-options/models")
def get_models(make: str):
    return list_models(make)


@router.get("/car-options/years")
def get_years(make: str, model: str):
    return list_years(make, model)


@router.post("/signup", response_model=UserOut, status_code=201)
def signup(payload: UserSignup, db: Session = Depends(get_db)):
    """
    Car make/model/year are REQUIRED — resolved server-side against the
    real open-ev-data battery table so the driver never has to know or
    enter their own battery capacity.
    """
    problem = check_policy(payload.hashed_password)  # the field carries the plain password over HTTPS; hashed below
    if problem:
        raise HTTPException(400, problem)
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(400, "An account with this email already exists — log in instead.")

    capacity = resolve_battery_capacity(payload.car_make, payload.car_model, payload.car_year)
    if capacity is None:
        raise HTTPException(
            400,
            f"Unknown vehicle '{payload.car_make} {payload.car_model} {payload.car_year}' — "
            f"pick from the supported make/model list."
        )

    user = User(
        email=payload.email,
        # The request field is still named hashed_password for compatibility with the app;
        # it carries the plain password, which is bcrypt-hashed here and never stored as sent.
        hashed_password=hash_password(payload.hashed_password),
        full_name=payload.full_name,
        phone=payload.phone,
        car_make=payload.car_make,
        car_model=payload.car_model,
        car_year=payload.car_year,
        battery_capacity_kWh=capacity,
        priority_category=payload.priority_category,
        # optional, consent-gated, never used in any decision (app/services/demographics.py)
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
        personal_data_consent=bool(payload.personal_data_consent),
        personal_data_consent_at=datetime.utcnow() if payload.personal_data_consent else None,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "An account with this email already exists — log in instead.")
    db.refresh(user)

    # mirror the signup car as this user's first (primary) vehicle —
    # this is what makes multi-vehicle support additive: existing
    # behavior (User.car_make etc.) is unchanged, this just also
    # creates the Vehicle row that /vehicles endpoints manage
    primary_vehicle = Vehicle(
        owner_id=user.id,
        make=payload.car_make,
        model=payload.car_model,
        year=payload.car_year,
        battery_capacity_kWh=capacity,
        is_primary=True,
    )
    db.add(primary_vehicle)
    db.commit()

    return user


@router.post("/login", response_model=UserOut)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    """
    Lets a previously-signed-up user log back in. The account (and their
    car/battery profile) persists in the SQLite database file between
    server restarts, so this works across separate demo sessions as long
    as fyp595.db isn't deleted.
    """
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.hashed_password, user.hashed_password):
        raise HTTPException(401, "Incorrect email or password.")
    if not is_hashed(user.hashed_password):  # account created before hashing existed: upgrade it now
        user.hashed_password = hash_password(payload.hashed_password)
        db.commit()
    return user


@router.delete("/users/{user_id}/personal-data", response_model=UserOut)
def delete_personal_data(user_id: int, db: Session = Depends(get_db)):
    """Removes the optional date of birth and gender and withdraws the consent for them."""
    user = db.query(User).get(user_id)
    if not user:
        raise HTTPException(404, "User not found")
    user.date_of_birth = None
    user.gender = None
    user.personal_data_consent = False
    user.personal_data_consent_at = None
    db.commit()
    db.refresh(user)
    return user
