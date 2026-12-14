# %% [markdown]
# # FlyArystan: grounded A320neos waiting for engines. Cleaning + hypothesis tests
# Problem -> bottleneck -> H1 -> H0 -> data -> test -> outcome.
#
# **Problem:** FlyArystan's on-time performance was 73% in summer 2025 (84% in summer 2026). In 2025 Air Astana Group lost
# Pratt & Whitney GTF engines to unplanned removals; working engines went to Air Astana's A321neos and **all 13 FlyArystan
# A320neos were parked by November 2025**, so the airline flew fewer aircraft and leased in older A320ceos.
#
# **Bottleneck under test (own, not in the brief):** the supply of serviceable GTF engines. An A320neo that loses an engine flies
# again only when a spare engine is free; shop visits take about 18 months, so without a spare the aircraft waits.
# Fewer flying aircraft -> no spare aircraft in the schedule -> cancellations and delays for the whole network.
#
# Hypotheses were written **before** looking at the results (see README). Significance level alpha = 0.05.
# Every test uses the unit that is (close to) independent: **aircraft**, **week** or **engine event**, never single aircraft-days.

# %%
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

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

# 1.2 dates: ISO and dd.mm.yyyy mixed
n_ru = df["date"].str.contains(r"\.").sum()
df["date"] = [pd.to_datetime(v, format="%d.%m.%Y") if "." in v else pd.to_datetime(v, format="%Y-%m-%d") for v in df["date"]]
log.append(f"1.2 dates converted from dd.mm.yyyy: {n_ru}")

# 1.3 aircraft_id: spaces / lower case
changed = (df["aircraft_id"] != df["aircraft_id"].str.strip().str.upper()).sum()
df["aircraft_id"] = df["aircraft_id"].str.strip().str.upper()
log.append(f"1.3 aircraft_id trimmed/upper-cased: {changed}")
dup_key = df.duplicated(["date", "aircraft_id"]).sum()
assert dup_key == 0, "one row per aircraft per day"
log.append("    check: one row per aircraft per day (no duplicates of date + aircraft_id)")

# 1.4 aircraft_type: Airbus codes and marketing names mixed
df["aircraft_type"] = df["aircraft_type"].replace({"A320-200N": "A320neo", "A320-200": "A320ceo"})
assert set(df["aircraft_type"]) == {"A320neo", "A320ceo"}
assert ((df["aircraft_type"] == "A320neo") == (df["engine_type"] == "PW1100G")).all(), "type and engine must match"
log.append("1.4 aircraft_type unified to A320neo / A320ceo; check: every A320neo has PW1100G, every A320ceo CFM56")

# 1.5 status: Russian / English / upper case -> 5 values
status_map = {"in_service": "in_service", "в эксплуатации": "in_service", "in service": "in_service",
              "aog_engine": "aog_engine", "aog двигатель": "aog_engine", "aog engine": "aog_engine",
              "engine_change": "engine_change", "замена двигателя": "engine_change", "engine change": "engine_change",
              "aog_other": "aog_other", "aog техника": "aog_other", "aog other": "aog_other",
              "maintenance": "maintenance", "то": "maintenance"}
st = df["status"].str.strip().str.lower()
assert not set(st) - set(status_map), set(st) - set(status_map)
df["status"] = st.map(status_map)
log.append(f"1.5 status unified to {sorted(df['status'].unique())}")

# 1.6 numeric columns
for c in ["sectors_planned", "sectors_flown", "sectors_cancelled", "sectors_on_time", "spare_engines_in_pool"]:
    df[c] = pd.to_numeric(df[c])

# 1.7 sectors_planned: impossible values (-1, 99) -> rebuilt as flown + cancelled (the rule holds in every other row)
ok = df["sectors_planned"] == df["sectors_flown"] + df["sectors_cancelled"]
bad = ~ok
log.append(f"1.7 sectors_planned impossible values fixed from flown + cancelled: {bad.sum()} (values seen: {sorted(df.loc[bad, 'sectors_planned'].unique())})")
df.loc[bad, "sectors_planned"] = df.loc[bad, "sectors_flown"] + df.loc[bad, "sectors_cancelled"]
assert (df["sectors_on_time"] <= df["sectors_flown"]).all()

