"""
French Time-of-Use (TOU) electricity pricing — heures pleines / heures
creuses — used to make off-peak reservations genuinely cheaper and
peak reservations more expensive, directly supporting the project's
peak-shifting goal.

REAL sourced numbers, not invented:
  - Schedule: heures creuses (off-peak) 22:00-06:00, heures pleines
    (peak) 06:00-22:00 — the standard nationwide split used by EDF's
    Tempo option and most Enedis HP/HC contracts.
  - Ratio: EDF "Zen Fixe" tariff (6 kVA, TTC, verified Aug 2026):
    heures creuses €0.1507/kWh, heures pleines €0.1966/kWh.
    off_peak_multiplier = 0.1507 / 0.1966 ≈ 0.767

A station's stored `price_per_kwh` is treated as the PEAK reference
rate; the off-peak rate is derived by applying the same real discount
ratio, rather than storing two separate prices per station.
"""
from datetime import datetime

PEAK_START_HOUR = 6   # heures pleines start
PEAK_END_HOUR = 22    # heures creuses start (22:00-06:00 is off-peak)

# real ratio from EDF Zen Fixe: 0.1507 / 0.1966
OFF_PEAK_MULTIPLIER = 0.1507 / 0.1966  # ≈ 0.7666


def is_peak_hour(dt: datetime) -> bool:
    return PEAK_START_HOUR <= dt.hour < PEAK_END_HOUR


def effective_price_per_kwh(base_price_per_kwh: float, dt: datetime) -> float:
    """base_price_per_kwh is treated as the peak-hour reference rate."""
    if base_price_per_kwh is None:
        return None
    return base_price_per_kwh if is_peak_hour(dt) else round(base_price_per_kwh * OFF_PEAK_MULTIPLIER, 4)
