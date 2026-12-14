"""
simulate_raw.py - builds data_raw.csv (simulated FlyArystan flight log, Jan-Aug 2026).

Real anchors (see data_note.pdf for links):
  * FlyArystan OTP Jan-Aug 2026 = 81% (DKnews / Bizmedia, Sep 2026)  -> calibration target
  * Reactionary (knock-on) delay = ~46% of delay minutes in Europe (EUROCONTROL CODA 2024)
  * Delay causes named by FlyArystan itself: turnaround, crew duty limits, ground handling,
    technical checks, weather (BES.media, 19 Dec 2025)
  * Real FlyArystan domestic routes and approximate block times (public schedules)

Everything else is generated here with a fixed seed, so anyone gets the same file.
The raw file is made "dirty" on purpose (formats, languages, duplicates, impossible values),
the way an ops export usually looks. Cleaning is in analysis.ipynb / clean_and_test.py.
"""
import numpy as np
import pandas as pd

SEED = 2026
rng = np.random.default_rng(SEED)

# --- route network (block time in minutes, one way) -------------------------
ROUTES = {
    "ALA": {"NQZ": 100, "CIT": 75, "KGF": 90, "GUW": 180, "SCO": 190, "UKK": 85},
    "NQZ": {"ALA": 100, "CIT": 120, "GUW": 150, "AKX": 120, "PWQ": 60, "KGF": 45},
}
N_AIRCRAFT = 8                      # sample of 8 aircraft lines (assumption, not the full fleet)
SEATS = 188                         # A320neo single-class layout
DATES = pd.date_range("2026-01-01", "2026-08-31", freq="D")
TURN_OPTIONS = np.array([30, 35, 40, 45, 50, 60])
TURN_WEIGHTS = np.array([0.22, 0.26, 0.20, 0.14, 0.10, 0.08])   # low-cost carriers plan tight turns

CAUSES = ["none", "technical", "ground_handling", "weather", "crew", "atc_airport"]


def season_of(d):
    return "winter" if d.month in (1, 2, 12) else ("summer" if d.month in (6, 7, 8) else "spring")


def primary_delay(d, hour, leg):
    """Delay that starts at this flight itself (not inherited). Returns (minutes, cause)."""
    s = season_of(d)
    p = {"technical": 0.028, "ground_handling": 0.040, "weather": 0.020, "crew": 0.010, "atc_airport": 0.025}
    if s == "winter":
        p["weather"] = 0.070          # snow, de-icing
    if s == "summer":
        p["ground_handling"] = 0.040  # peak volumes
        p["atc_airport"] = 0.025
        p["weather"] = 0.012
    if leg >= 4:
        p["crew"] = 0.030             # crews closer to duty-time limits late in the day
    r = rng.random()
    acc = 0.0
    for cause, prob in p.items():
        acc += prob
        if r < acc:
            scale = {"technical": 38, "ground_handling": 16, "weather": 28, "crew": 30, "atc_airport": 14}[cause]
            mins = rng.gamma(1.6, scale)
            if cause == "technical" and rng.random() < 0.05:
                mins += rng.uniform(180, 420)   # rare long AOG event
            return round(mins), cause
    return 0, "none"


rows = []
fid = 0
for d in DATES:
    s = season_of(d)
    for ac in range(1, N_AIRCRAFT + 1):
        base = "ALA" if ac <= 5 else "NQZ"
        n_pairs = rng.choice([2, 3], p=[0.35, 0.65])
        if s == "summer":
            n_pairs = rng.choice([2, 3], p=[0.15, 0.85])
        t = pd.Timestamp(d) + pd.Timedelta(minutes=int(rng.choice([360, 390, 420, 450])))
        loc = base
        prev_arr_actual = None
        prev_arr_delay = np.nan
        legs = []
        dests = rng.choice(list(ROUTES[base].keys()), size=n_pairs, replace=True)
        for dst in dests:
            legs += [(base, dst), (dst, base)]
        for leg_no, (o, de) in enumerate(legs, start=1):
            block = ROUTES[o][de] if o in ROUTES else ROUTES[de][o]
            pax = int(min(SEATS, max(40, rng.normal(158 if s == "summer" else 140, 22))))
            if leg_no == 1:
                sched_dep = t
                sched_turn = np.nan
                ready = sched_dep
            else:
                sched_turn = int(rng.choice(TURN_OPTIONS, p=TURN_WEIGHTS))
                sched_dep = prev_sched_arr + pd.Timedelta(minutes=sched_turn)
                # minutes the ground team really needs: base 26 + more for full planes + noise
                need = 25 + max(0, pax - 155) * 0.08 + rng.normal(0, 4)
                ready = prev_arr_actual + pd.Timedelta(minutes=need)
            reactionary = max(0.0, (ready - sched_dep).total_seconds() / 60)
            prim, cause = primary_delay(d, sched_dep.hour, leg_no)
            dep_delay = reactionary + prim
            if dep_delay == 0:
                dep_delay = rng.choice([-5, -3, -2, 0, 0, 0, 1, 2, 3, 4])  # early/near on-time
            dep_delay = round(dep_delay)
            block_actual = block + rng.normal(0, 6) - (4 if dep_delay > 30 else 0)  # crews make up a bit
            arr_delay = round(dep_delay + (block_actual - block))
            sched_arr = sched_dep + pd.Timedelta(minutes=block)
            arr_actual = sched_arr + pd.Timedelta(minutes=arr_delay)
            fid += 1
            rows.append({
                "flight_id": f"FS{fid:06d}",
                "flight_date": d.date(),
                "aircraft_id": f"AC{ac:02d}",
                "rotation_leg": leg_no,
                "origin": o,
                "destination": de,
                "sched_dep_local": sched_dep,
                "sched_turn_min": sched_turn,
                "inbound_arr_delay_min": prev_arr_delay if leg_no > 1 else np.nan,
                "pax_booked": pax,
                "block_time_sched_min": block,
                "primary_cause": cause,
                "primary_delay_min": prim,
                "reactionary_delay_min": round(reactionary),
                "dep_delay_min": dep_delay,
                "arr_delay_min": arr_delay,
            })
            prev_sched_arr = sched_arr
            prev_arr_actual = arr_actual
            prev_arr_delay = arr_delay