# 1.8 spare_engines_in_pool: -999 sentinel -> value from the other aircraft on the same day (one pool per day)
sent = df["spare_engines_in_pool"] == -999
df.loc[sent, "spare_engines_in_pool"] = np.nan
df["spare_engines_in_pool"] = df.groupby("date")["spare_engines_in_pool"].transform(lambda s: s.fillna(s.median()))
assert df["spare_engines_in_pool"].notna().all()
log.append(f"1.8 spare_engines_in_pool: {sent.sum()} sentinels -999 restored from the same day's pool value")

# 1.9 avg_dep_delay_min: '23 мин' text, missing codes; blank is structural when nothing was flown
d = df["avg_dep_delay_min"].str.replace("мин", "", regex=False).str.strip()
miss_codes = d.isin(["н/д", "NA"]).sum() + ((d == "") & (df["sectors_flown"] > 0)).sum()
n_text = df["avg_dep_delay_min"].str.contains("мин").sum()
df["avg_dep_delay_min"] = pd.to_numeric(d.replace({"": np.nan, "н/д": np.nan, "NA": np.nan}))
log.append(f"1.9 avg_dep_delay_min: {n_text} values with 'мин' converted; {miss_codes} truly missing on flying days -> blank "
           f"(not used in tests; OTP comes from sector counts); blank on non-flying days is structural")

# 1.10 engine event columns are blank unless the aircraft is grounded for an engine: structural, kept
eng = df["status"].isin(["aog_engine", "engine_change"])
assert (df.loc[eng, "engine_event_id"] != "").all() and (df.loc[~eng, "engine_event_id"] == "").all()
log.append(f"1.10 engine_event_id / spare_available_at_removal blank on {(~eng).sum()} non-engine days: structural, kept")

# 1.11 outliers
hi = (df["avg_dep_delay_min"] > 180).sum()
log.append(f"1.11 avg_dep_delay_min > 180 min: {hi} rows; kept (real long delays); tests below use sector counts, not this column")
print("\n".join(log))

# %% [markdown]
# ## 2. Derived columns

# %%
df["year"] = df["date"].dt.year
df["month"] = df["date"].dt.month
df["season"] = df["month"].map(lambda m: "winter" if m in (12, 1, 2) else ("summer" if m in (6, 7, 8) else "shoulder"))
df["week_start"] = df["date"] - pd.to_timedelta(df["date"].dt.weekday, unit="D")
df["available"] = (df["status"] == "in_service").astype(int)            # TARGET for H0-1, H0-4, H0-5
df["grounded_engine"] = df["status"].isin(["aog_engine", "engine_change"]).astype(int)
cols = ["date", "year", "month", "season", "week_start", "aircraft_id", "aircraft_type", "engine_type", "status",
        "available", "grounded_engine", "engine_event_id", "spare_available_at_removal", "spare_engines_in_pool",
        "sectors_planned", "sectors_flown", "sectors_cancelled", "sectors_on_time", "avg_dep_delay_min"]
clean = df[cols].sort_values(["date", "aircraft_id"]).reset_index(drop=True)
clean.to_csv("data_clean.csv", index=False)
print("clean shape:", clean.shape)

# one row per day for the whole fleet
day = clean.groupby("date").agg(
    neo_grounded=("grounded_engine", "sum"), available_aircraft=("available", "sum"),
    lines_planned=("sectors_planned", lambda s: (s > 0).sum()), sectors_planned=("sectors_planned", "sum"),
    sectors_flown=("sectors_flown", "sum"), sectors_cancelled=("sectors_cancelled", "sum"),
    sectors_on_time=("sectors_on_time", "sum"), spare_engines=("spare_engines_in_pool", "first"))
day["spare_aircraft"] = day["available_aircraft"] - day["lines_planned"]
day["otp"] = day["sectors_on_time"] / day["sectors_flown"]
day["year"] = day.index.year; day["month"] = day.index.month

def otp(mask):
    s = clean[mask]
    return s["sectors_on_time"].sum() / s["sectors_flown"].sum()

