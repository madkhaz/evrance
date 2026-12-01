"""
Optional personal details collected at signup: date of birth and gender.

DESIGN RULE (checked by tests/live_signup_and_access.py and enforced by construction):
these fields are stored with the user's consent and are NEVER read by pricing,
priority, queueing, station ranking or reservation logic. Two drivers who differ
only in date of birth or gender must always get identical prices, suggestions
and booking outcomes. Gender in particular must never influence a price or a
priority decision (EU rules bar gender-based price differences).

Priority is a separate, self-declared category (see app/services/priority.py).
"""
from datetime import date
from typing import Optional

GENDERS = {"female", "male", "non_binary"}  # None = prefer not to say
MIN_AGE_YEARS, MAX_AGE_YEARS = 18, 110

AGE_BANDS = [(18, 24, "18-24"), (25, 34, "25-34"), (35, 44, "35-44"),
             (45, 54, "45-54"), (55, 64, "55-64")]


def age_on(dob: date, today: Optional[date] = None) -> int:
    today = today or date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def age_band_for(dob: Optional[date], today: Optional[date] = None) -> Optional[str]:
    """Coarse band only; the exact age is never returned by the API."""
    if dob is None:
        return None
    age = age_on(dob, today)
    for lo, hi, label in AGE_BANDS:
        if lo <= age <= hi:
            return label
    return "65+" if age >= 65 else None
