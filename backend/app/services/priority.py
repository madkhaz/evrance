"""
Suggestion weighting — three real tiers, not a binary priority flag.

  - LOW battery (< 20%) OR a self-declared priority category -> RELIABILITY
    mode: weight distance more heavily than price. A driver who's
    genuinely close to empty, or who has a real reason to need a
    working charger fast, shouldn't be steered toward a farther,
    cheaper option.
  - HIGH battery (>= 70%) -> PRICE mode: weight price more heavily
    than distance. A driver with plenty of charge left can afford to
    travel a bit further for a cheaper rate.
  - Anything in between (20-70%), or no battery level given -> BALANCED:
    distance and price weighted equally.

Self-declared priority category (User.priority_category — see
PRIORITY_CATEGORIES below; NEVER inferred, e.g. no age or occupation
is guessed) always forces reliability mode regardless of battery
level. Three real categories are supported, each a genuine, distinct
reason a driver might need reliability over price:

  - senior_accessibility — senior driver or accessibility need
  - healthcare_worker     — on real duty, needs reliable charging access
  - emergency_vehicle     — ambulance or other emergency/healthcare
                            service vehicle

All three trigger identical weighting — none is treated as "more"
priority than another; the category is kept only so the reason shown
to the driver is specific and honest about why, not just a generic
"priority" label.
"""

LOW_BATTERY_THRESHOLD_PCT = 20.0
HIGH_BATTERY_THRESHOLD_PCT = 70.0

# How long a priority driver (or a low-battery driver) is allowed to
# queue for a connector that's currently busy but will free up soon —
# shared with the "soon-available" rule used by the suggestion
# endpoint (app/api/suggestions.py) and, since this change, by actual
# reservation booking too (app/api/reservations.py), so both agree on
# what counts as "soon."
MAX_WAIT_MINUTES = 60

RELIABILITY_WEIGHTS = {"distance": 0.7, "price": 0.3}
PRICE_WEIGHTS = {"distance": 0.3, "price": 0.7}
BALANCED_WEIGHTS = {"distance": 0.5, "price": 0.5}

PRIORITY_CATEGORY_LABELS = {
    "senior_accessibility": "senior driver or accessibility need",
    "healthcare_worker": "healthcare worker on duty",
    "emergency_vehicle": "emergency or healthcare service vehicle",
}

# Real ranking between the declared categories, used ONLY to resolve a
# genuine conflict — two people wanting the very next slot on the same
# connector. Higher number wins. A category beats no category; no
# category (including a queue slot earned only through low battery,
# which has no stated hierarchy of its own) always ranks 0. This
# ranking does not change who is ELIGIBLE to queue (see weighting_mode
# above) — only who wins when two eligible requests collide.
PRIORITY_RANK = {
    "emergency_vehicle": 3,
    "healthcare_worker": 2,
    "senior_accessibility": 1,
}


def priority_rank(priority_category) -> int:
    return PRIORITY_RANK.get(priority_category, 0)


def weighting_mode(priority_category, current_battery_pct) -> str:
    """Returns 'reliability', 'price', or 'balanced'."""
    if priority_category:
        return "reliability"
    if current_battery_pct is not None:
        if current_battery_pct < LOW_BATTERY_THRESHOLD_PCT:
            return "reliability"
        if current_battery_pct >= HIGH_BATTERY_THRESHOLD_PCT:
            return "price"
    return "balanced"


def weights_for(priority_category, current_battery_pct) -> dict:
    mode = weighting_mode(priority_category, current_battery_pct)
    if mode == "reliability":
        return RELIABILITY_WEIGHTS
    if mode == "price":
        return PRICE_WEIGHTS
    return BALANCED_WEIGHTS


def reason_for(priority_category, current_battery_pct) -> str:
    mode = weighting_mode(priority_category, current_battery_pct)
    if mode == "reliability":
        if priority_category:
            label = PRIORITY_CATEGORY_LABELS.get(priority_category, priority_category)
            return (f"Reliability weighting — self-declared priority: {label}. "
                     f"Distance weighted more heavily than price.")
        return (f"Reliability weighting — battery below {LOW_BATTERY_THRESHOLD_PCT:.0f}%: "
                f"distance weighted more heavily than price.")
    if mode == "price":
        return (f"Price weighting — battery at or above {HIGH_BATTERY_THRESHOLD_PCT:.0f}%: "
                f"price weighted more heavily than distance.")
    return "Balanced weighting — distance and price weighted equally."
