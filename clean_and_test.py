# %% [markdown]
# # FlyArystan: where do delays get stuck? Cleaning + hypothesis tests
# Problem -> bottleneck -> H1 -> H0 -> data -> test -> outcome.
#
# **Problem:** flight delays at FlyArystan (OTP 73% in summer 2025, 81% Jan-Aug 2026; regulator fines of 1,000 MRP for poor care during delays).
# **Bottleneck under test:** the aircraft turnaround between rotations. A late inbound plane cannot be turned in a tight scheduled buffer, so the delay is passed to the next flight (knock-on / reactionary delay).
#
# Hypotheses were written **before** looking at the results (see README). Significance level alpha = 0.05.

# %%
import re
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SEATS = 188
raw = pd.read_csv("data_raw.csv", dtype=str, keep_default_na=False)
print("raw shape:", raw.shape)

# %% [markdown]
# ## 1. Cleaning (every step prints what it changed)

# %%
df = raw.copy()
log = []

# 1.1 exact duplicate rows (double export)
before = len(df)
df = df.drop_duplicates()
log.append(f"1.1 exact duplicates removed: {before - len(df)}")
assert df["flight_id"].is_unique, "flight_id must be unique after de-duplication"

# 1.2 dates: ISO (yyyy-mm-dd) and Russian (dd.mm.yyyy) mixed
def parse_dt(s):
    s = s.strip()
    if re.match(r"^\d{2}\.\d{2}\.\d{4}", s):
        return pd.to_datetime(s, format="%d.%m.%Y %H:%M" if " " in s else "%d.%m.%Y")
    return pd.to_datetime(s, format="%Y-%m-%d %H:%M" if " " in s else "%Y-%m-%d")

n_ru = df["flight_date"].str.contains(r"\.", regex=True).sum()
df["flight_date"] = df["flight_date"].map(parse_dt)
df["sched_dep_local"] = df["sched_dep_local"].map(parse_dt)
log.append(f"1.2 dates converted from dd.mm.yyyy: {n_ru} (flight_date); all parsed to datetime")
bad = (df["sched_dep_local"].dt.normalize() != df["flight_date"]).sum()
late_night = ((df["sched_dep_local"].dt.normalize() != df["flight_date"]) & (df["sched_dep_local"].dt.hour < 3)).sum()
log.append(f"    flight_date != date of sched_dep_local: {bad} rows, of them {late_night} are last flights after midnight "
           "(flight_date = aircraft's operating day) -> correct, kept")

# 1.3 airport codes: strip spaces, upper case
for c in ["origin", "destination"]:
    changed = (df[c] != df[c].str.strip().str.upper()).sum()
    df[c] = df[c].str.strip().str.upper()
    log.append(f"1.3 {c}: {changed} codes trimmed/upper-cased")

# 1.4 cause labels: Russian / English / upper case -> one English set
cause_map = {
    "none": "none", "нет": "none", "": "none",
    "technical": "technical", "техника": "technical",
    "ground handling": "ground_handling", "ground_handling": "ground_handling", "наземное обслуживание": "ground_handling",
    "weather": "weather", "погода": "weather",
    "crew": "crew", "экипаж": "crew",
    "atc airport": "atc_airport", "atc_airport": "atc_airport", "аэропорт/увд": "atc_airport",
}
c = df["primary_cause"].str.strip().str.lower()
unknown = set(c) - set(cause_map)
assert not unknown, unknown
df["primary_cause"] = c.map(cause_map)
log.append(f"1.4 primary_cause unified to {sorted(df['primary_cause'].unique())}")

# 1.5 departure delay written as '1:05' or '23 мин' -> minutes (int)
def to_minutes(v):
    v = str(v).strip()
    if ":" in v:
        h, m = v.split(":")
        return int(h) * 60 + int(m)
    v = v.replace("мин", "").strip()
    return int(float(v))

n_text = (~df["dep_delay_min"].str.fullmatch(r"-?\d+")).sum()
df["dep_delay_min"] = df["dep_delay_min"].map(to_minutes)
log.append(f"1.5 dep_delay_min converted from text (h:mm / 'мин'): {n_text}")

