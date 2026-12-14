# FlyArystan: A320neos waiting for engines as a potential bottleneck

**Data Analytics, Project 2, Task 2.** In 2025 FlyArystan lost its A320neos one by one to Pratt & Whitney GTF engine problems; by November 2025 all 13 were parked. I test whether the supply of serviceable engines is the bottleneck behind the airline's weak 2025 punctuality.

**Own bottleneck:** this bottleneck is not in the brief (the brief lists turnaround/delay chains and delay compensation for FlyArystan). It is backed by 7 public sources of my own (none of them is cited in the brief), listed below and in `data_note.pdf`.

**Start here:** [`memo.pdf`](memo.pdf) (1 page), then [`data_note.pdf`](data_note.pdf).

![Process map](process_map.png)

## Problem → bottleneck → H1 → H0 → data → test → outcome

| Step | |
|---|---|
| **Problem** | Public figures: FlyArystan OTP 73% in summer 2025 vs 84% in summer 2026. In Q3 2025 Air Astana Group had 14 unplanned GTF engine removals; working engines went to Air Astana's A321neos, and all 13 FlyArystan A320neos were parked by 13 Nov 2025. Cost to the group: about $23.7 mln EBITDA in one quarter. |
| **Bottleneck** | The analysis identifies the **supply of serviceable GTF engines** as a **potential** bottleneck. Engines spend about 18 months off-wing; an A320neo that loses an engine flies again only when a spare engine is free. Fewer flying aircraft leave no spare aircraft in the schedule, so faults turn into cancellations and delays. It does not prove that engines are the only cause of delays. |
| **Possible reasons** | (a) no free spare engine (shop queue), (b) the schedule is not cut to the aircraft really available, (c) general maintenance problems across the fleet, (d) peak-season demand. Tested: (a) in H0-1, H0-3, H0-4; (b) in H0-2; (c) in H0-5 as the competing reason; (d) controlled by season in H0-2. |
| **Data** | 17,211 simulated aircraft-days (13 A320neo + 15 A320ceo, 1 Jan 2025 – 30 Sep 2026), calibrated to public fleet, engine and OTP figures. Not internal FlyArystan data. See `data_note.pdf`. |

## Hypotheses (written before running the tests, α = 0.05)

**Days of one aircraft are not independent, and neighbouring weeks are alike.** So no test treats single aircraft-days as independent: each test uses the aircraft, the week (with Newey-West standard errors) or the engine event as its unit.

| # | H0 (tested) | Test (unit) | Result | Decision |
|---|---|---|---|---|
| 1 | A320neo and A320ceo aircraft are available on the same share of days | permutation test (aircraft, 13 vs 15) | 55% vs 98% of days, p < 0.001 | **H0 rejected** |
| 2 | Weekly OTP is the same in weeks with ≤ 1 spare aircraft and other weeks, after season | OLS + season dummies, Newey-West SE (week, 90) | 74% vs 83%; −8.6 pp after season (CI −9.6 to −7.6), p < 0.001 | **H0 rejected** |
| 3 | Days on the ground are the same with and without a free spare engine | Mann-Whitney (engine event, 15 vs 24) | median 5 vs 201 days, p < 0.001 | **H0 rejected** |
| 4 | Before/after: each A320neo's Jun–Sep engine-grounded share is the same in 2025 and 2026 | Wilcoxon signed-rank (aircraft, 13 pairs) | 75% vs 9% of days, all 13 improved, p < 0.001 | **H0 rejected** |
| 5 | Competing reason: A320ceo availability is the same in Jun–Sep 2025 and 2026 | Wilcoxon signed-rank (aircraft, 14 pairs) | 99.2% vs 96.8%, p = 0.055 | H0 not rejected |

H0-5 not rejected means the 2026 recovery did not come from better maintenance in general: the A320ceos (no GTF engines) did not improve. It came from engines.

In tight weeks, 14.3% of planned sectors were cancelled vs 0% in other weeks.

H0-3 caveat: 4 engine events are still open on 30 Sep 2026 and 2 started before the data, so the "no spare" waiting times are underestimated; the true gap is larger.