Y, M = clean["year"], clean["month"]
share_otp = {
    "OTP Jun-Aug 2025, %": (73, otp((Y == 2025) & M.isin([6, 7, 8]))),
    "OTP Jun-Aug 2026, %": (84, otp((Y == 2026) & M.isin([6, 7, 8]))),
    "OTP Jan-Aug 2025, %": (76, otp((Y == 2025) & (M <= 8))),
    "OTP Jan-Aug 2026, %": (81, otp((Y == 2026) & (M <= 8))),
}
nov13 = clean[(clean.date == "2025-11-13") & (clean.aircraft_type == "A320neo")]["grounded_engine"].sum()
print(f"A320neos grounded for engines on 13 Nov 2025: {nov13} of 13 (press: all 13 parked)")
print(f"engine events: {clean.loc[clean.engine_event_id != '', 'engine_event_id'].nunique()}")

# %% [markdown]
# ## 2b. Real base check: simulated vs real public numbers (real_anchors.csv)

# %%
real = pd.read_csv("real_anchors.csv")
print(real[["metric", "period", "value", "unit", "entity", "source"]].to_string(index=False))
chk = pd.DataFrame([(k, r, round(s * 100, 1)) for k, (r, s) in share_otp.items()], columns=["check", "real", "simulated"])
chk.loc[len(chk)] = ["A320neos parked, Nov 2025", 13, nov13]
chk["gap"] = (chk["simulated"] - chk["real"]).round(1)
print()
print(chk.to_string(index=False))
assert (chk["gap"].abs() <= 3.5).all(), "simulation drifted away from the real base"

# %% [markdown]
# ## 3. Process map: where do aircraft wait?
# Engine removed -> engine sent to shop (about 18 months off-wing) -> spare engine from the pool? -> yes: engine change, 3-6 days / no: aircraft waits on the ground -> aircraft back in the schedule.

# %%
mon = clean.assign(m=clean.date.dt.to_period("M")).groupby("m").agg(
    neo_grounded=("grounded_engine", lambda s: s.sum()), days=("date", "nunique"), spare=("spare_engines_in_pool", "mean"),
    cancelled=("sectors_cancelled", "sum"), planned=("sectors_planned", "sum"))
mon["avg_neo_grounded"] = (mon["neo_grounded"] / mon["days"]).round(1)
mon["cancel_share_%"] = (mon["cancelled"] / mon["planned"] * 100).round(1)
print(mon[["avg_neo_grounded", "spare", "cancel_share_%"]].round(1).to_string())
st_days = clean.groupby(["aircraft_type", "status"]).size().unstack(fill_value=0)
print((st_days.div(st_days.sum(axis=1), axis=0) * 100).round(1))

# %% [markdown]
# ## 4. Hypothesis tests
# ### Pair 1 (is the bottleneck real?) - unit: aircraft (28)
# * **H1:** A320neos (GTF engines) are available for flying on a smaller share of days than A320ceos.
# * **H0:** the share of days available is the same for A320neo and A320ceo aircraft.
# * **Test:** permutation test on aircraft-level availability (20,000 re-labellings), Welch t-test as a check. Days of one aircraft are not
#   independent, so each aircraft counts once.

# %%
alpha = 0.05
rng_t = np.random.default_rng(7)
results = []


def fmt_p(v):
    return "< 0.001" if v < 0.001 else f"{v:.3f}"


def perm_test(a, b, n=20_000):
    a, b = np.asarray(a, float), np.asarray(b, float)
    obs = a.mean() - b.mean(); pool = np.r_[a, b]
    diffs = np.empty(n)
    for i in range(n):
        p = rng_t.permutation(pool); diffs[i] = p[:len(a)].mean() - p[len(a):].mean()
    return obs, (np.sum(np.abs(diffs) >= abs(obs)) + 1) / (n + 1)


ac = clean.groupby(["aircraft_id", "aircraft_type"])["available"].mean().reset_index()
neo = ac.loc[ac.aircraft_type == "A320neo", "available"]; ceo = ac.loc[ac.aircraft_type == "A320ceo", "available"]
d1, p1 = perm_test(neo, ceo)
_, p1_w = stats.ttest_ind(neo, ceo, equal_var=False)
print(f"availability per aircraft: A320neo mean {neo.mean():.1%} (n={len(neo)}, range {neo.min():.0%}-{neo.max():.0%}) | "
      f"A320ceo mean {ceo.mean():.1%} (n={len(ceo)}, range {ceo.min():.0%}-{ceo.max():.0%})")
print(f"difference {d1*100:+.1f} pp | permutation p = {fmt_p(p1)} | Welch p = {fmt_p(p1_w)}")
results.append(("H0-1 availability same for A320neo and A320ceo", "permutation test (aircraft)", f"{neo.mean():.0%} vs {ceo.mean():.0%} of days", p1))