# 1.6 numeric columns
num_cols = ["rotation_leg", "sched_turn_min", "inbound_arr_delay_min", "block_time_sched_min",
            "primary_delay_min", "reactionary_delay_min", "arr_delay_min"]
for col in num_cols:
    df[col] = pd.to_numeric(df[col].replace("", np.nan))

# 1.7 pax_booked: missing codes and impossible values -> NaN (row is kept)
p = df["pax_booked"].str.strip()
miss_codes = p.isin(["", "н/д", "NA"]).sum()
p = pd.to_numeric(p.replace({"": np.nan, "н/д": np.nan, "NA": np.nan}))
impossible = ((p <= 0) | (p > SEATS)).sum()
p[(p <= 0) | (p > SEATS)] = np.nan
df["pax_booked"] = p
log.append(f"1.7 pax_booked: {miss_codes} missing codes + {impossible} impossible values (<=0 or >{SEATS} seats) set to NaN; rows kept")

# 1.8 arr_delay_min: -999 is a system sentinel, not a real value
sent = (df["arr_delay_min"] == -999).sum()
df.loc[df["arr_delay_min"] == -999, "arr_delay_min"] = np.nan
log.append(f"1.8 arr_delay_min: {sent} sentinel -999 -> NaN; total missing now {df['arr_delay_min'].isna().sum()} (not used in tests)")

# 1.9 block_time_sched_min = 0 is impossible -> restore from the same route (schedule is fixed per route)
route_block = (df[df["block_time_sched_min"] > 0]
               .groupby(["origin", "destination"])["block_time_sched_min"].agg(lambda s: s.mode()[0]))
zero = df["block_time_sched_min"] == 0
df.loc[zero, "block_time_sched_min"] = [route_block[(o, d)] for o, d in df.loc[zero, ["origin", "destination"]].values]
log.append(f"1.9 block_time_sched_min: {zero.sum()} zeros restored from route schedule")

# 1.10 structural blanks: first flight of the day has no inbound aircraft -> keep NaN, add flag
df["is_first_wave"] = df["rotation_leg"] == 1
struct = df.loc[df["is_first_wave"], ["sched_turn_min", "inbound_arr_delay_min"]].isna().all(axis=1).sum()
log.append(f"1.10 first-wave flights with structural NaN in turn/inbound columns: {struct} (kept, not 'missing')")
assert df.loc[~df["is_first_wave"], ["sched_turn_min", "inbound_arr_delay_min"]].notna().all().all()

# 1.11 outliers: very long delays (> 180 min) are real events (aircraft on ground), kept
long = (df["dep_delay_min"] > 180).sum()
log.append(f"1.11 dep_delay_min > 180 min: {long} rows ({long/len(df):.1%}) kept as real AOG events; cluster bootstrap and Wilcoxon checks are robust to them")

# 1.12 consistency: positive departure delay = primary + reactionary
pos = df["dep_delay_min"] > 0
gap = (df.loc[pos, "dep_delay_min"] - df.loc[pos, "primary_delay_min"] - df.loc[pos, "reactionary_delay_min"]).abs()
log.append(f"1.12 delay-code consistency: max |dep - (primary+reactionary)| = {gap.max():.0f} min (rounding)")

print("\n".join(log))

# %% [markdown]
# ## 2. Derived columns (target and group splits)

# %%
df["month"] = df["flight_date"].dt.month
df["season"] = df["month"].map(lambda m: "winter" if m in (12, 1, 2) else ("summer" if m in (6, 7, 8) else "spring"))
df["dep_hour"] = df["sched_dep_local"].dt.hour
df["time_of_day"] = pd.cut(df["dep_hour"], [-1, 11, 16, 23], labels=["morning", "afternoon", "evening"]).astype(str)
df["route"] = df["origin"] + "-" + df["destination"]
df["on_time_15"] = (df["dep_delay_min"] <= 15).astype(int)          # TARGET (industry OTP definition)
df["inbound_late_15"] = np.where(df["is_first_wave"], np.nan, (df["inbound_arr_delay_min"] > 15).astype(float))
df["turn_group"] = np.select([df["is_first_wave"], df["sched_turn_min"] <= 35],
                             ["first_wave", "tight_le35"], "standard_gt35")
