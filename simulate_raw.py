"""
simulate_raw.py - builds data_raw.csv: simulated FlyArystan aircraft-day log, 1 Jan 2025 - 30 Sep 2026.

One row = one aircraft on one day: is it flying, grounded waiting for an engine, in maintenance;
how many flight sectors it was planned to fly, flew, cancelled, and how many left on time.

Real anchors (links and access dates in real_anchors.csv and data_note.pdf):
  * FlyArystan fleet: 15 A320ceo + 13 A320neo (ch-aviation / TravelExtra, Aug 2026)
  * 2 A320ceo leased in, delivered Q1 2025 (Air Astana release on KASE, Mar 2024)
  * Q3 2025: 14 unplanned PW1100G (GTF) engine removals in the group; working engines moved to
    Air Astana A321neos; all 13 FlyArystan A320neos parked by 13 Nov 2025; leased-in A320ceos used
    instead (Aerospace Global News, Nov 2025)
  * off-wing time about 18 months; shop backlog to 2028 (CAPA, May 2026)
  * 2 unscheduled removals in Q1 2026 (CAPA); 11 more engines secured in H1 2026; groundings about
    60% lower year on year (TravelExtra, Aug 2026)
  * FlyArystan OTP: summer 73% (2025) -> 84% (2026); Jan-Aug 76% (2025) -> 81% (2026) (DKnews, Sep 2026)

Everything else is generated here with a fixed seed. The raw file is made dirty on purpose.
"""
import numpy as np
import pandas as pd

SEED = 2026
rng = np.random.default_rng(SEED)
DATES = pd.date_range("2025-01-01", "2026-09-30", freq="D")

# ---------------------------------------------------------------- fleet
NEO = [f"NEO{i:02d}" for i in range(1, 14)]                    # 13 A320neo, PW1100G (GTF) engines
CEO = [f"CEO{i:02d}" for i in range(1, 16)]                    # 15 A320ceo, CFM56 engines
CEO_START = {a: pd.Timestamp("2025-01-01") for a in CEO[:11]}
CEO_START.update({CEO[11]: pd.Timestamp("2025-02-15"), CEO[12]: pd.Timestamp("2025-03-20")})   # 2 leased in Q1 2025
CEO_START.update({CEO[13]: pd.Timestamp("2025-09-01"), CEO[14]: pd.Timestamp("2025-10-15")})   # second-hand ceos replace neos


def season(d):
    return "winter" if d.month in (12, 1, 2) else ("summer" if d.month in (6, 7, 8) else "shoulder")


# ---------------------------------------------------------------- engine supply (the process we study)
def removal_rate(d):
    """Daily chance that a flying A320neo loses an engine (unplanned removal or engine moved to Air Astana)."""
    if d < pd.Timestamp("2025-06-01"):
        return 0.0040
    if d < pd.Timestamp("2025-11-15"):
        return 0.0120          # Q3 2025: 14 group removals + engines moved to mainline A321neos
    if d < pd.Timestamp("2026-04-01"):
        return 0.0012          # Q1 2026: 2 group removals
    return 0.0070              # neos back in service fly hard; removals continue, but spares now exist


def engines_arriving(d):
    """Serviceable engines that reach FlyArystan's pool today (shop returns, leased or bought engines)."""
    if d < pd.Timestamp("2026-01-01"):
        lam = 0.010            # almost nothing comes back: ~18 months off-wing, shops full
    elif d < pd.Timestamp("2026-07-01"):
        lam = 0.075            # H1 2026: 11 group engines secured, inductions x3
    else:
        lam = 0.040
    return rng.poisson(lam)


SPARE_START = 1
spares = SPARE_START
state = {a: {"status": "in_service", "days_left": 0, "event": None} for a in NEO + CEO}
waiting = []                    # A320neos waiting for an engine, first in first out
events = {}                     # event_id -> info
ev_n = 0
for a in NEO[:2]:               # 1 Jan 2025: two neos already grounded by the powder-metal inspections
    ev_n += 1
    events[f"E{ev_n:03d}"] = {"spare_available_at_removal": False}
    state[a] = {"status": "aog_engine", "days_left": 0, "event": f"E{ev_n:03d}"}
    waiting.append(a)
rows = []

