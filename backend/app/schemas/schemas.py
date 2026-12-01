from datetime import datetime, date
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field, model_validator

from app.services.demographics import GENDERS, MIN_AGE_YEARS, MAX_AGE_YEARS, age_on

PRIORITY_CATEGORIES = {"senior_accessibility", "healthcare_worker", "emergency_vehicle"}


class UserSignup(BaseModel):
    email: EmailStr
    hashed_password: str
    full_name: str
    phone: Optional[str] = None
    car_make: str
    car_model: str
    car_year: int
    priority_category: Optional[str] = None  # self-declared, see PRIORITY_CATEGORIES
    # Optional personal details — stored only with consent, never used in any decision.
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None  # female | male | non_binary | null (= prefer not to say)
    personal_data_consent: bool = False

    @model_validator(mode="after")
    def _validate(self):
        if self.priority_category is not None and self.priority_category not in PRIORITY_CATEGORIES:
            raise ValueError(f"priority_category must be one of {sorted(PRIORITY_CATEGORIES)} or null")
        if self.gender is not None and self.gender not in GENDERS:
            raise ValueError(f"gender must be one of {sorted(GENDERS)} or null")
        if self.date_of_birth is not None:
            age = age_on(self.date_of_birth)
            if age < 0:
                raise ValueError("date of birth cannot be in the future")
            if age < MIN_AGE_YEARS:
                raise ValueError(f"accounts are for drivers aged {MIN_AGE_YEARS} or over")
            if age > MAX_AGE_YEARS:
                raise ValueError("please check the date of birth")
        if (self.date_of_birth is not None or self.gender is not None) and not self.personal_data_consent:
            raise ValueError("consent is required to store a date of birth or gender")
        return self


class UserLogin(BaseModel):
    email: EmailStr
    hashed_password: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    car_make: str
    car_model: str
    car_year: int
    battery_capacity_kWh: float
    priority_category: Optional[str] = None
    gender: Optional[str] = None
    age_band: Optional[str] = None  # coarse band only; exact date of birth is never returned

    class Config:
        from_attributes = True


# ---------- Vehicles (support for more than one car per user) ----------

class VehicleCreate(BaseModel):
    make: str
    model: str
    year: int


class VehicleOut(BaseModel):
    id: int
    make: str
    model: str
    year: int
    battery_capacity_kWh: float
    is_primary: bool

    class Config:
        from_attributes = True


class ReservationCreate(BaseModel):
    station_id: int
    connector_id: int
    start_time: datetime
    end_time: Optional[datetime] = None  # ignored — the backend computes the
    # real end_time from the charging-time model (battery size, energy
    # needed, real power taper above 80% SoC). Kept optional rather than
    # removed for backward compatibility with older app builds that still
    # send a value.
    battery_pct_at_reservation: float = Field(..., ge=0, le=100)
    target_pct: float = Field(80.0, ge=0, le=100)
    vehicle_id: Optional[int] = None  # which of the user's vehicles to use for
    # the energy calc — defaults to their primary vehicle if not given


class ReservationOut(BaseModel):
    id: int
    station_id: int
    station_name: str
    connector_id: int
    start_time: datetime
    end_time: datetime
    status: str
    battery_pct_at_reservation: float
    target_pct: float
    energy_needed_kWh: float
    is_peak_hour: Optional[bool] = None
    price_per_kwh_used: Optional[float] = None
    total_cost: Optional[float] = None
    vehicle_make: Optional[str] = None
    vehicle_model: Optional[str] = None
    estimated_duration_minutes: Optional[float] = None

    class Config:
        from_attributes = True


class ConnectorSimulateUpdate(BaseModel):
    current_occupation: str  # libre | occupe | reserve | inconnu
    current_state: str = "en_service"  # en_service | hors_service
    until_minutes: Optional[int] = 60  # busy for how many minutes from now
    # (only meaningful when current_occupation is occupe/reserve; ignored
    # for libre/inconnu, where any existing busy period is cleared)


# ---------- Home charger listing (P2P) ----------

class ConnectorIn(BaseModel):
    id: Optional[int] = None  # absent on create requests; populated on responses
    charger_type: str = Field(..., description="type_2 | combo_ccs | chademo | ef (French domestic socket)")
    puissance_nominale: float = Field(..., gt=0, le=350, description="Charging power in kW")


class HomeChargerCreate(BaseModel):
    nom_station: str
    adresse: str
    code_insee_commune: Optional[str] = None
    latitude: float
    longitude: float
    condition_acces: str = "Accès réservé"

    # required: pricing
    gratuit: bool = False
    price_per_kwh: Optional[float] = Field(None, description="Required if gratuit=False")

    # required: availability — simple weekly schedule, e.g.
    # {"mon": ["18:00-08:00"], "sat": ["00:00-23:59"], "sun": ["00:00-23:59"]}
    availability_schedule: dict = Field(..., description="Day -> list of 'HH:MM-HH:MM' windows")

    access_notes: Optional[str] = None

    # required: at least one connector, with its charger type
    connectors: List[ConnectorIn] = Field(..., min_length=1)

    @model_validator(mode="after")
    def check_pricing(self):
        if not self.gratuit and self.price_per_kwh is None:
            raise ValueError("price_per_kwh is required when gratuit=False")
        return self


class HomeChargerOut(BaseModel):
    id: int
    nom_station: str
    station_type: str
    approval_status: Optional[str]
    adresse: str
    latitude: float
    longitude: float
    gratuit: bool
    price_per_kwh: Optional[float]
    availability_schedule: Optional[str]
    access_notes: Optional[str]
    connectors: List[ConnectorIn]

    class Config:
        from_attributes = True


class ApprovalUpdate(BaseModel):
    approval_status: str  # pending / verified / rejected


# ---------- Unified map ----------

class MapConnector(BaseModel):
    id: int
    charger_type: str
    puissance_nominale: float
    current_occupation: Optional[str] = None
    reserved_until: Optional[datetime] = None  # set when occupation == "reserve"
    ocpp_charge_point_id: Optional[str] = None


class MapStation(BaseModel):
    id: int
    nom_station: str
    station_type: str        # public_irve | home_charger — lets the app pin them differently
    owner_id: Optional[int] = None  # lets the app hide "Reserve" on the current user's own charger
    region: Optional[str] = None
    demand_domain: Optional[str] = None
    latitude: float
    longitude: float
    gratuit: bool
    price_per_kwh: Optional[float]
    condition_acces: Optional[str]
    connectors: List[MapConnector]
    # per-station demand forecast at the requested time (None if the station has no model)
    demand_weight: Optional[float] = None   # forecast share of plugs charging, 0..1
    demand_index: Optional[float] = None    # rank among all station-hours, 0..1 (used for pricing)
    demand_level: Optional[str] = None      # low | mid | high
    demand_label: Optional[str] = None

    class Config:
        from_attributes = True