# %% [markdown]
# ### Pair 2 (does it hurt the network?) - unit: week (91)
# * **H1:** in weeks with at most 1 spare aircraft on average, a smaller share of sectors leaves on time.
# * **H0:** weekly OTP is the same in tight weeks (<= 1 spare aircraft on average) and other weeks, after allowing for the season.
# * **Test:** regression of weekly OTP on a "tight week" flag plus season dummies, with **Newey-West** standard errors (4-week lag),
#   because neighbouring weeks are alike (autocorrelation).

# %%
wk = day.groupby(pd.Grouper(freq="W-MON", label="left", closed="left")).agg(
    spare=("spare_aircraft", "mean"), on_time=("sectors_on_time", "sum"), flown=("sectors_flown", "sum"),
    cancelled=("sectors_cancelled", "sum"), planned=("sectors_planned", "sum"), month=("month", "first"), days=("otp", "size"))
wk = wk[wk["days"] == 7].copy()
wk["otp"] = wk["on_time"] / wk["flown"]
wk["tight"] = (wk["spare"] <= 1).astype(int)
wk["season"] = wk["month"].map(lambda m: "winter" if m in (12, 1, 2) else ("summer" if m in (6, 7, 8) else "shoulder"))


def ols_nw(y, X, lag=4):
    y = np.asarray(y, float); X = np.asarray(X, float)
    XtX_inv = np.linalg.inv(X.T @ X); b = XtX_inv @ X.T @ y; u = y - X @ b
    S = (X * u[:, None]).T @ (X * u[:, None])
    for L in range(1, lag + 1):
        w = 1 - L / (lag + 1)
        G = (X[L:] * u[L:, None]).T @ (X[:-L] * u[:-L, None])
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    se = np.sqrt(np.diag(V)); p = 2 * stats.t.sf(np.abs(b / se), df=len(y) - X.shape[1])
    return b, se, p


X = np.column_stack([np.ones(len(wk)), wk["tight"], (wk["season"] == "summer").astype(int), (wk["season"] == "winter").astype(int)])
b2, se2, p2s = ols_nw(wk["otp"], X)
otp_t = wk.loc[wk.tight == 1, "otp"].mean(); otp_n = wk.loc[wk.tight == 0, "otp"].mean()
ci2 = (b2[1] - 1.96 * se2[1], b2[1] + 1.96 * se2[1])
print(f"weeks: {len(wk)} ({wk.tight.sum()} tight) | raw OTP tight {otp_t:.1%} vs other {otp_n:.1%}")
print(f"tight-week effect after season: {b2[1]*100:+.1f} pp (95% CI {ci2[0]*100:.1f} to {ci2[1]*100:.1f}), Newey-West p = {fmt_p(p2s[1])}")
c_t = wk.loc[wk.tight == 1, "cancelled"].sum() / wk.loc[wk.tight == 1, "planned"].sum()
c_n = wk.loc[wk.tight == 0, "cancelled"].sum() / wk.loc[wk.tight == 0, "planned"].sum()
print(f"cancelled share of planned sectors: tight weeks {c_t:.1%} vs other {c_n:.1%}")
p2 = p2s[1]
results.append(("H0-2 weekly OTP same in tight (<=1 spare aircraft) and other weeks", "OLS + season, Newey-West (week)",
                f"{otp_t:.0%} vs {otp_n:.0%} ({b2[1]*100:+.1f} pp after season, CI {ci2[0]*100:.1f} to {ci2[1]*100:.1f})", p2))

# %% [markdown]
# ### Pair 3 (why is it stuck?) - unit: engine event (39)
# * **H1:** when no spare engine is free at the moment of removal, the aircraft stays on the ground much longer.
# * **H0:** days on the ground are the same for engine events with and without a free spare engine.
# * **Test:** Mann-Whitney U (durations are very skewed), permutation test on log-days as a check. Events wait in one shared queue,
#   so they are not fully independent; the effect is large enough that this does not change the conclusion.
#   Events still open on 30 Sep 2026 are censored (true duration is longer); they are flagged and all are in the "no spare" group.

# %%
evd = (clean[clean.engine_event_id != ""].groupby("engine_event_id")
       .agg(start=("date", "min"), end=("date", "max"), days=("date", "size"), spare=("spare_available_at_removal", "first"),
            aircraft=("aircraft_id", "first")))
