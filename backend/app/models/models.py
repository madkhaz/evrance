"""
FYP595 - EV Charging Points Reservation (France edition)
SQLAlchemy models — includes:
  - User with a MANDATORY car profile (make/model/year -> battery_capacity_kWh,
    resolved server-side from the real open-ev-data lookup table at signup)
  - Station covering both official IRVE stations AND P2P home-charger listings
  - Reservation, computing energy_needed_kWh from the user's stored battery
    capacity + a battery % they enter at reservation time (not asked at signup)
"""
from datetime import datetime
import enum

from sqlalchemy import (
    Date,
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey,
    Enum, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


class StationType(str, enum.Enum):
    PUBLIC_IRVE = "public_irve"
    HOME_CHARGER = "home_charger"


class ApprovalStatus(str, enum.Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class OccupationState(str, enum.Enum):
    LIBRE = "libre"
    OCCUPE = "occupe"
    RESERVE = "reserve"
    INCONNU = "inconnu"


class PdcState(str, enum.Enum):
    EN_SERVICE = "en_service"
    HORS_SERVICE = "hors_service"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255))
    phone = Column(String(50))

    # --- mandatory car profile, set once at signup ---
    # make/model/year are what the user actually picks (cascading dropdowns);
    # battery_capacity_kWh is resolved server-side from the real EV lookup
    # table and stored so we never re-derive it on every reservation.
    car_make = Column(String(100), nullable=False)
    car_model = Column(String(100), nullable=False)
    car_year = Column(Integer, nullable=False)
    battery_capacity_kWh = Column(Float, nullable=False)

    is_home_owner = Column(Boolean, default=False)

    # Self-declared priority category — NEVER inferred (no age, medical
    # status, or occupation is guessed) — the user states this
    # themselves at signup, matching how real priority parking/boarding
    # schemes work. One of: None (no priority), "senior_accessibility"
    # (senior driver or accessibility need), "healthcare_worker" (on
    # real duty, needs reliable fast charging access), or
    # "emergency_vehicle" (ambulance or other emergency/healthcare
    # service vehicle). Used by the station-suggestion ranking
    # (app/services/suggestions.py) to weight results toward proximity
    # over price. Any non-null category triggers the same reliability
    # weighting — none is treated as a "higher" priority than another.
    priority_category = Column(String(30), nullable=True)

    # Optional personal details, stored only with explicit consent. They are for
    # anonymous statistics and are NEVER used for pricing, priority, ranking or
    # booking decisions (see app/services/demographics.py).
    date_of_birth = Column(Date, nullable=True)
    gender = Column(String(20), nullable=True)  # female | male | non_binary | None
    personal_data_consent = Column(Boolean, default=False)
    personal_data_consent_at = Column(DateTime, nullable=True)

    @property
    def age_band(self):
        from app.services.demographics import age_band_for
        return age_band_for(self.date_of_birth)

    created_at = Column(DateTime, default=datetime.utcnow)

    stations = relationship("Station", back_populates="owner")
    reservations = relationship("Reservation", back_populates="user")
    vehicles = relationship("Vehicle", back_populates="owner", cascade="all, delete-orphan")


class Vehicle(Base):
    """
    A user's garage — support for MORE THAN ONE vehicle. The first
    vehicle (created at signup) mirrors User.car_make/model/year/
    battery_capacity_kWh and is marked is_primary=True; additional
    vehicles can be added afterward via /vehicles. Reservations pick
    which vehicle's battery capacity to use for the energy calculation.
    """
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    make = Column(String(100), nullable=False)
    model = Column(String(100), nullable=False)
    year = Column(Integer, nullable=False)
    battery_capacity_kWh = Column(Float, nullable=False)
    is_primary = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="vehicles")


