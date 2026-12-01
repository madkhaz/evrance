"""
Resolves a real region name from (lat, lon) — nearest-region-center
match using the same 6 regional-capital coordinates the weather data
was fetched for (Paris, Lyon, Bordeaux, Toulouse, Strasbourg,
Marseille), and maps a station's type to one of the 5 real Advenir
usage-domain categories the demand model was trained on.

Used so every station carries a REAL region + domain instead of the
app hardcoding 'Île-de-France' / 'Entreprise, ouvert au public' for
every prediction regardless of which station is actually being viewed.
"""
import math

# same coordinates used to fetch the real weather data (weather_6regions.csv)
REGION_CENTERS = {
    "Île-de-France": (48.8566, 2.3522),
    "Auvergne-Rhône-Alpes": (45.75, 4.85),
    "Nouvelle-Aquitaine": (44.8378, -0.5792),
    "Occitanie": (43.6047, 1.4442),
    "Grand Est": (48.5734, 7.7521),
    "Provence-Alpes-Côte d'Azur": (43.2965, 5.3698),
}


def nearest_region(lat: float, lon: float) -> str:
    """Simple nearest-center match (Euclidean on lat/lon is fine at
    this scale/precision — good enough to pick the right one of 6
    well-separated French regions, not for precise distance)."""
    best_region, best_dist = None, float("inf")
    for region, (r_lat, r_lon) in REGION_CENTERS.items():
        d = math.hypot(lat - r_lat, lon - r_lon)
        if d < best_dist:
            best_dist = d
            best_region = region
    return best_region


# Maps real IRVE implantation_station values to the 5 real Advenir
# usage-domain categories the demand model was trained on.
IMPLANTATION_TO_DOMAIN = {
    "Voirie": "Collectivité",
    "Parking public": "Collectivité",
    "Parking privé à usage public": "Entreprise, ouvert au public",
    "Station dédiée à la recharge rapide": "Entreprise, ouvert au public",
    "Parking privé réservé à la clientèle": "Entreprise, privé",
}
DEFAULT_PUBLIC_DOMAIN = "Entreprise, ouvert au public"
HOME_CHARGER_DOMAIN = "Résidentiel collectif"


def domain_for_implantation(implantation_station) -> str:
    if not implantation_station:
        return DEFAULT_PUBLIC_DOMAIN
    return IMPLANTATION_TO_DOMAIN.get(implantation_station, DEFAULT_PUBLIC_DOMAIN)
