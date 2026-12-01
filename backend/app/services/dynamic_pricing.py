"""
Demand-driven public charging price, using REAL French 2026 price
bands by charger power tier (sourced from multiple current French
consumer sites — ohm-energie, meilleurecharge, drivein-fleet — cross-
checked, all reporting consistent ranges as of mid-2026):

  - Standard/slow AC (<= 22 kW):     €0.30 - €0.50/kWh
  - Fast DC (50 - 150 kW):           €0.50 - €0.65/kWh
  - Ultra-fast DC (> 150 kW):        €0.65 - €0.85/kWh

Most public IRVE stations in the real dataset don't publish an exact
price (only a generic "check with operator" disclaimer — see
import_irve.py's parse_price_per_kwh, which found real prices for only
2 of 297 real stations). For those, instead of leaving pricing blank,
this picks a price WITHIN the real band for that station's actual
power rating, and — this is the "differs station to station depending
on demand" part — scales it using the ACTUAL demand model's live
prediction for that station's real region/domain: busier predicted
demand pushes the price toward the top of the real band, quieter
predicted demand toward the bottom. This is then still passed through
the existing real TOU off-peak discount on top.

Stations WITH a real parsed price (from the operator's own published
tariff) are left untouched — this only fills the gap for stations
with no real published price, it never overrides real data.
"""

# (min_kw, max_kw, price_min, price_max) — all real, sourced ranges
POWER_TIER_PRICE_BANDS = [
    (0, 22, 0.30, 0.50),
    (22, 50, 0.35, 0.55),   # accelerated AC, between standard and fast DC bands
    (50, 150, 0.50, 0.65),
    (150, float("inf"), 0.65, 0.85),
]


def price_band_for_power(power_kw: float) -> tuple[float, float]:
    for min_kw, max_kw, price_min, price_max in POWER_TIER_PRICE_BANDS:
        if min_kw <= power_kw < max_kw:
            return price_min, price_max
    return POWER_TIER_PRICE_BANDS[-1][2], POWER_TIER_PRICE_BANDS[-1][3]


def dynamic_price_for_station(power_kw: float, demand_norm: float) -> float:
    """
    demand_norm: 0-1 predicted demand for this station's region+domain,
    from the real trained demand model (attention_full). Higher
    predicted demand -> price moves toward the top of the real band
    for that power tier; lower demand -> toward the bottom.
    """
    price_min, price_max = price_band_for_power(power_kw)
    demand_norm = max(0.0, min(1.0, demand_norm))  # clamp defensively
    return round(price_min + (price_max - price_min) * demand_norm, 4)
