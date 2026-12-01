"""
Resolves the real price-per-kWh for a station at a given time — the
exact same logic used at actual booking time (app/api/reservations.py),
extracted here so it can also be used by the station-suggestion
endpoint without duplicating (and risking drifting from) the real
pricing rules.

Precedence, unchanged from the original reservation-time logic:
  1. Free stations -> 0
  2. A real operator-published price -> that price, TOU-adjusted
  3. No published price (most public IRVE stations) -> demand-scaled
     real French power-tier band, TOU-adjusted
"""
from app.models.models import StationType
from app.services.tou_pricing import is_peak_hour, effective_price_per_kwh
from app.services.dynamic_pricing import dynamic_price_for_station
from app.inference.demand_service import predict_demand
from app.inference.station_demand import station_demand


def resolve_price_per_kwh(station, connector, at_time):
    """Returns (price_per_kwh: float, is_peak: bool, demand_norm: float|None)."""
    peak = is_peak_hour(at_time)

    if station.gratuit:
        return 0.0, peak, None

    base_price = station.price_per_kwh
    demand_norm = None

    if base_price is None and station.station_type == StationType.PUBLIC_IRVE:
        demand_norm = 0.5  # neutral fallback if the model has no history yet
        forecast = station_demand(station, at_time)   # per-station LSTM (Paris model stations)
        if forecast is not None:
            demand_norm = forecast["demand_index"]
        elif station.region and station.demand_domain:
            try:
                prediction = predict_demand(station.region, station.demand_domain)
                if "predicted_demand_norm" in prediction:
                    demand_norm = prediction["predicted_demand_norm"]
            except Exception:
                pass
        base_price = dynamic_price_for_station(connector.puissance_nominale, demand_norm)

    price = effective_price_per_kwh(base_price, at_time) if base_price is not None else None
    return price, peak, demand_norm