for d in DATES:
    s = season(d)
    # 1) engines arrive and go to the aircraft that has waited longest
    spares += engines_arriving(d)
    while spares > 0 and waiting:
        a = waiting.pop(0)
        spares -= 1
        state[a] = {"status": "engine_change", "days_left": int(rng.integers(3, 7)), "event": state[a]["event"]}
    # 2) new engine removals on flying A320neos
    for a in NEO:
        if state[a]["status"] == "in_service" and rng.random() < removal_rate(d):
            ev_n += 1
            eid = f"E{ev_n:03d}"
            spare_now = spares > 0
            events[eid] = {"spare_available_at_removal": spare_now}
            if spare_now:
                spares -= 1
                state[a] = {"status": "engine_change", "days_left": int(rng.integers(3, 7)), "event": eid}
            else:
                state[a] = {"status": "aog_engine", "days_left": 0, "event": eid}
                waiting.append(a)
    # 3) random technical faults and heavy checks (both fleets)
    fleet_today = [a for a in NEO + CEO if a in NEO or d >= CEO_START[a]]
    for a in fleet_today:
        st = state[a]
        if st["status"] == "in_service":
            if rng.random() < 0.0035:
                state[a] = {"status": "aog_other", "days_left": int(rng.integers(1, 4)), "event": None}
            elif rng.random() < 1 / 540:
                state[a] = {"status": "maintenance", "days_left": int(rng.integers(8, 15)), "event": None}

    # 4) schedule: lines planned weeks ahead from the fleet the planner expected
    target = {"winter": 20, "shoulder": 22, "summer": 25}[s]
    available = [a for a in fleet_today if state[a]["status"] == "in_service"]
    if d < pd.Timestamp("2025-09-01"):
        planned_lines = target                                   # plan made before the crisis
    else:
        planned_lines = min(target, len(fleet_today) - len(waiting) - 1)   # planner cuts lines to expected fleet
    sectors_per_line = {"winter": 4, "shoulder": 5, "summer": 6}[s]
    spare_aircraft = len(available) - planned_lines

    # 5) on-time chance for the day: tighter fleet -> no swaps for faults -> more delays
    base = {"winter": 0.79, "shoulder": 0.84, "summer": 0.86}[s]
    p_on = base - (0.05 if spare_aircraft <= 1 else 0) - (0.06 if spare_aircraft <= 0 else 0) + rng.normal(0, 0.025)
    p_on = float(np.clip(p_on, 0.35, 0.97))

    # 6) assign lines: available aircraft fly; missing lines are cancelled
    order = list(rng.permutation(fleet_today))
    flying = [a for a in order if a in available][:planned_lines]
    missing_lines = max(0, planned_lines - len(flying))
    grounded_assigned = [a for a in order if a not in available][:missing_lines]
    for a in fleet_today:
        st = state[a]
        planned = flown = cancelled = on_time = 0
        if a in flying:
            planned = flown = sectors_per_line
            on_time = rng.binomial(flown, p_on)
        elif a in grounded_assigned:
            planned = cancelled = sectors_per_line
        avg_delay = np.nan
        if flown:
            late = flown - on_time
            avg_delay = round(float(np.mean(np.r_[rng.uniform(-3, 12, on_time), 15 + rng.gamma(1.5, 25, late)])), 1)
        rows.append({
            "date": d.date(),
            "aircraft_id": a,
            "aircraft_type": "A320neo" if a in NEO else "A320ceo",
            "engine_type": "PW1100G" if a in NEO else "CFM56",
            "status": st["status"],
            "engine_event_id": st["event"] if st["status"] in ("aog_engine", "engine_change") else "",
            "sectors_planned": planned,
            "sectors_flown": flown,
            "sectors_cancelled": cancelled,
            "sectors_on_time": on_time,
            "avg_dep_delay_min": avg_delay,
            "spare_engines_in_pool": spares,
        })
    # 7) advance the clock for timed states
    for a in fleet_today:
        st = state[a]
        if st["status"] in ("engine_change", "aog_other", "maintenance"):
            st["days_left"] -= 1
            if st["days_left"] <= 0:
                state[a] = {"status": "in_service", "days_left": 0, "event": None}

df = pd.DataFrame(rows)
ev = pd.DataFrame([{"engine_event_id": k, **v} for k, v in events.items()])
df = df.merge(ev, on="engine_event_id", how="left")
df["spare_available_at_removal"] = df["spare_available_at_removal"].map({True: "yes", False: "no"}).fillna("")

# ---------------------------------------------------------------- make it dirty, like a real export
raw = df.copy()
n = len(raw)
raw["date"] = raw["date"].astype(str)
idx = rng.choice(n, int(n * 0.25), replace=False)
raw.loc[idx, "date"] = pd.to_datetime(raw.loc[idx, "date"]).dt.strftime("%d.%m.%Y")
ru = {"in_service": "в эксплуатации", "aog_engine": "AOG двигатель", "engine_change": "замена двигателя",
      "aog_other": "AOG техника", "maintenance": "ТО"}
idx = rng.choice(n, int(n * 0.30), replace=False)
raw.loc[idx, "status"] = raw.loc[idx, "status"].map(ru)
idx = rng.choice(n, int(n * 0.10), replace=False)
raw.loc[idx, "status"] = raw.loc[idx, "status"].str.upper().str.replace("_", " ")
idx = rng.choice(n, int(n * 0.10), replace=False)
raw.loc[idx, "aircraft_type"] = raw.loc[idx, "aircraft_type"].map({"A320neo": "A320-200N", "A320ceo": "A320-200"})
idx = rng.choice(n, int(n * 0.06), replace=False)
raw.loc[idx, "aircraft_id"] = " " + raw.loc[idx, "aircraft_id"].str.lower()
raw["avg_dep_delay_min"] = raw["avg_dep_delay_min"].astype(object)
fl = np.where(df["sectors_flown"] > 0)[0]
idx = rng.choice(fl, int(len(fl) * 0.02), replace=False)
raw.loc[idx, "avg_dep_delay_min"] = rng.choice(["", "н/д", "NA"], len(idx))
idx = rng.choice(fl, 150, replace=False)
raw.loc[idx, "avg_dep_delay_min"] = [f"{v} мин" for v in df.loc[idx, "avg_dep_delay_min"]]
idx = rng.choice(n, 20, replace=False)
raw.loc[idx, "sectors_planned"] = rng.choice([-1, 99], 20)
idx = rng.choice(n, 15, replace=False)
raw.loc[idx, "spare_engines_in_pool"] = -999
dups = raw.sample(n=int(n * 0.012), random_state=SEED)
raw = pd.concat([raw, dups]).sample(frac=1, random_state=SEED).reset_index(drop=True)
raw.to_csv("data_raw.csv", index=False)
print("rows:", len(raw), "cols:", raw.shape[1], "engine events:", len(ev))