evd["open_at_end"] = evd["end"] == clean["date"].max()
evd["started_before_data"] = evd["start"] == clean["date"].min()
yes = evd.loc[evd.spare == "yes", "days"]; no = evd.loc[evd.spare == "no", "days"]
u3, p3 = stats.mannwhitneyu(no, yes, alternative="two-sided")
_, p3_perm = perm_test(np.log(no), np.log(yes))
print(f"events: {len(evd)} | spare free: n={len(yes)}, median {yes.median():.0f} days (max {yes.max()}) | "
      f"no spare: n={len(no)}, median {no.median():.0f} days (IQR {no.quantile(.25):.0f}-{no.quantile(.75):.0f})")
print(f"censored events (still open 30 Sep 2026): {int(evd.open_at_end.sum())}; started before data: {int(evd.started_before_data.sum())}")
print(f"Mann-Whitney p = {fmt_p(p3)} | permutation on log-days p = {fmt_p(p3_perm)}")
results.append(("H0-3 days on ground same with and without a free spare engine", "Mann-Whitney (engine event)",
                f"median {yes.median():.0f} vs {no.median():.0f} days", p3))

# %% [markdown]
# ### Pair 4 (did more engines help? before/after) - unit: A320neo aircraft (13, paired)
# * **H1:** each A320neo spent a smaller share of summer days grounded for engines in 2026 (after 11 extra engines were secured) than in 2025.
# * **H0:** the share of Jun-Sep days grounded for engines is the same in 2025 and 2026 for the same aircraft.
# * **Test:** Wilcoxon signed-rank (paired, exact for 13 aircraft).

# %%
summer = clean[clean.month.isin([6, 7, 8, 9])]
pn = summer[summer.aircraft_type == "A320neo"].pivot_table(index="aircraft_id", columns="year", values="grounded_engine", aggfunc="mean")
w4, p4 = stats.wilcoxon(pn[2025], pn[2026])
print(pn.round(2).T.to_string())
print(f"mean share grounded Jun-Sep: 2025 {pn[2025].mean():.0%} vs 2026 {pn[2026].mean():.0%} | {int((pn[2026] < pn[2025]).sum())} of 13 aircraft improved | Wilcoxon p = {fmt_p(p4)}")
results.append(("H0-4 A320neo engine-grounded share same Jun-Sep 2025 vs 2026", "Wilcoxon signed-rank (aircraft, paired)",
                f"{pn[2025].mean():.0%} vs {pn[2026].mean():.0%} of days", p4))

# %% [markdown]
# ### Pair 5 (competing reason: did everything just get better?) - unit: A320ceo aircraft (13 in the fleet both summers, paired)
# * **H1:** A320ceos (no GTF engines) were also available more often in summer 2026 than in summer 2025, i.e. maintenance improved in general.
# * **H0:** the A320ceo availability share in Jun-Sep is the same in 2025 and 2026.
# * **Test:** Wilcoxon signed-rank (paired).

# %%
pc = summer[summer.aircraft_type == "A320ceo"].pivot_table(index="aircraft_id", columns="year", values="available", aggfunc="mean").dropna()
w5, p5 = stats.wilcoxon(pc[2025], pc[2026])
print(f"A320ceo availability Jun-Sep: 2025 {pc[2025].mean():.1%} vs 2026 {pc[2026].mean():.1%} (n={len(pc)}) | Wilcoxon p = {fmt_p(p5)}")
results.append(("H0-5 A320ceo availability same Jun-Sep 2025 vs 2026", "Wilcoxon signed-rank (aircraft, paired)",
                f"{pc[2025].mean():.1%} vs {pc[2026].mean():.1%} of days", p5))

# %%
res = pd.DataFrame(results, columns=["hypothesis", "test", "groups", "p_value"])
res["decision"] = np.where(res["p_value"] < alpha, "H0 rejected", "H0 not rejected")
res["p_value"] = res["p_value"].map(fmt_p)
res.to_csv("results_summary.csv", index=False)
print(res.to_string(index=False))

# %% [markdown]
# ## 5. What-if for the advice (simulated data, not an achieved result)
# Goldratt step 3 (subordinate): plan the schedule to the engines you have. If the 2025 tight weeks had kept at least 2 spare aircraft
# (by planning fewer lines), the tight-week penalty would disappear on the sectors still flown. Rough estimate from H0-2's coefficient.

