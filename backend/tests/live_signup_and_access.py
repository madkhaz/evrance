"""
Live test of this release (run with the server up on :8000):
  signup details + consent rules, password hashing, old-database upgrade,
  restricted public stations, queue-booking regression, and the guarantee that
  gender / date of birth never change a price, a ranking or a booking outcome.
"""
import json, sqlite3, sys, httpx

DB = sys.argv[1] if len(sys.argv) > 1 else "t.db"
c = httpx.Client(base_url="http://localhost:8000", timeout=60)
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not ok: fails.append(name)

CAR = dict(car_make="Tesla", car_model="Model 3", car_year=2024)
def signup(email, **kw):
    body = dict(email=email, hashed_password="secret123", full_name="T", **CAR); body.update(kw)
    return c.post("/auth/signup", json=body)

# --- 1. old database was upgraded in place, legacy plaintext user can still log in and is upgraded
#        (only runs when the database was prepared with a pre-hashing 'legacy@example.fr' account;
#         see tests/README.md for how to build one)
legacy = sqlite3.connect(DB).execute("select 1 from users where email='legacy@example.fr'").fetchone()
if legacy:
    r = c.post("/auth/login", json={"email": "legacy@example.fr", "hashed_password": "oldpass1"})
    check("legacy (pre-hashing) account can log in after upgrade", r.status_code == 200, r.text[:80])
    row = sqlite3.connect(DB).execute("select hashed_password from users where email='legacy@example.fr'").fetchone()
    check("legacy password was re-saved as a bcrypt hash", row and row[0].startswith("$2"))
else:
    print("SKIP legacy-account checks (no legacy@example.fr in this database)")

# --- 2. signup with details
r = signup("full@example.fr", date_of_birth="1990-05-17", gender="female", personal_data_consent=True)
check("signup with DOB + gender + consent -> 201", r.status_code == 201, r.text[:100])
j = r.json()
check("response gives gender and age band, not the exact date of birth",
      j.get("gender") == "female" and j.get("age_band") in ("25-34", "35-44") and "date_of_birth" not in j, str(j.get("age_band")))
full_id = j["id"]
r = signup("plain@example.fr"); plain_id = r.json()["id"]
check("signup without any details -> 201, age_band null", r.status_code == 201 and r.json()["age_band"] is None)
check("DOB without consent rejected (422)", signup("a1@example.fr", date_of_birth="1990-05-17").status_code == 422)
check("gender without consent rejected (422)", signup("a2@example.fr", gender="male").status_code == 422)
check("unknown gender value rejected (422)", signup("a3@example.fr", gender="x", personal_data_consent=True).status_code == 422)
check("under-18 date of birth rejected (422)", signup("a4@example.fr", date_of_birth="2015-01-01", personal_data_consent=True).status_code == 422)
check("future date of birth rejected (422)", signup("a5@example.fr", date_of_birth="2099-01-01", personal_data_consent=True).status_code == 422)
check("age over 110 rejected (422)", signup("a6@example.fr", date_of_birth="1850-01-01", personal_data_consent=True).status_code == 422)
check("short password rejected (400)", signup("a7@example.fr", hashed_password="abc").status_code == 400)
row = sqlite3.connect(DB).execute("select hashed_password, date_of_birth, gender from users where email='full@example.fr'").fetchone()
check("stored password is a bcrypt hash, never the plain text", row[0].startswith("$2") and "secret123" not in row[0])
check("login works with the right password", c.post("/auth/login", json={"email": "full@example.fr", "hashed_password": "secret123"}).status_code == 200)
check("login fails with a wrong password (401)", c.post("/auth/login", json={"email": "full@example.fr", "hashed_password": "nope-nope"}).status_code == 401)

# --- 3. stations: a paid shared home charger, plus real public stations (one made restricted)
def home(owner, name, lat=45.7501, lon=4.8501):
    r = c.post(f"/home-chargers?owner_id={owner}", json=dict(nom_station=name, adresse="x", latitude=lat, longitude=lon,
        gratuit=False, price_per_kwh=0.30, availability_schedule={d: ["00:00-23:59"] for d in "mon tue wed thu fri sat sun".split()},
        connectors=[dict(charger_type="type_2", puissance_nominale=22.0)]))
    return r.json()["id"], r.json()["connectors"][0]["id"]
