"""
Access rules for PUBLIC charge points. The real IRVE dataset marks each public point
"Accès libre" (open to anyone) or "Accès réservé" (restricted: staff, residents, hotel
guests, fleet vehicles). A restricted public point is not offered to drivers: it is
badged on the map, left out of suggestions, and cannot be booked.

Shared HOME chargers are deliberately excluded from this rule: their condition_acces
defaults to "Accès réservé" (meaning "private property, book through the app"), and
they are exactly the chargers owners list so that others can reserve them.
"""
from app.models.models import StationType

RESTRICTED_MESSAGE = ("This charge point has restricted access (staff, residents, guests or fleet "
                      "vehicles only) and can't be booked here.")


def is_restricted(station) -> bool:
    if station.station_type != StationType.PUBLIC_IRVE:
        return False
    value = (getattr(station, "condition_acces", None) or "").strip().casefold()
    return value in ("accès réservé", "acces reserve", "accès reservé")
