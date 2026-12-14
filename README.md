# FlyArystan: the turnaround is the bottleneck

**Data Analytics, Project 2, Task 2.** A late inbound plane makes the next flight late. I test where FlyArystan's delays get stuck.

**Start here:** [`memo.pdf`](memo.pdf) (1 page), then [`data_note.pdf`](data_note.pdf).

![Process map](process_map.png)

## Problem → bottleneck → H1 → H0 → data → test → outcome

| Step | |
|---|---|
| **Problem** | OTP was 73% in summer 2025 and 81% in Jan–Aug 2026. About 1 flight in 5 leaves more than 15 min late. Regulator fines of 1,000 MRP (≈3.7 mln tenge) for poor care during delays. |
| **Bottleneck** | The ground turnaround between two flights of the same aircraft. 52% of delay minutes are inherited from the late inbound aircraft. The average delay grows from 4.8 min (1st flight of the day) to 18.6 min (6th). |
| **Possible reasons** | (a) tight scheduled turn buffer, (b) slow ground handling on full flights, (c) technical faults, (d) crew duty-time limits late in the day. Tested first: (a), then (b) as a competing reason. |
| **Data** | 10,626 simulated flights, Jan–Aug 2026, calibrated to the real OTP (81%) and EUROCONTROL's knock-on delay share (46%). See `data_note.pdf`. |

## Hypotheses (written before running the tests, α = 0.05)

| # | H0 (tested) | Test | Result | Decision |
|---|---|---|---|---|
| 1 | On-time share is the same after a late (>15 min) and an on-time inbound | chi-square | 32% vs 90% on time, p < 0.001 | **H0 rejected** |
| 2 | Mean departure delay is the same for tight (≤35 min) and standard (>35 min) turns | Welch t-test (+ Mann-Whitney) | 14.1 vs 12.3 min, p = 0.015 | **H0 rejected** |
| 3 | Mean delay is the same for the 1st flight and flights 4–6 | Welch t-test (+ Mann-Whitney) | 4.8 vs 15.9 min, p < 0.001 | **H0 rejected** |
| 4 | Ground-handling delay share is the same for full (≥90%) and other flights | chi-square | 4.1% vs 3.9%, p = 0.685 | H0 not rejected |
| 5 | **Fix test (A/B pilot, simulated):** OTP of flights 3–6 is the same with and without +10 min on tight turns | chi-square | 75% vs 81%, p < 0.001 | **H0 rejected** |

H0 1–4 prove the bottleneck (Goldratt step 1). H0 5 shows how to prove the fix (steps 2–4): a planned A/B pilot, simulated to check that 3 months on 8 aircraft are enough. It is not proof that the fix works in reality.

After a late inbound, only 20% of tight turns leave on time vs 43% of standard turns.

**Advice (Goldratt step 2, exploit, no new money):** add 10 min only to tight turns from the 3rd rotation on, and protect the first wave. Direct effect alone: OTP 81.7% → 82.9%, before second-round savings. Prove it with the A/B pilot (H0 5). Invest (spare aircraft) only if that is not enough. Confirm first with real IATA delay codes 91–96.

## Real base

`real_anchors.csv` lists every real number used (OTP by period, EU average, EUROCONTROL knock-on share, Kazakhstan air passengers, regulator fine, seats), with source URL and access date. The notebook compares simulated vs real: all gaps ≤ 3.5 percentage points (e.g. OTP Jan–Aug 2026: real 81%, simulated 81.7%).

## Files

| File | What it is |
|---|---|
| `memo.pdf` | 1-page memo: problem, bottleneck, H1, H0, result, advice |
| `data_note.pdf` | sources with URLs, data dictionary, cleaning steps, bias check, limits |
| `data_raw.csv` | raw simulated export (10,785 rows, dirty on purpose) |
| `data_clean.csv` | final clean data (10,626 rows × 26 columns) |
| `data_dictionary.csv` | name, meaning, type, unit, range, missing code for every column |
| `analysis.ipynb` | cleaning + real-base check + process map + 5 hypothesis tests + what-if + charts (with outputs) |
| `clean_and_test.py` | same code as the notebook, as a script |
| `simulate_raw.py` | generates `data_raw.csv` (seed 2026) |
| `real_anchors.csv` | real public numbers behind the simulation, with URLs and access dates |
| `simulate_ab.py`, `data_ab_pilot.csv` | A/B pilot of the fix (seed 2027), used for H0 5 |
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

The data is simulated on a real base. The knock-on mechanism is part of the simulation, so the tests show the likely size of the effect, not proof for the real airline. No personal data: all aircraft and flight IDs are made up.