df["load_factor"] = (df["pax_booked"] / SEATS).round(3)
# one aircraft flying one operating day = one cluster: its flights are linked (a late flight makes the next one late)
df["aircraft_day"] = df["flight_date"].dt.strftime("%Y-%m-%d") + "_" + df["aircraft_id"]

clean_cols = ["flight_id", "flight_date", "sched_dep_local", "month", "season", "dep_hour", "time_of_day",
              "aircraft_id", "aircraft_day", "rotation_leg", "is_first_wave", "origin", "destination", "route",
              "block_time_sched_min", "sched_turn_min", "turn_group", "inbound_arr_delay_min", "inbound_late_15",
              "pax_booked", "load_factor", "primary_cause", "primary_delay_min", "reactionary_delay_min",
              "dep_delay_min", "arr_delay_min", "on_time_15"]
clean = df[clean_cols].sort_values(["flight_date", "aircraft_id", "rotation_leg"]).reset_index(drop=True)
clean.to_csv("data_clean.csv", index=False)
print("clean shape:", clean.shape)
print(clean.dtypes.value_counts())
print(f"OTP (dep <= 15 min), Jan-Aug 2026: {clean['on_time_15'].mean():.1%}")
print(f"OTP summer (Jun-Aug): {clean.loc[clean.season=='summer','on_time_15'].mean():.1%}")
share = clean["reactionary_delay_min"].sum() / clean["dep_delay_min"].clip(lower=0).sum()
print(f"Reactionary share of delay minutes: {share:.1%}")

# %% [markdown]
# ## 2b. Real base check: simulated numbers vs real public numbers (real_anchors.csv)
# Every real number used to calibrate the simulation, with source URL and access date.

# %%
real = pd.read_csv("real_anchors.csv")
print(real[["metric", "period", "value", "unit", "entity", "source"]].to_string(index=False))
sim_vs_real = pd.DataFrame([
    ("OTP Jan-Aug 2026, %", 81, round(clean["on_time_15"].mean() * 100, 1)),
    ("OTP Jun-Aug 2026, %", 84, round(clean.loc[clean.season == "summer", "on_time_15"].mean() * 100, 1)),
    ("OTP Jun-Jul 2026, %", 83, round(clean.loc[clean.month.isin([6, 7]), "on_time_15"].mean() * 100, 1)),
    ("Reactionary share of delay min, % (EU analog)", 46, round(share * 100, 1)),
], columns=["check", "real", "simulated"])
sim_vs_real["gap_pp"] = (sim_vs_real["simulated"] - sim_vs_real["real"]).round(1)
print()
print(sim_vs_real.to_string(index=False))
assert (sim_vs_real["gap_pp"].abs() <= 4).all(), "simulation drifted away from the real base"

# %% [markdown]
# ## 3. Process map: where do minutes pile up?
# Inbound arrival -> deplane -> clean/fuel -> board -> pushback. The only step that links one flight to the next is the turnaround buffer.

# %%
by_leg = clean.groupby("rotation_leg").agg(flights=("flight_id", "size"),
                                           mean_dep_delay=("dep_delay_min", "mean"),
                                           otp=("on_time_15", "mean"),
                                           reactionary_min=("reactionary_delay_min", "mean"),
                                           primary_min=("primary_delay_min", "mean")).round(2)
print(by_leg)
cause_min = clean.groupby("primary_cause")["primary_delay_min"].sum()
mins = pd.concat([cause_min.drop("none"), pd.Series({"reactionary (knock-on)": clean["reactionary_delay_min"].sum()})])
print("share of cause-coded delay minutes (this table only; the headline figure uses all positive delay minutes):")
print((mins / mins.sum()).sort_values(ascending=False).round(3))
print(f"HEADLINE knock-on share = reactionary minutes / all positive departure-delay minutes = {share:.1%}")
tight_share = (clean["sched_turn_min"] <= 35).sum() / clean["sched_turn_min"].notna().sum()
print(f"scheduled turns of 30-35 min: {tight_share:.1%} of all turnarounds")

