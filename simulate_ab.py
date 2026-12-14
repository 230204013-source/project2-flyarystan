"""
simulate_ab.py - planned A/B pilot of the fix, simulated (Goldratt step 2, "exploit").

Same model and parameters as simulate_raw.py, new period (Sep-Nov 2026) and new seed.
Each aircraft-day is randomly put in group A (control, schedule as today) or
group B (fix: tight turns <= 35 min from the 3rd flight on get +10 min).
Purpose: show how the fix should be tested (H0: OTP is the same in A and B) and
check that a 3-month pilot on 8 aircraft is big enough to see the effect.
This is NOT evidence that the fix works in reality; only a real pilot can show that.
Output: data_ab_pilot.csv (already clean, no dirt added).
"""
import numpy as np
import pandas as pd

SEED = 2027
EXTRA_MIN = 10
rng = np.random.default_rng(SEED)

# --- route network (block time in minutes, one way) -------------------------
ROUTES = {
    "ALA": {"NQZ": 100, "CIT": 75, "KGF": 90, "GUW": 180, "SCO": 190, "UKK": 85},
    "NQZ": {"ALA": 100, "CIT": 120, "GUW": 150, "AKX": 120, "PWQ": 60, "KGF": 45},
}
N_AIRCRAFT = 8                      # sample of 8 aircraft lines (assumption, not the full fleet)
SEATS = 188                         # A320neo single-class layout
DATES = pd.date_range("2026-09-01", "2026-11-30", freq="D")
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
        treated = bool(rng.random() < 0.5)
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
                if treated and leg_no >= 3 and sched_turn <= 35:
                    sched_turn += EXTRA_MIN   # the fix: +10 min on tight late-day turns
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
                "flight_id": f"AB{fid:06d}",
                "group": "B_fix" if treated else "A_control",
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

ab = pd.DataFrame(rows)
ab["on_time_15"] = (ab["dep_delay_min"] <= 15).astype(int)
ab.to_csv("data_ab_pilot.csv", index=False)
print("rows:", len(ab), ab.groupby("group").size().to_dict())
