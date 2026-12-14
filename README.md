# FlyArystan: aircraft turnaround as a potential bottleneck

**Data Analytics, Project 2, Task 2.** A late inbound plane can make the next flight late. I test where FlyArystan's delays get stuck.

**Start here:** [`memo.pdf`](memo.pdf) (1 page), then [`data_note.pdf`](data_note.pdf).

![Process map](process_map.png)

## Problem → bottleneck → H1 → H0 → data → test → outcome

| Step | |
|---|---|
| **Problem** | Public figures: OTP was 73% in summer 2025 and 81% in Jan–Aug 2026. About 1 flight in 5 leaves more than 15 min late. Regulator fines of 1,000 MRP (≈3.7 mln tenge) for poor care during delays. |
| **Bottleneck** | The analysis identifies aircraft turnaround as a **potential** operational bottleneck contributing to reactionary (knock-on) delays. It does not prove that turnaround is the only cause. In the **simulated** dataset, 49.5% of delay minutes (reactionary minutes / all positive departure-delay minutes) are inherited from the late inbound aircraft (not an official FlyArystan figure; EUROCONTROL reports 46% for Europe). The average delay grows from 4.8 min (1st flight of the day) to 18.6 min (6th). |
| **Possible reasons** | (a) tight scheduled turn buffer, (b) slow ground handling on full flights, (c) technical faults, (d) crew duty-time limits late in the day. Tested first: (a), then (b) as a competing reason. |
| **Data** | 10,626 simulated flights, Jan–Aug 2026, calibrated to public OTP figures (81%) and EUROCONTROL's knock-on delay share (46%). Not internal FlyArystan data. See `data_note.pdf`. |

## Hypotheses (written before running the tests, α = 0.05)

**Flights are not independent.** The flights of one aircraft on one day are linked (a late 1st flight makes the 2nd late). So every test uses the **aircraft-day** (one aircraft, one day; 1,944 clusters) as the unit. The naive flight-level p-values are printed in the notebook only for comparison.

| # | H0 (tested) | Test (aircraft-day level) | Result | Decision |
|---|---|---|---|---|
| 1 | On-time share is the same after a late (>15 min) and an on-time inbound | difference in shares, cluster-robust SE + cluster bootstrap | 32% vs 90% (−58 pp, 95% CI −61 to −55), p < 0.001 | **H0 rejected** |
| 2 | Mean departure delay is the same for tight (≤35 min) and standard (>35 min) turns | difference in means, cluster-robust SE + cluster bootstrap | 14.1 vs 12.3 min (+1.9, CI 0.4 to 3.3), p = 0.014 | **H0 rejected** |
| 3 | Mean delay is the same for the 1st flight and flights 4–6 of the same aircraft-day | paired t-test within aircraft-day (+ Wilcoxon), only the 1,425 aircraft-days with all 6 flights | 4.9 vs 16.3 min (+11.4, CI 9.5 to 13.3), p < 0.001 | **H0 rejected** |
| 4 | Ground-handling delay share is the same for full (≥90%) and other flights | difference in shares, cluster-robust SE + cluster bootstrap | 4.1% vs 3.9% (+0.2 pp, CI −0.8 to 1.2), p = 0.642 | H0 not rejected |
| 5 | **Simulated A/B pilot:** OTP of flights 3–6 is the same with and without +10 min on tight turns | permutation test on aircraft-day means (unit of randomization) | 76% vs 80% (+4.0 pp, CI −0.8 to 9.1), p = 0.112 | H0 not rejected |

H0-2 is small on average, but after a late inbound only 20% of tight turns leave on time vs 43% of standard ones (cluster p < 0.001).

**About H0-5.** The A/B pilot is a simulated experiment designed to demonstrate how the proposed intervention could be tested. The results are not evidence of actual operational improvement at FlyArystan. A real pilot should randomly assign aircraft-days to control and treatment groups, then compare on-time performance at the aircraft-day level to account for dependence between flights. Counted correctly at the aircraft-day level, the simulated 3-month pilot on 8 aircraft is too small to detect a 4 pp effect (a naive flight-level test would wrongly give p < 0.001). For 80% power, a real pilot would need roughly 1,100 aircraft-days per group (≈ 9 months on 8 aircraft, or less time on more aircraft). This is a rough estimate based on the variance and effect size of the simulation, not a guarantee for a real experiment: a real pilot's variance and effect may differ.

**Advice (Goldratt step 2, exploit, no new money):** add 10 min only to tight turns from the 3rd rotation on, and protect the first wave. **What-if simulation, not an achieved result:** direct effect alone OTP 81.7% → 82.9%. Test it with a properly sized real pilot (above). Invest (spare aircraft) only if that is not enough. Confirm first with real IATA delay codes 91–96.

## Real base

`real_anchors.csv` lists every real number used (OTP by period, EU average, EUROCONTROL knock-on share, Kazakhstan air passengers, regulator fine, seats), with source URL and access date. The notebook compares simulated vs real: all gaps ≤ 3.5 percentage points (e.g. OTP Jan–Aug 2026: real 81%, simulated 81.7%).

## Files

| File | What it is |
|---|---|
| `memo.pdf` | 1-page memo: problem, bottleneck, H1, H0, result, advice |
| `data_note.pdf` | sources with URLs, data dictionary, cleaning steps, bias check, limits |
| `data_raw.csv` | raw simulated export (10,785 rows, dirty on purpose) |
| `data_clean.csv` | final clean data (10,626 rows × 27 columns) |
| `data_dictionary.csv` | name, meaning, type, unit, range, missing code for every column |
| `analysis.ipynb` | cleaning + real-base check + process map + 5 hypothesis tests at aircraft-day level + what-if + power check + charts (with outputs) |
| `clean_and_test.py` | same code as the notebook, as a script |
| `simulate_raw.py` | generates `data_raw.csv` (seed 2026) |
| `real_anchors.csv` | real public numbers behind the simulation, with URLs and access dates |
| `simulate_ab.py`, `data_ab_pilot.csv` | simulated A/B pilot of the fix (seed 2027), used for H0-5 |
| `process_map.png` | process map with the bottleneck marked |
| `build_docs.py` | builds the PDFs and the dictionary |
| `results_summary.csv`, `fig_memo.png` | test table and memo chart |

## Reproduce

```bash
pip install pandas numpy scipy matplotlib reportlab
python simulate_raw.py      # -> data_raw.csv
python simulate_ab.py       # -> data_ab_pilot.csv
python clean_and_test.py    # -> data_clean.csv, results_summary.csv, fig_memo.png, process_map.png
python build_docs.py        # -> data_dictionary.csv, data_note.pdf, memo.pdf
```

## Limits

The data is simulated on a real base. The knock-on mechanism is part of the simulation, so the tests show the likely size of the effect, not proof for the real airline. The A/B pilot and the what-if are simulations, not achieved results. No personal data: all aircraft and flight IDs are made up.