class Station(Base):
    __tablename__ = "stations"

    id = Column(Integer, primary_key=True)
    id_station_itinerance = Column(String(64), unique=True, index=True, nullable=True)

    station_type = Column(Enum(StationType), nullable=False, default=StationType.PUBLIC_IRVE)

    nom_station = Column(String(255), nullable=False)
    nbre_pdc = Column(Integer, default=1)

    adresse = Column(String(500))
    code_insee_commune = Column(String(10))
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)

    condition_acces = Column(String(100))

    # real region (nearest-match by coordinates) and real usage-domain
    # category (mapped from implantation_station / home charger type) —
    # used to give the AI demand model the ACTUAL station's context
    # instead of a hardcoded placeholder. See app/services/region_lookup.py
    region = Column(String(100), nullable=True)
    demand_domain = Column(String(100), nullable=True)
    gratuit = Column(Boolean, default=False)
    tarification = Column(Text, nullable=True)
    paiement_acte = Column(Boolean, default=False)
    reservation = Column(Boolean, default=False)

    horaires = Column(String(255), default="24/7")
    # hidden stations are kept in the database but not shown or suggested
    # (used to show only the Paris stations of the per-station demand model)
    is_hidden = Column(Boolean, default=False, nullable=True)
    date_mise_en_service = Column(DateTime, nullable=True)

    # home-charger-only fields (nullable for public stations)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approval_status = Column(Enum(ApprovalStatus), nullable=True)
    price_per_kwh = Column(Float, nullable=True)
    access_notes = Column(Text, nullable=True)
    availability_schedule = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="stations")
    connectors = relationship("Connector", back_populates="station", cascade="all, delete-orphan")
    reservations = relationship("Reservation", back_populates="station")


class Connector(Base):
    __tablename__ = "connectors"

    id = Column(Integer, primary_key=True)
    station_id = Column(Integer, ForeignKey("stations.id"), nullable=False)
    id_pdc_itinerance = Column(String(64), unique=True, index=True, nullable=True)

    puissance_nominale = Column(Float, nullable=False)
    prise_type_2 = Column(Boolean, default=False)
    prise_type_combo_ccs = Column(Boolean, default=False)
    prise_type_chademo = Column(Boolean, default=False)
    prise_type_ef = Column(Boolean, default=False)

    ocpp_charge_point_id = Column(String(128), unique=True, nullable=True)

    # end time for an ADMIN-SIMULATED busy period (occupe/reserve set
    # via the simulate endpoint, not backed by a real Reservation row).
    # Mirrors how real reservations use Reservation.end_time, so the
    # map can show "busy until HH:MM" either way, and so a simulated
    # busy period auto-expires the same way a real one does.
    busy_until = Column(DateTime, nullable=True)

    current_state = Column(Enum(PdcState), default=PdcState.HORS_SERVICE)
    current_occupation = Column(Enum(OccupationState), default=OccupationState.INCONNU)

    station = relationship("Station", back_populates="connectors")


class Reservation(Base):
    __tablename__ = "reservations"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    station_id = Column(Integer, ForeignKey("stations.id"), nullable=False)
    connector_id = Column(Integer, ForeignKey("connectors.id"), nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True)
    # nullable for backward compatibility with reservations made before
    # multi-vehicle support; falls back to the user's primary vehicle
    # (User.battery_capacity_kWh) when not set

    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    status = Column(String(30), default="confirmed")

    # real duration from the charging-time model (battery size, energy
    # needed, and the real power taper above 80% SoC) — this is what
    # end_time is actually derived from, not a fixed slot
    estimated_duration_minutes = Column(Float, nullable=True)

    # entered by the driver at reservation time (the ONE thing that varies
    # per-session and can't be known in advance)
    battery_pct_at_reservation = Column(Float, nullable=False)
    target_pct = Column(Float, default=80.0)
    # computed server-side: user.battery_capacity_kWh * (target_pct - battery_pct) / 100
    energy_needed_kWh = Column(Float, nullable=True)

    # real French TOU (heures pleines/creuses) pricing applied at booking time —
    # see app/services/tou_pricing.py for the schedule and real ratio used
    is_peak_hour = Column(Boolean, nullable=True)
    price_per_kwh_used = Column(Float, nullable=True)
    total_cost = Column(Float, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="reservations")
    station = relationship("Station", back_populates="reservations")


class OccupancyLog(Base):
    __tablename__ = "occupancy_logs"
    __table_args__ = (
        UniqueConstraint("connector_id", "horodatage", name="uq_connector_timestamp"),
    )

    id = Column(Integer, primary_key=True)
    connector_id = Column(Integer, ForeignKey("connectors.id"), nullable=False)
    horodatage = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    occupation_pdc = Column(Enum(OccupationState), nullable=False)
    etat_pdc = Column(Enum(PdcState), nullable=False)

    connector = relationship("Connector")
