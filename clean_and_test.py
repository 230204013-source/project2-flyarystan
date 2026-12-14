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
log.append(f"1.11 dep_delay_min > 180 min: {long} rows ({long/len(df):.1%}) kept as real AOG events; tests repeated with Mann-Whitney (robust to outliers)")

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

clean_cols = ["flight_id", "flight_date", "sched_dep_local", "month", "season", "dep_hour", "time_of_day",
              "aircraft_id", "rotation_leg", "is_first_wave", "origin", "destination", "route",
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
print((mins / mins.sum()).sort_values(ascending=False).round(3))

# %% [markdown]
# ## 4. Hypothesis tests
# ### Pair 1 (is the bottleneck real?) - chi-square
# * **H1:** flights whose inbound aircraft arrived > 15 min late depart on time less often.
# * **H0:** the on-time share is the same for flights with a late and an on-time inbound aircraft.

# %%
alpha = 0.05
results = []
sub = clean[~clean["is_first_wave"]]
tab = pd.crosstab(sub["inbound_late_15"].map({0.0: "inbound on time", 1.0: "inbound late"}), sub["on_time_15"])
chi2, p1, dof, _ = stats.chi2_contingency(tab)
otp_late = sub.loc[sub.inbound_late_15 == 1, "on_time_15"].mean()
otp_ok = sub.loc[sub.inbound_late_15 == 0, "on_time_15"].mean()
print(tab)
print(f"OTP inbound late: {otp_late:.1%} | inbound on time: {otp_ok:.1%} | chi2={chi2:.1f}, dof={dof}, p={p1:.1e} (0 = below float precision, < 1e-300)")
results.append(("H0-1 on-time share same for late vs on-time inbound", "chi-square", f"{otp_late:.0%} vs {otp_ok:.0%}", p1))

# %% [markdown]
# ### Pair 2 (why is it stuck?) - Welch t-test
# * **H1:** flights with a tight scheduled turnaround (<= 35 min) have a longer average departure delay than flights with > 35 min.
# * **H0:** the average departure delay is the same for tight and standard turnarounds.

# %%
a = sub.loc[sub.turn_group == "tight_le35", "dep_delay_min"]
b = sub.loc[sub.turn_group == "standard_gt35", "dep_delay_min"]
t2, p2 = stats.ttest_ind(a, b, equal_var=False)
u2, p2_mw = stats.mannwhitneyu(a, b, alternative="two-sided")
print(f"tight n={len(a)} mean={a.mean():.1f} | standard n={len(b)} mean={b.mean():.1f} | diff={a.mean()-b.mean():+.1f} min")
print(f"Welch t={t2:.2f}, p={p2:.2e} | Mann-Whitney p={p2_mw:.2e}")
# same split only where the inbound was late: does the buffer absorb the delay?
al = sub.loc[(sub.turn_group == "tight_le35") & (sub.inbound_late_15 == 1), "on_time_15"].mean()
bl = sub.loc[(sub.turn_group == "standard_gt35") & (sub.inbound_late_15 == 1), "on_time_15"].mean()
print(f"OTP when inbound late: tight {al:.1%} vs standard {bl:.1%}")
results.append(("H0-2 mean delay same for tight (<=35) vs standard turn", "Welch t-test", f"{a.mean():.1f} vs {b.mean():.1f} min", p2))

# %% [markdown]
# ### Pair 3 (does it pile up during the day?) - Welch t-test
# * **H1:** the 4th-6th flights of an aircraft's day are delayed more on average than the 1st flight.
# * **H0:** the average departure delay is the same for the 1st flight and for flights 4-6.

# %%
a3 = clean.loc[clean.rotation_leg == 1, "dep_delay_min"]
b3 = clean.loc[clean.rotation_leg >= 4, "dep_delay_min"]
t3, p3 = stats.ttest_ind(b3, a3, equal_var=False)
_, p3_mw = stats.mannwhitneyu(b3, a3, alternative="two-sided")
print(f"leg 1 mean={a3.mean():.1f} (n={len(a3)}) | legs 4-6 mean={b3.mean():.1f} (n={len(b3)}) | Welch p={p3:.2e} | MW p={p3_mw:.2e}")
results.append(("H0-3 mean delay same for 1st flight vs flights 4-6", "Welch t-test", f"{a3.mean():.1f} vs {b3.mean():.1f} min", p3))

# %% [markdown]
# ### Pair 4 (competing reason: ground handling at full flights) - chi-square
# * **H1:** full flights (load >= 90%) get a ground-handling delay more often.
# * **H0:** the share of ground-handling delays is the same for full and less-full flights.

# %%
s4 = clean.dropna(subset=["load_factor"])
s4 = s4.assign(full=(s4["load_factor"] >= 0.90), gh=(s4["primary_cause"] == "ground_handling"))
tab4 = pd.crosstab(s4["full"], s4["gh"])
chi4, p4, _, _ = stats.chi2_contingency(tab4)
gh_full = s4.loc[s4.full, "gh"].mean(); gh_rest = s4.loc[~s4.full, "gh"].mean()
print(tab4)
print(f"ground-handling delay share: full {gh_full:.1%} vs other {gh_rest:.1%} | chi2={chi4:.2f}, p={p4:.3f}")
results.append(("H0-4 ground-handling share same for full vs other flights", "chi-square", f"{gh_full:.1%} vs {gh_rest:.1%}", p4))

# %%
res = pd.DataFrame(results, columns=["hypothesis", "test", "groups", "p_value"])
res["decision"] = np.where(res["p_value"] < alpha, "H0 rejected", "H0 not rejected")
res["p_value"] = res["p_value"].map(lambda v: "< 1e-300" if v == 0 else (f"{v:.1e}" if v < 0.001 else f"{v:.3f}"))
res.to_csv("results_summary.csv", index=False)
print(res.to_string(index=False))

# %% [markdown]
# ## 5. What-if for the advice (Goldratt step 2: exploit, no new money)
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
# ## 5b. How to prove the fix works: A/B pilot (H0 used the second time)
# Design: Sep-Nov 2026, each aircraft-day randomly in A (schedule as today) or B (+10 min on tight turns from the 3rd flight on).
# Data: `data_ab_pilot.csv` from `simulate_ab.py` (same model, new seed). It shows the test and checks that 3 months on 8 aircraft are enough.
# It is a planned pilot, **not** proof that the fix works in reality.
# * **H1:** flights from the 3rd rotation on leave on time more often in group B.
# * **H0:** the on-time share of flights 3-6 is the same in A and B.

# %%
ab = pd.read_csv("data_ab_pilot.csv")
s5 = ab[ab["rotation_leg"] >= 3]
tab5 = pd.crosstab(s5["group"], s5["on_time_15"])
chi5, p5, _, _ = stats.chi2_contingency(tab5)
otp_a = s5.loc[s5.group == "A_control", "on_time_15"].mean(); otp_b = s5.loc[s5.group == "B_fix", "on_time_15"].mean()
t5, p5_t = stats.ttest_ind(s5.loc[s5.group == "B_fix", "dep_delay_min"], s5.loc[s5.group == "A_control", "dep_delay_min"], equal_var=False)
print(tab5)
print(f"OTP flights 3-6: A {otp_a:.1%} vs B {otp_b:.1%} | chi2={chi5:.1f}, p={p5:.4f}")
print(f"mean delay flights 3-6: A {s5.loc[s5.group=='A_control','dep_delay_min'].mean():.1f} vs B {s5.loc[s5.group=='B_fix','dep_delay_min'].mean():.1f} min | Welch p={p5_t:.4f}")
print(f"OTP all flights: A {ab.loc[ab.group=='A_control','on_time_15'].mean():.1%} vs B {ab.loc[ab.group=='B_fix','on_time_15'].mean():.1%}")
pd.DataFrame([("H0-5 (pilot, simulated) OTP of flights 3-6 same in A and B", "chi-square", f"{otp_a:.0%} vs {otp_b:.0%}",
               "< 0.001" if p5 < 0.001 else f"{p5:.3f}", "H0 rejected" if p5 < alpha else "H0 not rejected")],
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
ax.text(4.05, 0.12, "BOTTLENECK: turnaround, scheduled 30-35 min in 49% of turns; a late inbound has no buffer to absorb the delay",
        ha="center", fontsize=8.5, color="#d1495b")
ax.text(8.9, 1.12, "late inbound -> late next flight (knock-on = 52% of delay minutes)", ha="right", fontsize=8.5)
ax.set_xlim(-0.1, 9.9); ax.set_ylim(0, 1.25)
plt.tight_layout(); plt.savefig("process_map.png", dpi=200)
print("saved process_map.png")