# %% [markdown]
# ## 4. Hypothesis tests
# **Important: flights are not independent.** The flights of one aircraft on one day are linked: a late 1st flight makes the 2nd late, and so on.
# Treating 10,626 flights as independent observations would make p-values too small. So every test below uses the
# **aircraft-day** (one aircraft, one operating day; 1,944 clusters) as the unit:
# * when the compared groups mix inside one aircraft-day (H0-1, H0-2, H0-4): difference in means/shares from a regression with
#   **cluster-robust standard errors** (CR1, clustered by aircraft_day), checked with a **cluster bootstrap** (resampling whole aircraft-days);
# * when every aircraft-day has both groups (H0-3): a **paired test** inside each aircraft-day;
# * in the A/B pilot (H0-5): the aircraft-day is the unit that was randomized, so OTP is averaged per aircraft-day and compared with a **permutation test**.
#
# The naive flight-level p-value is printed next to each result only to show how much the dependence matters.

# %%
alpha = 0.05
results = []
rng_test = np.random.default_rng(7)


def cluster_diff(y, x, g, n_boot=2000):
    """Difference in mean of y between x=1 and x=0, with CR1 cluster-robust SE (clusters g) and a cluster-bootstrap 95% CI."""
    y = np.asarray(y, float); x = np.asarray(x, float); g = pd.factorize(np.asarray(g))[0]
    X = np.column_stack([np.ones_like(x), x])
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    u = y - X @ beta
    G = g.max() + 1
    S = np.zeros((G, 2))
    np.add.at(S, g, X * u[:, None])
    n, k = X.shape
    V = (G / (G - 1)) * ((n - 1) / (n - k)) * XtX_inv @ (S.T @ S) @ XtX_inv
    se = np.sqrt(V[1, 1]); z = beta[1] / se
    p = 2 * stats.t.sf(abs(z), df=G - 1)
    # cluster bootstrap: per-cluster sums, resampled with multinomial weights
    n1 = np.bincount(g, weights=x, minlength=G); s1 = np.bincount(g, weights=x * y, minlength=G)
    n0 = np.bincount(g, weights=1 - x, minlength=G); s0 = np.bincount(g, weights=(1 - x) * y, minlength=G)
    W = rng_test.multinomial(G, np.full(G, 1 / G), size=n_boot)
    boot = (W @ s1) / (W @ n1) - (W @ s0) / (W @ n0)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return beta[1], se, p, lo, hi, G


def fmt_p(v):
    return "< 0.001" if v < 0.001 else f"{v:.3f}"

# %% [markdown]
# ### Pair 1 (is the bottleneck real?)
# * **H1:** flights whose inbound aircraft arrived > 15 min late depart on time less often.
# * **H0:** the on-time share is the same for flights with a late and an on-time inbound aircraft.
# * **Test:** difference in on-time share, cluster-robust SE by aircraft_day (+ cluster bootstrap CI). Naive chi-square shown for comparison.

# %%
sub = clean[~clean["is_first_wave"]]
otp_late = sub.loc[sub.inbound_late_15 == 1, "on_time_15"].mean()
otp_ok = sub.loc[sub.inbound_late_15 == 0, "on_time_15"].mean()
d1, se1, p1, lo1, hi1, G1 = cluster_diff(sub["on_time_15"], sub["inbound_late_15"], sub["aircraft_day"])
_, p1_naive, _, _ = stats.chi2_contingency(pd.crosstab(sub["inbound_late_15"], sub["on_time_15"]))
print(f"OTP inbound late: {otp_late:.1%} | inbound on time: {otp_ok:.1%}")
print(f"difference {d1*100:+.1f} pp, cluster SE {se1*100:.1f} pp, 95% bootstrap CI [{lo1*100:.1f}, {hi1*100:.1f}] pp, "
      f"p = {fmt_p(p1)} ({G1} aircraft-days) | naive chi-square p = {fmt_p(p1_naive)}")