# %%
w25 = wk[wk.index.year == 2025]
tight_sectors = w25.loc[w25.tight == 1, "flown"].sum()
gain = -b2[1] * tight_sectors
otp25 = w25["on_time"].sum() / w25["flown"].sum()
print(f"2025: {int(w25.tight.sum())} tight weeks, {tight_sectors:,.0f} sectors flown in them")
print(f"what-if OTP 2025: {otp25:.1%} -> {(w25['on_time'].sum() + gain) / w25['flown'].sum():.1%} "
      f"(rough; the cost is fewer planned lines, i.e. fewer seats sold)")

# %% [markdown]
# ## 6. Charts used in the memo

# %%
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
ax = axes[0]
dd = day["neo_grounded"].rolling(7).mean()
ax.fill_between(dd.index, dd, color="#d1495b", alpha=0.85, label="A320neos grounded for engines (7-day avg)")
ax.plot(day.index, day["spare_engines"], color="#2e86ab", lw=1.5, label="spare engines in pool")
ax.axhline(13, color="grey", lw=0.6, ls=":")
ax.text(day.index[5], 13.3, "13 = whole A320neo fleet", fontsize=7, color="grey")
ax.set_ylabel("count"); ax.set_title("Grounded A320neos vs spare engines"); ax.legend(frameon=False, fontsize=7, loc="upper right")
ax.set_ylim(0, 16.5)
ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10])); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
ax.tick_params(axis="x", labelsize=8)
ax = axes[1]
g = wk.groupby(["season", "tight"])["otp"].mean().unstack().reindex(["winter", "shoulder", "summer"]) * 100
x = np.arange(3)
ax.bar(x - 0.2, g[1], 0.4, color="#d1495b", label="tight week (<=1 spare aircraft)")
ax.bar(x + 0.2, g[0], 0.4, color="#2e86ab", label="other weeks")
for i in range(3):
    for off, col in ((-0.2, 1), (0.2, 0)):
        v = g.iloc[i][col]
        if not np.isnan(v):
            ax.text(i + off, v + 1, f"{v:.0f}%", ha="center", fontsize=8)
ax.set_xticks(x, ["winter", "shoulder", "summer"]); ax.set_ylim(50, 100); ax.set_ylabel("on-time sectors, %")
ax.set_title("No spare aircraft -> lower OTP"); ax.legend(frameon=False, fontsize=7, loc="upper left")
plt.tight_layout(); plt.savefig("fig_memo.png", dpi=200)
print("saved fig_memo.png")

# %%
# Process map (step 3 of the method)
fig, ax = plt.subplots(figsize=(10, 2.8)); ax.axis("off")
steps = ["Engine\nremoved", "Engine to\nshop (~18 mo\noff-wing)", "Spare engine\nfree?", "Engine change\n3-6 days", "Aircraft back\nin schedule"]
xs = [0, 1.9, 3.8, 5.7, 7.6]
for x0, t in zip(xs, steps):
    col = "#d1495b" if "Spare" in t else "#9aa5b1"
    ax.add_patch(plt.Rectangle((x0, 0.45), 1.5, 0.7, color=col, alpha=0.35 if col == "#9aa5b1" else 0.55, lw=0))
    ax.text(x0 + 0.75, 0.8, t, ha="center", va="center", fontsize=8.5)
for i in range(4):
    ax.annotate("", xy=(xs[i + 1], 0.8), xytext=(xs[i] + 1.5, 0.8), arrowprops=dict(arrowstyle="->"))
ax.text(4.55, 0.3, "no: aircraft waits on the ground (median " + f"{no.median():.0f}" + " days)", ha="center", fontsize=8.5, color="#d1495b")
ax.text(4.55, 0.12, "POTENTIAL BOTTLENECK: supply of serviceable GTF engines", ha="center", fontsize=9, color="#d1495b", weight="bold")
ax.text(4.55, 1.32, "fewer aircraft -> no spare aircraft in the schedule -> cancellations and delays", ha="center", fontsize=8.5)
ax.set_xlim(-0.1, 9.2); ax.set_ylim(0, 1.45)
plt.tight_layout(); plt.savefig("process_map.png", dpi=200)
print("saved process_map.png")
