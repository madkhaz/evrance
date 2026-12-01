"""
Estimates real charging TIME, not just energy — this is what makes
"20% -> 40%" and "80% -> 100%" take different amounts of time even
though they're both 20 percentage points / the same kWh.

Models the real, well-documented EV charging curve shape: a session
charges at (up to) the connector's full rated power from the current
state of charge up to 80%, then power tapers off — batteries can't
safely accept full power near full charge, so real chargers (and real
cars) throttle down. This is standard, widely-observed EV charging
behavior, not something specific to any one vehicle.

Simplification, stated honestly: this uses the STATION's rated power
only. A real system would also cap at the VEHICLE's own maximum
charge rate (whichever is lower) — we don't currently have that
per-vehicle data (the open-ev-data max AC/DC power columns weren't
kept in the battery-capacity lookup table this project uses), so this
assumes the vehicle can always accept the connector's full power. That
means estimated times here are a best case / lower bound, especially
for high-power DC chargers paired with a car that can't actually pull
that much.
"""

TAPER_START_PCT = 80.0          # charging curve starts tapering here
TAPER_END_POWER_FRACTION = 0.25  # power at 100% SoC, as a fraction of rated power


def _power_at_soc(soc_pct: float, rated_power_kw: float) -> float:
    """Power delivered at a given state of charge: full rated power up
    to 80%, then linearly tapering down to 25% of rated power by 100%."""
    if soc_pct <= TAPER_START_PCT:
        return rated_power_kw
    taper_fraction = (soc_pct - TAPER_START_PCT) / (100.0 - TAPER_START_PCT)
    taper_fraction = min(max(taper_fraction, 0.0), 1.0)
    return rated_power_kw * (1 - (1 - TAPER_END_POWER_FRACTION) * taper_fraction)


def estimate_charging_minutes(battery_capacity_kWh: float, current_pct: float,
                               target_pct: float, connector_power_kw: float) -> float:
    """
    Real duration estimate combining battery size, energy needed, and
    the real power taper above 80% SoC — not a flat kWh/power division.
    """
    if target_pct <= current_pct or connector_power_kw <= 0:
        return 0.0

    total_minutes = 0.0

    # Segment 1: current% -> min(target%, 80%), at full rated power
    seg1_end = min(target_pct, TAPER_START_PCT)
    if seg1_end > current_pct:
        energy1 = battery_capacity_kWh * (seg1_end - current_pct) / 100.0
        total_minutes += (energy1 / connector_power_kw) * 60

    # Segment 2: max(current%, 80%) -> target%, at tapering power (only
    # if the session actually goes past 80%)
    if target_pct > TAPER_START_PCT:
        seg2_start = max(current_pct, TAPER_START_PCT)
        p_start = _power_at_soc(seg2_start, connector_power_kw)
        p_end = _power_at_soc(target_pct, connector_power_kw)
        avg_power = (p_start + p_end) / 2  # exact for a linear taper
        energy2 = battery_capacity_kWh * (target_pct - seg2_start) / 100.0
        if avg_power > 0:
            total_minutes += (energy2 / avg_power) * 60

    return round(total_minutes, 1)