results.append(("H0-1 on-time share same for late vs on-time inbound", "cluster-robust diff (aircraft-day)",
                f"{otp_late:.0%} vs {otp_ok:.0%} ({d1*100:+.0f} pp, CI {lo1*100:.0f} to {hi1*100:.0f})", p1))

# %% [markdown]
# ### Pair 2 (why is it stuck?)
# * **H1:** flights with a tight scheduled turnaround (<= 35 min) have a longer average departure delay than flights with > 35 min.
# * **H0:** the average departure delay is the same for tight and standard turnarounds.
# * **Test:** difference in mean delay, cluster-robust SE by aircraft_day (+ cluster bootstrap CI). Naive Welch t-test shown for comparison.

# %%
s2 = sub[sub.turn_group.isin(["tight_le35", "standard_gt35"])]
x2 = (s2["turn_group"] == "tight_le35").astype(int)
a = s2.loc[x2 == 1, "dep_delay_min"]; b = s2.loc[x2 == 0, "dep_delay_min"]
d2, se2, p2, lo2, hi2, G2 = cluster_diff(s2["dep_delay_min"], x2, s2["aircraft_day"])
_, p2_naive = stats.ttest_ind(a, b, equal_var=False)
print(f"tight n={len(a)} mean={a.mean():.1f} | standard n={len(b)} mean={b.mean():.1f}")
print(f"difference {d2:+.1f} min, cluster SE {se2:.2f}, 95% bootstrap CI [{lo2:.1f}, {hi2:.1f}] min, p = {fmt_p(p2)} | naive Welch p = {fmt_p(p2_naive)}")
# same split only where the inbound was late: does the buffer absorb the delay?
s2l = s2[s2.inbound_late_15 == 1]
x2l = (s2l["turn_group"] == "tight_le35").astype(int)
al = s2l.loc[x2l == 1, "on_time_15"].mean(); bl = s2l.loc[x2l == 0, "on_time_15"].mean()
d2l, _, p2l, lo2l, hi2l, _ = cluster_diff(s2l["on_time_15"], x2l, s2l["aircraft_day"])
print(f"extra check, only flights after a late inbound: OTP tight {al:.1%} vs standard {bl:.1%} "
      f"({d2l*100:+.1f} pp, CI [{lo2l*100:.1f}, {hi2l*100:.1f}], cluster p = {fmt_p(p2l)})")
results.append(("H0-2 mean delay same for tight (<=35) vs standard turn", "cluster-robust diff (aircraft-day)",
                f"{a.mean():.1f} vs {b.mean():.1f} min ({d2:+.1f}, CI {lo2:.1f} to {hi2:.1f})", p2))

# %% [markdown]
# ### Pair 3 (does it pile up during the day?)
# * **H1:** the 4th-6th flights of an aircraft's day are delayed more on average than the 1st flight of the same aircraft-day.
# * **H0:** the average departure delay is the same for the 1st flight and for flights 4-6 of the same (complete, 6-flight) aircraft-day.
# * **Test:** paired test inside each aircraft-day, only aircraft-days with all 6 flights (so every pair compares the same flights): difference = mean delay of flights 4-6 minus delay of flight 1;
#   paired t-test + Wilcoxon signed-rank (robust to the long right tail).

