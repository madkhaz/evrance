"""
Simulates a realistic multi-user load against the running backend, so
you can actually SHOW the AI model reacting to demand — not just a
single canned prediction.

What it does, step by step:
  1. Signs up N fake drivers with real cars (random picks from a real
     car pool)
  2. Books reservations for them across a simulated "day" — with a
     deliberate MORNING RUSH (8-9am) and EVENING RUSH (18-19h) so there's
     an actual pattern to detect, not random noise
  3. For each simulated hour, computes how many concurrent
     reservations exist and pushes that as a REAL observation via
     POST /ai/ingest (region + domain you choose)
  4. Calls POST /ai/retrain-full so the deployed model actually learns
     from this newly ingested batch
  5. Calls GET /ai/predict-demand before and after, and GET
     /ai/compare-models, so you can show the numbers changing as a
     direct result of the simulated load — not a static demo

Usage:
    python scripts/simulate_load.py --n-users 30 --n-days 3 \
        --region "Île-de-France" --domain "Entreprise, ouvert au public"

Requires the backend to be running and already seeded with at least
one station (run scripts/import_irve.py first) and holding at least
one connector for the reservations to attach to.

FIX (see the run history): emails used to be deterministic
(simuser{i}_{seed}@example.fr), so re-running the script — or running
it after a prior run's accounts were still in the DB — made every
signup fail with 400 "already exists" once we added duplicate-email
rejection, silently leaving user_ids empty and crashing on the first
random.choice(). Fixed two ways: emails are now unique per run (a
timestamp is mixed in), and every failed signup is now printed instead
of silently skipped.
"""
import argparse
import random
import time
from datetime import datetime, timedelta

import httpx

REAL_CAR_POOL = [
    ("Tesla", "Model 3", 2024),
    ("Renault", "5 E-Tech", 2025),
    ("Peugeot", "e-208", 2024),
    ("Volkswagen", "ID.3", 2024),
    ("Hyundai", "Kona Electric", 2024),
]