df = pd.DataFrame(rows)

# ---------------------------------------------------------------------------
# Make it dirty, like a real export
# ---------------------------------------------------------------------------
raw = df.copy()
n = len(raw)
raw["flight_date"] = raw["flight_date"].astype(str)
raw["sched_dep_local"] = raw["sched_dep_local"].dt.strftime("%Y-%m-%d %H:%M")

# 1) mixed date formats (dd.mm.yyyy from a Russian-locale system)
idx = rng.choice(n, size=int(n * 0.25), replace=False)
raw.loc[idx, "flight_date"] = pd.to_datetime(raw.loc[idx, "flight_date"]).dt.strftime("%d.%m.%Y")
idx = rng.choice(n, size=int(n * 0.10), replace=False)
raw.loc[idx, "sched_dep_local"] = pd.to_datetime(raw.loc[idx, "sched_dep_local"]).dt.strftime("%d.%m.%Y %H:%M")

# 2) cause labels in Russian / English / different case
ru = {"none": "нет", "technical": "техника", "ground_handling": "наземное обслуживание",
      "weather": "погода", "crew": "экипаж", "atc_airport": "аэропорт/УВД"}
idx = rng.choice(n, size=int(n * 0.30), replace=False)
raw.loc[idx, "primary_cause"] = raw.loc[idx, "primary_cause"].map(ru)
idx = rng.choice(n, size=int(n * 0.10), replace=False)
raw.loc[idx, "primary_cause"] = raw.loc[idx, "primary_cause"].str.upper().str.replace("_", " ")

# 3) airport codes with spaces / lowercase
idx = rng.choice(n, size=int(n * 0.08), replace=False)
raw.loc[idx, "origin"] = " " + raw.loc[idx, "origin"].str.lower()
idx = rng.choice(n, size=int(n * 0.08), replace=False)
raw.loc[idx, "destination"] = raw.loc[idx, "destination"].str.lower() + " "

# 4) delay written as h:mm or with "мин" in some rows
raw["dep_delay_min"] = raw["dep_delay_min"].astype(object)
idx = rng.choice(np.where(df["dep_delay_min"] >= 60)[0], size=150, replace=False)
raw.loc[idx, "dep_delay_min"] = [f"{v // 60}:{v % 60:02d}" for v in df.loc[idx, "dep_delay_min"]]
idx = rng.choice(np.where((df["dep_delay_min"] >= 0) & (df["dep_delay_min"] < 60))[0], size=200, replace=False)
raw.loc[idx, "dep_delay_min"] = [f"{v} мин" for v in df.loc[idx, "dep_delay_min"]]

# 5) missing values with different codes
raw["pax_booked"] = raw["pax_booked"].astype(object)
idx = rng.choice(n, size=int(n * 0.03), replace=False)
raw.loc[idx, "pax_booked"] = rng.choice(["", "н/д", "NA"], size=len(idx))
idx = rng.choice(n, size=int(n * 0.015), replace=False)
raw.loc[idx, "arr_delay_min"] = np.nan

# 6) impossible values
idx = rng.choice(n, size=25, replace=False)
raw.loc[idx, "pax_booked"] = rng.choice([0, 250, 999, -1], size=25)
idx = rng.choice(n, size=12, replace=False)
raw.loc[idx, "arr_delay_min"] = -999           # system sentinel
idx = rng.choice(n, size=10, replace=False)
raw.loc[idx, "block_time_sched_min"] = 0

# 7) exact duplicate rows (double export)
dups = raw.sample(n=int(n * 0.015), random_state=SEED)
raw = pd.concat([raw, dups]).sample(frac=1, random_state=SEED).reset_index(drop=True)

raw.to_csv("data_raw.csv", index=False)
print("rows:", len(raw), "cols:", raw.shape[1])