**Advice (Goldratt's 5 steps):**
1. **Identify:** serviceable GTF engines (H0-1, H0-3).
2. **Exploit** (no new money): put every serviceable engine on the aircraft that flies the most sectors; keep A320ceos on the longest lines.
3. **Subordinate:** plan the schedule to the engines you have, with at least 2 spare aircraft. **What-if on the simulated data, not an achieved result:** OTP 2025 74.4% → 82.5%, at the cost of fewer seats sold.
4. **Elevate:** lease spare engines and A320ceos for summer (what the group did in 2026; H0-4 shows the effect).
5. **Repeat:** with zero groundings targeted for summer 2027, the next constraint is likely the aircraft turnaround.

## Real base

`real_anchors.csv` lists 17 real numbers (fleet, engine removals, groundings, off-wing time, engines secured, OTP), each with source URL and access date. The notebook compares simulated with real numbers and stops with an error if a gap is above 3.5 points: OTP Jun–Aug 2025 real 73% / simulated 75.2%; 2026 84% / 83.9%; Jan–Aug 2025 76% / 74.0%; 2026 81% / 82.1%; A320neos parked in Nov 2025: 13 / 12.

## Sources

- [Aerospace Global News, 13 Nov 2025](https://aerospaceglobalnews.com/news/air-astana-pratt-whitney-gtf-earnings-loss/): 14 removals in Q3 2025, engines moved to Air Astana, all 13 FlyArystan A320neos parked, $23.7 mln.
- [CAPA, 6 May 2026](https://centreforaviation.com/news/air-astana-group-reports-two-unscheduled-engine-removals-in-1q2026-1358011): up to 13 aircraft grounded at peak, ~18 months off-wing, backlog to 2028, 2 removals in Q1 2026.
- [CAPA, 2026](https://centreforaviation.com/news/air-astana-group-anticipates-zero-aircraft-groundings-in-summer-2027-1368761): 22 removals in FY2025, zero groundings targeted for summer 2027.
- [TravelExtra, 11 Aug 2026](https://www.travelextra.ie/air-astana-targets-zero-gtf-groundings-in-2027/): groundings −60% year on year, 11 engines secured in H1 2026, fleet 15 A320ceo + 13 A320neo.
- [KASE, 27 Mar 2024](https://kase.kz/en/information/news/show/1518061): compensation deal with Pratt & Whitney; 2 A320ceo leased for Q1 2025.
- [IATA, 24 Jun 2026](https://www.iata.org/en/pressroom/2026-releases/06-24-urgent-action-needed-to-ease-engine-mro-bottlenecks/): 648 GTF aircraft grounded worldwide at the peak.
- [DKnews, Sep 2026](https://dknews.kz/ru/biznes/404374-flyarystan-pokazal-luchshiy-letniy-rezultat-po): OTP figures used for calibration.

## Files

| File | What it is |
|---|---|
| `memo.pdf` | 1-page memo: problem, bottleneck, H1, H0, result, advice |
| `data_note.pdf` | sources with URLs, data dictionary, cleaning steps, bias check, limits |
| `data_raw.csv` | raw simulated export (17,417 rows, dirty on purpose) |
| `data_clean.csv` | final clean data (17,211 rows × 19 columns) |
| `data_dictionary.csv` | name, meaning, type, unit, range, missing code for every column |
| `analysis.ipynb` | cleaning + real-base check + process map + 5 hypothesis tests + what-if + charts (with outputs) |
| `clean_and_test.py` | same code as the notebook, as a script |
| `simulate_raw.py` | generates `data_raw.csv` (seed 2026) |
| `build_docs.py` | builds the PDFs and the dictionary |
| `real_anchors.csv` | real public numbers behind the simulation, with URLs and access dates |
| `results_summary.csv`, `fig_memo.png`, `process_map.png` | test table and charts |

## Reproduce

```bash
pip install pandas numpy scipy matplotlib reportlab
python simulate_raw.py      # -> data_raw.csv
python clean_and_test.py    # -> data_clean.csv, results_summary.csv, fig_memo.png, process_map.png
python build_docs.py        # -> data_dictionary.csv, data_note.pdf, memo.pdf
```

## Limits

The data is simulated on a real base. The engine queue and the "no spare aircraft" delay effect are part of the simulation, so the tests show the likely size of the effect, not proof for the real airline. The what-if is a rough estimate, not an achieved result. No personal data: all aircraft and event IDs are made up.

## Tools

Python (pandas, numpy, scipy, matplotlib, reportlab).