def rush_weighted_hour(rng: random.Random) -> int:
    """Picks an hour with morning/evening rush bias, so the simulated
    data has a genuine pattern for the model to pick up on."""
    r = rng.random()
    if r < 0.35:
        return rng.choice([7, 8, 9])       # morning rush
    elif r < 0.70:
        return rng.choice([17, 18, 19])    # evening rush
    else:
        return rng.randint(0, 23)          # background traffic


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--n-users", type=int, default=30)
    ap.add_argument("--n-days", type=int, default=3)
    ap.add_argument("--region", default="Île-de-France")
    ap.add_argument("--domain", default="Entreprise, ouvert au public")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--busy-fraction", type=float, default=0.3,
                     help="Fraction of real imported connectors to leave genuinely busy "
                          "after the simulation, with real random durations, so a demo "
                          "right after running this script shows a realistic mix of busy "
                          "and available stations (see step 9 below) instead of every "
                          "connector reverting to libre.")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    client = httpx.Client(base_url=args.base_url, timeout=60)

    # unique per run, so re-running the script never collides with
    # accounts a previous run already created
    run_id = int(time.time())

    # 1. find a real station+connector to reserve against
    stations = client.get("/stations/map").json()
    if not stations:
        print("No stations found — run scripts/import_irve.py first.")
        return
    target = stations[0]
    connector_id = target["connectors"][0]["id"]
    print(f"Reserving against: {target['nom_station']} (connector {connector_id})")

    # 2. baseline prediction BEFORE any of this simulated load
    r = client.get("/ai/predict-demand", params={"region": args.region, "domain": args.domain})
    print("\nBEFORE simulation:", r.json())

    # 3. sign up N fake drivers
    print(f"\nSigning up {args.n_users} simulated drivers...")
    user_ids = []
    for i in range(args.n_users):
        make, model, year = rng.choice(REAL_CAR_POOL)
        r = client.post("/auth/signup", json={
            "email": f"simuser{i}_{run_id}@example.fr",
            "hashed_password": "x",
            "full_name": f"Sim User {i}",
            "car_make": make, "car_model": model, "car_year": year,
        })
        if r.status_code == 201:
            user_ids.append(r.json()["id"])
        else:
            print(f"  signup failed for user {i}: {r.status_code} {r.text}")
    print(f"{len(user_ids)} users created.")

    if not user_ids:
        print("\nNo users were created — check the error(s) above "
              "(common cause: backend not running, or a validation error "
              "in the signup payload). Aborting before the reservation step.")
        return

    # 4. simulate reservations across n_days, with rush-hour bias, and
    # track concurrent reservation counts per hour for the ingest step
    start_date = datetime.now().replace(minute=0, second=0, microsecond=0)
    hourly_counts = {}  # (day_offset, hour) -> count of concurrent reservations

    print(f"\nBooking reservations across {args.n_days} simulated days...")
    n_booked = 0
    for day in range(args.n_days):
        for _ in range(args.n_users):  # roughly one booking attempt per user per day
            uid = rng.choice(user_ids)
            hour = rush_weighted_hour(rng)
            start = start_date + timedelta(days=day, hours=hour)
            end = start + timedelta(hours=1)

            r = client.post("/reservations", params={"user_id": uid}, json={
                "station_id": target["id"],
                "connector_id": connector_id,
                "start_time": start.isoformat(),
                "end_time": end.isoformat(),
                "battery_pct_at_reservation": rng.uniform(10, 60),
                "target_pct": rng.uniform(70, 100),
            })
            if r.status_code == 201:
                n_booked += 1
                key = (day, hour)
                hourly_counts[key] = hourly_counts.get(key, 0) + 1
                # free the connector right away so the next simulated
                # booking (possibly a different user, same connector)
                # isn't blocked by "one active reservation at a time"
                # or a busy connector — this script is about generating
                # a realistic DEMAND SIGNAL, not real concurrent holds
                res_id = r.json()["id"]
                client.post(f"/reservations/{res_id}/cancel")

    print(f"{n_booked} reservations booked.")

    # 5. push these as real observations into the demand time series
    print(f"\nIngesting {len(hourly_counts)} hourly demand observations "
          f"into {args.region} / {args.domain}...")
    for (day, hour), count in hourly_counts.items():
        ts = start_date + timedelta(days=day, hours=hour)
        client.post("/ai/ingest", json={
            "region": args.region, "domain": args.domain,
            "horodatage": ts.isoformat(), "active_sessions": count * 8,
            # scaled up (*8) so it's comparable in magnitude to the real
            # regional data already in the series, which aggregates many
            # more real stations than this single-station simulation
        })

    # 6. retrain the ACTUAL deployed model on this real new data
    print("\nRetraining the deployed model on newly ingested data...")
    r = client.post("/ai/retrain-full", params={"epochs": 5})
    print("Retrain result:", r.json())

    # 7. show the prediction after
    r = client.get("/ai/predict-demand", params={"region": args.region, "domain": args.domain})
    print("\nAFTER simulation:", r.json())

    # 8. full model comparison for the report/demo
    r = client.get("/ai/compare-models")
    print("\nModel comparison (unaffected by this simulated batch — evaluated "
          "on the original fixed real test set):")
    print(r.json())

    # 9. leave a realistic mix of genuinely BUSY connectors behind.
    # Every connector this script touches gets cancelled immediately
    # after booking (see step 4) so the demand signal doesn't get
    # blocked by "one active reservation at a time" — but that also
    # means a demo run right after this script shows every station as
    # available, which isn't realistic and doesn't show off the
    # busy-until / wait-time features (Section B.7-8). This step marks
    # a random subset of the REAL imported connectors busy, with real
    # random durations — most within the 60-minute suggestion window,
    # a couple deliberately longer to demonstrate correct exclusion.
    print(f"\nMarking ~{args.busy_fraction:.0%} of real connectors busy for the demo...")
    stations = client.get("/stations/map").json()
    all_connectors = [c["id"] for s in stations for c in s["connectors"]]
    rng.shuffle(all_connectors)
    n_busy = int(len(all_connectors) * args.busy_fraction)
    busy_connector_ids = all_connectors[:n_busy]

    marked = []
    for cid in busy_connector_ids:
        # mostly realistic short waits (demonstrable in the suggestion
        # endpoint), a few deliberately over the 60-minute cutoff
        if rng.random() < 0.85:
            minutes = rng.randint(5, 55)
        else:
            minutes = rng.randint(65, 180)
        r = client.patch(f"/connectors/{cid}/simulate", json={
            "current_occupation": "occupe", "current_state": "en_service",
            "until_minutes": minutes,
        })
        if r.status_code == 200:
            marked.append((cid, minutes))

    print(f"{len(marked)} connectors marked busy:")
    for cid, minutes in marked:
        tag = "within suggestion window" if minutes <= 60 else "excluded — too long a wait"
        print(f"  connector {cid}: busy for {minutes} min ({tag})")


if __name__ == "__main__":
    main()