# %%
# only complete 6-flight days, so "flights 4-6" means the same 3 flights for every aircraft-day
full_days = clean.groupby("aircraft_day")["rotation_leg"].max().loc[lambda m: m == 6].index
print(f"aircraft-days: {clean.aircraft_day.nunique()} in total, {len(full_days)} with all 6 flights (used here)")
c3 = clean[clean.aircraft_day.isin(full_days)]
leg1 = c3[c3.rotation_leg == 1].set_index("aircraft_day")["dep_delay_min"]
late = c3[c3.rotation_leg >= 4].groupby("aircraft_day")["dep_delay_min"].mean()
paired = pd.concat([leg1.rename("leg1"), late.rename("legs4_6")], axis=1, join="inner")
diff3 = paired["legs4_6"] - paired["leg1"]
t3, p3 = stats.ttest_1samp(diff3, 0)
_, p3_w = stats.wilcoxon(diff3)
_, p3_naive = stats.ttest_ind(c3.loc[c3.rotation_leg >= 4, "dep_delay_min"], c3.loc[c3.rotation_leg == 1, "dep_delay_min"], equal_var=False)
ci3 = stats.t.interval(0.95, len(diff3) - 1, loc=diff3.mean(), scale=stats.sem(diff3))
assert len(paired) == len(full_days)
print(f"{len(paired)} complete aircraft-days | flight 1 mean {paired.leg1.mean():.1f} | flights 4-6 mean {paired.legs4_6.mean():.1f}")
print(f"paired difference {diff3.mean():+.1f} min, 95% CI [{ci3[0]:.1f}, {ci3[1]:.1f}], paired t p = {fmt_p(p3)}, Wilcoxon p = {fmt_p(p3_w)} | naive Welch p = {fmt_p(p3_naive)}")
results.append(("H0-3 mean delay same for 1st flight vs flights 4-6 (6-flight days)", "paired t-test within aircraft-day",
                f"{paired.leg1.mean():.1f} vs {paired.legs4_6.mean():.1f} min ({diff3.mean():+.1f}, CI {ci3[0]:.1f} to {ci3[1]:.1f})", p3))

# %% [markdown]
# ### Pair 4 (competing reason: ground handling at full flights)
# * **H1:** full flights (load >= 90%) get a ground-handling delay more often.
# * **H0:** the share of ground-handling delays is the same for full and less-full flights.
# * **Test:** difference in share, cluster-robust SE by aircraft_day (+ cluster bootstrap CI). Naive chi-square shown for comparison.

# %%
s4 = clean.dropna(subset=["load_factor"])
s4 = s4.assign(full=(s4["load_factor"] >= 0.90).astype(int), gh=(s4["primary_cause"] == "ground_handling").astype(int))
gh_full = s4.loc[s4.full == 1, "gh"].mean(); gh_rest = s4.loc[s4.full == 0, "gh"].mean()
d4, se4, p4, lo4, hi4, G4 = cluster_diff(s4["gh"], s4["full"], s4["aircraft_day"])
_, p4_naive, _, _ = stats.chi2_contingency(pd.crosstab(s4["full"], s4["gh"]))
print(f"ground-handling delay share: full {gh_full:.1%} vs other {gh_rest:.1%}")
print(f"difference {d4*100:+.2f} pp, 95% bootstrap CI [{lo4*100:.2f}, {hi4*100:.2f}] pp, p = {fmt_p(p4)} | naive chi-square p = {fmt_p(p4_naive)}")
results.append(("H0-4 ground-handling share same for full vs other flights", "cluster-robust diff (aircraft-day)",
                f"{gh_full:.1%} vs {gh_rest:.1%} ({d4*100:+.1f} pp, CI {lo4*100:.1f} to {hi4*100:.1f})", p4))

# %%
res = pd.DataFrame(results, columns=["hypothesis", "test", "groups", "p_value"])
res["decision"] = np.where(res["p_value"] < alpha, "H0 rejected", "H0 not rejected")
res["p_value"] = res["p_value"].map(fmt_p)
res.to_csv("results_summary.csv", index=False)
print(res.to_string(index=False))

# %% [markdown]
# ## 5. What-if simulation for the advice (Goldratt step 2: exploit, no new money)
# **What-if on simulated data, not an achieved result.**
# If tight turnarounds (<= 35 min) from the 3rd flight of the day on got +10 minutes of buffer, how many knock-on minutes would be absorbed directly?
# This is a **lower bound**: it ignores the further delays these minutes would cause on later flights.

# %%
tight = (clean["turn_group"] == "tight_le35") & (clean["rotation_leg"] >= 3)
absorbed = np.minimum(clean.loc[tight, "reactionary_delay_min"], 10).sum()
total_react = clean["reactionary_delay_min"].sum()
newly_on_time = ((clean["dep_delay_min"] > 15) & (clean["dep_delay_min"] - np.minimum(clean["reactionary_delay_min"], 10) <= 15) & tight).sum()
otp_new = (clean["on_time_15"].sum() + newly_on_time) / len(clean)
print(f"knock-on minutes absorbed directly: {absorbed:,.0f} of {total_react:,.0f} ({absorbed/total_react:.0%})")
print(f"flights that become on time (direct effect only): {newly_on_time} -> OTP {clean['on_time_15'].mean():.1%} -> {otp_new:.1%}")
print(f"cost: {tight.sum()} tight turns x 10 min = {tight.sum()*10/60:,.0f} extra aircraft-hours on the ground over 8 months (8-aircraft sample)")

