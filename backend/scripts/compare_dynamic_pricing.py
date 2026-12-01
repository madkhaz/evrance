"""
Finds and compares stations by power tier, showing each one's real
power rating, region, site-type domain, and current live demand
prediction for that (region, domain) — so you can pick two stations
that are genuinely comparable (same tier) but differ in demand
(different region and/or domain) to see dynamic pricing actually
differ.

IMPORTANT — why two same-tier, same-region, same-domain stations
show the SAME price: demand is predicted per (region x domain) GROUP,
not per individual station (see app/inference/demand_service.py).
Two stations sharing a region and domain get the identical demand
prediction, and since power tier sets the price band and demand only
picks where within that band you land, identical tier + identical
demand = identical price. To see a real difference, compare stations
that differ in region and/or domain, not just any two stations.

Usage:
    python scripts/compare_dynamic_pricing.py
    python scripts/compare_dynamic_pricing.py --tier fast   # standard | accelerated | fast | ultra_fast
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
from app.services.dynamic_pricing import price_band_for_power, dynamic_price_for_station


def tier_name(power_kw: float) -> str:
    if power_kw < 22:
        return "standard"
    elif power_kw < 50:
        return "accelerated"
    elif power_kw < 150:
        return "fast"
    else:
        return "ultra_fast"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--tier", choices=["standard", "accelerated", "fast", "ultra_fast"],
                     help="Only show this power tier (otherwise shows all)")
    args = ap.parse_args()

    client = httpx.Client(base_url=args.base_url, timeout=30)
    stations = client.get("/stations/map").json()

    rows = []
    for s in stations:
        if s["station_type"] != "public_irve" or s["gratuit"] or s.get("price_per_kwh"):
            continue  # only dynamically-priced public stations
        for c in s["connectors"]:
            power = c["puissance_nominale"]
            tier = tier_name(power)
            if args.tier and tier != args.tier:
                continue
            region = s.get("region") or "?"
            domain = s.get("demand_domain") or "?"

            demand_norm = None
            price = None
            try:
                pred = client.get("/ai/predict-demand",
                                   params={"region": region, "domain": domain}).json()
                if "predicted_demand_norm" in pred:
                    demand_norm = pred["predicted_demand_norm"]
                    price = dynamic_price_for_station(power, demand_norm)
            except Exception:
                pass

            rows.append((s["nom_station"], power, tier, region, domain, demand_norm, price))

    rows.sort(key=lambda r: (r[2], r[1]))

    print(f"{'Station':<35} {'Power':>7} {'Tier':<11} {'Region':<22} {'Domain':<28} {'Demand':>7} {'Price':>7}")
    print("-" * 130)
    for name, power, tier, region, domain, demand, price in rows:
        demand_str = f"{demand:.2f}" if demand is not None else "n/a"
        price_str = f"€{price:.3f}" if price is not None else "n/a"
        print(f"{name[:34]:<35} {power:>5.0f}kW {tier:<11} {region[:21]:<22} {domain[:27]:<28} {demand_str:>7} {price_str:>7}")

    print("\nTo see a real price difference: pick two rows with the SAME tier "
          "but a DIFFERENT region or domain — same tier + same region + same "
          "domain will always show the same price (see the note in this "
          "script's docstring for why).")


if __name__ == "__main__":
    main()