sid, cid = home(plain_id, "Neutrality home charger")
sug = lambda uid: c.get("/stations/suggest", params=dict(lat=45.75, lon=4.85, user_id=uid, current_battery_pct=10, limit=20)).json()
a, b = sug(full_id), sug(plain_id)
check("shared home charger (default 'Accès réservé') is still suggested", any(s["station_id"] == sid for s in a["suggestions"]))
check("suggestions are IDENTICAL for a user with gender/DOB and one without", a == b)

def book(uid):
    r = c.post("/reservations", params={"user_id": uid}, json=dict(station_id=sid, connector_id=cid,
        start_time="2030-06-04T10:00:00", battery_pct_at_reservation=30, target_pct=80))
    return r
r1 = book(full_id); r1j = r1.json()
if r1.status_code == 201: c.post(f"/reservations/{r1j['id']}/cancel")
r2 = book(plain_id); r2j = r2.json()
if r2.status_code == 201: c.post(f"/reservations/{r2j['id']}/cancel")
same = r1.status_code == r2.status_code == 201 and all(r1j[k] == r2j[k] for k in ("price_per_kwh_used", "total_cost", "estimated_duration_minutes", "energy_needed_kWh", "is_peak_hour"))
check("booking price, duration, energy identical with and without gender/DOB", same, f"{r1j.get('total_cost')} vs {r2j.get('total_cost')}")

# restricted public station
pub = c.get("/stations/map", params=dict(lat=45.75, lon=4.85, radius_km=15)).json()
public = [s for s in pub if s.get("station_type") == "public_irve"]
check("real public stations are present (imported)", len(public) > 5, str(len(public)))
target = public[0]; tid, tcid = target["id"], target["connectors"][0]["id"]
con = sqlite3.connect(DB); con.execute("update stations set condition_acces='Accès réservé' where id=?", (tid,)); con.commit(); con.close()
pub2 = c.get("/stations/map", params=dict(lat=45.75, lon=4.85, radius_km=15)).json()
check("map still lists the restricted station, with condition_acces for the badge",
      any(s["id"] == tid and s["condition_acces"] == "Accès réservé" for s in pub2))
check("restricted public station is left out of suggestions", all(s["station_id"] != tid for s in sug(plain_id)["suggestions"]))
r = c.post("/reservations", params={"user_id": plain_id}, json=dict(station_id=tid, connector_id=tcid,
    start_time="2030-06-04T10:00:00", battery_pct_at_reservation=30, target_pct=80))
check("booking a restricted public station is refused (403)", r.status_code == 403, r.json().get("detail", "")[:60])

# --- 4. queue-booking regression (priority users) after the changes
em = signup("em@example.fr", priority_category="emergency_vehicle").json()["id"]
rg = signup("rg@example.fr").json()["id"]
sid2, cid2 = home(plain_id, "Queue test", 45.7502, 4.8502)
c.patch(f"/connectors/{cid2}/simulate", json=dict(current_occupation="occupe", current_state="en_service", until_minutes=30))
body = dict(station_id=sid2, connector_id=cid2, start_time="2030-06-04T10:00:00", battery_pct_at_reservation=60, target_pct=80)
check("regular user still cannot book a busy charger (400)", c.post("/reservations", params={"user_id": rg}, json=body).status_code == 400)
check("emergency-vehicle user still queues behind it (201)", c.post("/reservations", params={"user_id": em}, json=body).status_code == 201)

# --- 5. withdrawing personal details
r = c.delete(f"/auth/users/{full_id}/personal-data")
check("removing personal details clears gender and age band", r.status_code == 200 and r.json()["gender"] is None and r.json()["age_band"] is None)
row = sqlite3.connect(DB).execute("select date_of_birth, gender, personal_data_consent from users where id=?", (full_id,)).fetchone()
check("database row is actually cleared", row[0] is None and row[1] is None and not row[2])

print(f"\n{'ALL PASSED' if not fails else 'FAILED: ' + ', '.join(fails)}")
sys.exit(1 if fails else 0)