# %% [markdown]
# ## 5b. How the fix should be tested: A/B pilot (H0 used the second time)
# **This is a simulated experiment.** It shows how the proposed fix could be tested; its results are **not** evidence of a real
# operational improvement at FlyArystan. A real pilot should randomly assign aircraft-days to control and treatment and compare
# on-time performance at the aircraft-day level, to account for dependence between flights.
#
# Design: Sep-Nov 2026, each aircraft-day randomly in A (schedule as today) or B (+10 min on tight turns from the 3rd flight on).
# Data: `data_ab_pilot.csv` from `simulate_ab.py` (same model, new seed).
# * **H1:** in group B, flights 3-6 leave on time more often.
# * **H0:** the on-time share of flights 3-6 is the same in A and B.
# * **Unit of analysis = unit of randomization = aircraft-day.** For each aircraft-day: share of its flights 3-6 that left on time.
#   Test: permutation test (10,000 random re-labellings of aircraft-days), Welch t-test on aircraft-day means as a check.

# %%
ab = pd.read_csv("data_ab_pilot.csv")
ab["aircraft_day"] = ab["flight_date"].astype(str) + "_" + ab["aircraft_id"]
day = (ab[ab["rotation_leg"] >= 3].groupby(["aircraft_day", "group"])["on_time_15"].mean().reset_index())
ya = day.loc[day.group == "A_control", "on_time_15"].to_numpy(); yb = day.loc[day.group == "B_fix", "on_time_15"].to_numpy()
obs = yb.mean() - ya.mean()
pool = np.concatenate([ya, yb]); nb = len(yb)
perm = np.empty(10_000)
for i in range(10_000):
    idx = rng_test.permutation(len(pool))
    perm[i] = pool[idx[:nb]].mean() - pool[idx[nb:]].mean()
p5 = (np.sum(np.abs(perm) >= abs(obs)) + 1) / (len(perm) + 1)
_, p5_w = stats.ttest_ind(yb, ya, equal_var=False)
_, p5_naive, _, _ = stats.chi2_contingency(pd.crosstab(ab.loc[ab.rotation_leg >= 3, "group"], ab.loc[ab.rotation_leg >= 3, "on_time_15"]))
boot5 = [rng_test.choice(yb, nb).mean() - rng_test.choice(ya, len(ya)).mean() for _ in range(2000)]
lo5, hi5 = np.percentile(boot5, [2.5, 97.5])
print(f"aircraft-days: A {len(ya)}, B {len(yb)}")
print(f"mean OTP of flights 3-6 per aircraft-day: A {ya.mean():.1%} vs B {yb.mean():.1%} | difference {obs*100:+.1f} pp, 95% CI [{lo5*100:.1f}, {hi5*100:.1f}]")
print(f"permutation p = {fmt_p(p5)} | Welch on aircraft-day means p = {fmt_p(p5_w)} | naive flight-level chi-square p = {fmt_p(p5_naive)}")
# power: how many aircraft-days per group are needed to detect a difference of this size (alpha 0.05, power 80%)?
sd5 = np.sqrt((ya.var(ddof=1) + yb.var(ddof=1)) / 2)
n_needed = int(np.ceil(2 * (stats.norm.ppf(0.975) + stats.norm.ppf(0.80)) ** 2 * sd5 ** 2 / obs ** 2))
print("Rough estimate only: it uses the variance and effect size of the SIMULATION; a real pilot's variance and effect may differ.")
print(f"aircraft-day SD {sd5:.3f} -> needed per group for 80% power at {obs*100:.1f} pp: {n_needed} aircraft-days "
      f"(this pilot had ~{min(len(ya), len(yb))}); with 8 aircraft that is about {2*n_needed/8/30:.0f} months")
pd.DataFrame([("H0-5 (SIMULATED pilot) OTP of flights 3-6 same in A and B", "permutation test (aircraft-day)",
               f"{ya.mean():.0%} vs {yb.mean():.0%} ({obs*100:+.1f} pp, CI {lo5*100:.1f} to {hi5*100:.1f})",
               fmt_p(p5), "H0 rejected" if p5 < alpha else "H0 not rejected")],
             columns=res.columns).to_csv("results_summary.csv", mode="a", header=False, index=False)

# %% [markdown]
# ## 6. Charts used in the memo

# %%
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
ax = axes[0]
ax.bar(by_leg.index, by_leg["primary_min"], color="#9aa5b1", label="started at this flight")
ax.bar(by_leg.index, by_leg["reactionary_min"], bottom=by_leg["primary_min"], color="#d1495b", label="inherited from previous flight")
ax.set_xlabel("flight number in the aircraft's day"); ax.set_ylabel("avg departure delay, min")
ax.set_title("Delay piles up through the day"); ax.legend(frameon=False, fontsize=8)
ax = axes[1]
grp = sub.groupby(["turn_group", "inbound_late_15"])["on_time_15"].mean().unstack()
x = np.arange(2)
ax.bar(x - 0.2, grp.loc["tight_le35"] * 100, 0.4, color="#d1495b", label="tight turn (<=35 min)")
ax.bar(x + 0.2, grp.loc["standard_gt35"] * 100, 0.4, color="#2e86ab", label="standard turn (>35 min)")
ax.set_xticks(x, ["inbound on time", "inbound late >15 min"]); ax.set_ylabel("on-time departures, %")
ax.set_ylim(0, 100); ax.set_title("A tight turn cannot absorb a late inbound"); ax.legend(frameon=False, fontsize=8)
for i, col in enumerate(grp.columns):
    ax.text(i - 0.2, grp.loc["tight_le35", col] * 100 + 2, f"{grp.loc['tight_le35', col]:.0%}", ha="center", fontsize=8)
    ax.text(i + 0.2, grp.loc["standard_gt35", col] * 100 + 2, f"{grp.loc['standard_gt35', col]:.0%}", ha="center", fontsize=8)
plt.tight_layout()
plt.savefig("fig_memo.png", dpi=200)
print("saved fig_memo.png")

# %%
# Process map (step 3 of the method): where the aircraft waits
fig, ax = plt.subplots(figsize=(10, 2.6)); ax.axis("off")
steps = [("Inbound\narrives", "#9aa5b1"), ("Deplane", "#9aa5b1"), ("Clean, fuel,\ncatering", "#9aa5b1"),
         ("Board", "#9aa5b1"), ("Doors closed,\npushback", "#9aa5b1"), ("Next flight\ndeparts", "#9aa5b1")]
for i, (txt, col) in enumerate(steps):
    ax.add_patch(plt.Rectangle((i * 1.65, 0.35), 1.35, 0.6, color=col, alpha=0.35, lw=0))
    ax.text(i * 1.65 + 0.675, 0.65, txt, ha="center", va="center", fontsize=9)
    if i < len(steps) - 1:
        ax.annotate("", xy=((i + 1) * 1.65, 0.65), xytext=(i * 1.65 + 1.35, 0.65), arrowprops=dict(arrowstyle="->"))
ax.add_patch(plt.Rectangle((1.55, 0.25), 5.0, 0.8, fill=False, ec="#d1495b", lw=2, ls="--"))
ax.text(4.05, 0.12, f"POTENTIAL BOTTLENECK: turnaround, scheduled 30-35 min in {tight_share:.1%} of turns; a late inbound has no buffer to absorb the delay",
        ha="center", fontsize=8.5, color="#d1495b")
ax.text(8.9, 1.12, f"late inbound -> late next flight (knock-on = {share:.1%} of delay minutes in the simulated data)", ha="right", fontsize=8.5)
ax.set_xlim(-0.1, 9.9); ax.set_ylim(0, 1.25)
plt.tight_layout(); plt.savefig("process_map.png", dpi=200)
print("saved process_map.png")
