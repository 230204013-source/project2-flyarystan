"""build_docs.py - writes data_dictionary.csv, data_note.pdf and memo.pdf from the clean data and test results."""
import pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

pdfmetrics.registerFont(TTFont("DV", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))

clean = pd.read_csv("data_clean.csv")
raw_rows = sum(1 for _ in open("data_raw.csv")) - 1
res = pd.read_csv("results_summary.csv")
r = {row.hypothesis.split()[0]: row for row in res.itertuples()}
ACCESSED = "14 Dec 2026"
n_events = clean.loc[clean.engine_event_id.notna(), "engine_event_id"].nunique()

# ---------------------------------------------------------------- dictionary
D = [
 ("date", "Calendar day", "date", "yyyy-mm-dd", "2025-01-01..2026-09-30", "none"),
 ("year", "Year of date", "numeric (int)", "year", "2025-2026", "none"),
 ("month", "Month of date", "numeric (int)", "month", "1-12", "none"),
 ("season", "winter (Dec-Feb) / shoulder / summer (Jun-Aug)", "categorical", "-", "3 values", "none"),
 ("week_start", "Monday of the week (unit for H0-2)", "date", "yyyy-mm-dd", "same period", "none"),
 ("aircraft_id", "Anonymous aircraft (not a real registration)", "categorical", "-", "NEO01-13, CEO01-15", "none"),
 ("aircraft_type", "Airbus model", "categorical", "-", "A320neo, A320ceo", "none"),
 ("engine_type", "Engine family", "categorical", "-", "PW1100G (GTF), CFM56", "none"),
 ("status", "What the aircraft did that day", "categorical", "-", "in_service, aog_engine, engine_change, aog_other, maintenance", "none"),
 ("available", "TARGET: 1 if in service (could fly)", "numeric (0/1)", "-", "0, 1", "none"),
 ("grounded_engine", "1 if grounded for an engine (waiting or changing)", "numeric (0/1)", "-", "0, 1", "none"),
 ("engine_event_id", "ID of the engine removal event", "categorical (ID)", "-", f"E001-E0{n_events}", "blank = no engine event (structural)"),
 ("spare_available_at_removal", "Was a spare engine free when the engine came off?", "categorical", "-", "yes, no", "blank = no engine event (structural)"),
 ("spare_engines_in_pool", "Serviceable spare engines that day (one pool)", "numeric", "engines", "0-4", "none (-999 restored)"),
 ("sectors_planned", "Flight sectors planned for this aircraft that day", "numeric", "sectors", "0-6", "none (impossible values rebuilt)"),
 ("sectors_flown", "Sectors flown", "numeric", "sectors", "0-6", "none"),
 ("sectors_cancelled", "Planned sectors not flown (no aircraft)", "numeric", "sectors", "0-6", "none"),
 ("sectors_on_time", "Sectors departing <= 15 min late (industry OTP rule)", "numeric", "sectors", "0-6, <= flown", "none"),
 ("avg_dep_delay_min", "Average departure delay of flown sectors", "numeric", "minutes", "-5..180", "blank = nothing flown (structural) or lost (2.0% of flying days)"),
]
dd = pd.DataFrame(D, columns=["column", "meaning", "type", "unit", "allowed_range", "missing_value_code"])
assert list(dd["column"]) == list(clean.columns), "dictionary must match data_clean.csv"
dd.to_csv("data_dictionary.csv", index=False)

# ---------------------------------------------------------------- styles
H1 = ParagraphStyle("h1", fontName="DVB", fontSize=13, leading=16, spaceAfter=4)
H2 = ParagraphStyle("h2", fontName="DVB", fontSize=9.5, leading=12, spaceBefore=3, spaceAfter=1, textColor=colors.HexColor("#1f3b57"))
B = ParagraphStyle("b", fontName="DV", fontSize=7.3, leading=9.0)
S = ParagraphStyle("s", fontName="DV", fontSize=5.9, leading=6.9)
SB = ParagraphStyle("sb", parent=S, fontName="DVB")


def tbl(data, widths):
    rows = [[Paragraph(str(c), SB if i == 0 else S) for c in row] for i, row in enumerate(data)]
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b8c2cc")),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf2")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    return t


SOURCES = [
 ("Aerospace Global News, 13 Nov 2025", "Q3 2025: 14 unplanned GTF removals; engines moved to Air Astana A321neos; all 13 FlyArystan A320neos parked; leased-in A320ceos; EBITDA cost $23.7 mln", "https://aerospaceglobalnews.com/news/air-astana-pratt-whitney-gtf-earnings-loss/"),
 ("CAPA, 6 May 2026", "Up to 13 group aircraft grounded at peak (Q3 2025); ~18 months off-wing; shop backlog to 2028; 2 removals in Q1 2026", "https://centreforaviation.com/news/air-astana-group-reports-two-unscheduled-engine-removals-in-1q2026-1358011"),
 ("CAPA, 2026", "22 unscheduled removals in FY2025; zero groundings targeted for summer 2027", "https://centreforaviation.com/news/air-astana-group-anticipates-zero-aircraft-groundings-in-summer-2027-1368761"),
 ("TravelExtra, 11 Aug 2026", "Groundings ~60% lower y/y; 11 more engines secured in H1 2026; FlyArystan fleet 15 A320ceo + 13 A320neo", "https://www.travelextra.ie/air-astana-targets-zero-gtf-groundings-in-2027/"),
 ("KASE, 27 Mar 2024", "Air Astana compensation deal with Pratt & Whitney; FlyArystan leases 2 A320ceo for Q1 2025", "https://kase.kz/en/information/news/show/1518061"),
 ("IATA, 24 Jun 2026", "648 GTF aircraft grounded worldwide at the peak (Mar 2025), 28% of the GTF fleet: industry-wide engine bottleneck", "https://www.iata.org/en/pressroom/2026-releases/06-24-urgent-action-needed-to-ease-engine-mro-bottlenecks/"),
 ("DKnews.kz, Sep 2026", "FlyArystan OTP: Jun-Aug 73% (2025) -> 84% (2026); Jan-Aug 76% -> 81% (calibration target)", "https://dknews.kz/ru/biznes/404374-flyarystan-pokazal-luchshiy-letniy-rezultat-po"),
]

# ---------------------------------------------------------------- data note
doc = SimpleDocTemplate("data_note.pdf", pagesize=A4, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=7 * mm, bottomMargin=6 * mm)
st = [Paragraph("Data note: FlyArystan aircraft-day log (simulated on a real base), Jan 2025 - Sep 2026", H1)]
st.append(Paragraph(f"<b>Files:</b> data_raw.csv ({raw_rows:,} rows, 13 cols) &rarr; data_clean.csv ({len(clean):,} rows, {clean.shape[1]} cols), one row = one aircraft on one day. "
                    "Generated by simulate_raw.py (numpy seed 2026); cleaned by analysis.ipynb (same code as clean_and_test.py); re-running gives identical files. "
                    f"Real numbers with URL and access date: real_anchors.csv (17 rows). All sources accessed {ACCESSED}.", B))
st.append(Paragraph("1. Where the data comes from", H2))
st.append(Paragraph("FlyArystan does not publish aircraft-level data, so the log is <b>simulated</b> and calibrated to public numbers. "
                    "<b>Real numbers taken:</b> fleet 13 A320neo (PW1100G GTF) + 15 A320ceo, 2 ceos leased in Q1 2025; GTF removals rising in Q3 2025 and all 13 A320neos parked by 13 Nov 2025 (simulated: 12); "
                    "~18 months off-wing; 2 removals in Q1 2026 and more engines in H1 2026; OTP Jun-Aug 73% &rarr; 84% (simulated 75.2% &rarr; 83.9%), Jan-Aug 76% &rarr; 81% (simulated 74.0% &rarr; 82.1%). "
                    "<b>Generated:</b> daily chance of an engine removal per flying A320neo (0.4% early 2025, 1.2% Jun-Nov 2025, 0.12% Q1 2026, 0.7% later); serviceable engines arriving as a Poisson process "
                    "(0.01/day in 2025, 0.075/day H1 2026, 0.04/day later); a removal with a free spare = 3-6 day engine change, otherwise the aircraft waits in a first-in-first-out queue; "
                    "random technical faults (0.35%/day, 1-3 days) and heavy checks; planned lines per day by season, cut to the expected fleet from Sep 2025; "
                    "on-time chance lower when the fleet has &le; 1 spare aircraft. Parameters: simulate_raw.py.", B))
st.append(Paragraph("2. Sources (all found by me; none of them is cited in the brief)", H2))
st.append(tbl([("Source", "What was taken", "URL")] + SOURCES, [33 * mm, 72 * mm, 85 * mm]))
st.append(Paragraph("3. Data dictionary (data_clean.csv; also data_dictionary.csv)", H2))
st.append(tbl([tuple(dd.columns)] + [tuple(x) for x in dd.values], [33 * mm, 58 * mm, 19 * mm, 16 * mm, 38 * mm, 26 * mm]))
st.append(Paragraph("4. Raw &rarr; clean (11 steps, details printed in the notebook)", H2))
st.append(Paragraph("206 duplicate rows removed (check: one row per aircraft per day) &middot; 4,302 dd.mm.yyyy dates parsed &middot; 1,032 aircraft IDs trimmed/upper-cased &middot; "
                    "aircraft type 'A320-200N/-200' unified to A320neo/ceo (check: every neo has GTF engines) &middot; status in Russian/English/upper case unified to 5 values &middot; "
                    "20 impossible sectors_planned (&minus;1, 99) rebuilt as flown + cancelled &middot; 15 spare-pool sentinels &minus;999 restored from the same day &middot; "
                    "150 delays with 'мин' converted; 247 delay values lost on flying days set to blank (not used in tests) &middot; engine-event blanks on non-engine days are structural &middot; "
                    "outliers: no delay above 180 min; engine events up to ~300 days kept (real: ~18 months off-wing).", B))
st.append(Paragraph("5. What is missing, bias check, what it must not be used for", H2))
st.append(Paragraph("Missing: Air Astana mainline aircraft (they got the engines first), wet leases, route-level data, passengers, real engine serial numbers. "
                    "<b>Bias:</b> only Jan 2025 - Sep 2026; this covers the worst of the crisis and the recovery, so averages over the period overstate the normal effect. "
                    "4 engine events are still open on 30 Sep 2026 and 2 started before the data, so the waiting times of the 'no spare' group are <b>underestimated</b> (bias toward a smaller effect). "
                    "Most importantly, <b>the simulation contains the engine queue and the 'no spare aircraft' delay penalty</b>, so the tests show that the data is consistent with the engine bottleneck and give its likely size, "
                    "not proof for the real airline. Days of one aircraft and neighbouring weeks are dependent, so tests use aircraft, weeks (Newey-West) or engine events as units. "
                    "<b>Must not be used</b> for claims about real aircraft, dates or engines, as official FlyArystan or Air Astana statistics, or to judge Pratt &amp; Whitney. No personal data; all IDs are invented.", B))
doc.build(st)

# ---------------------------------------------------------------- memo
doc = SimpleDocTemplate("memo.pdf", pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=10 * mm)
M = ParagraphStyle("m", fontName="DV", fontSize=8.6, leading=11.2)
ML = ParagraphStyle("ml", fontName="DVB", fontSize=8.6, leading=11.2, textColor=colors.HexColor("#1f3b57"))
st = [Paragraph("FlyArystan: A320neos waiting for engines as a potential bottleneck behind 2025 delays", H1),
      Paragraph(f"Data Analytics, Project 2, Task 2 &middot; {len(clean):,} simulated aircraft-days (28 aircraft, Jan 2025 - Sep 2026), calibrated to public fleet, engine and OTP data (not internal company data) &middot; code and data in this repo", S),
      Spacer(1, 4)]
six = [
 ("Problem", "FlyArystan OTP was 73% in summer 2025 vs 84% in summer 2026 (public figures). In Q3 2025 Air Astana Group had 14 unplanned Pratt &amp; Whitney GTF engine removals; working engines went to Air Astana's A321neos and "
             "all 13 FlyArystan A320neos were parked by November 2025 (Aerospace Global News). Cost to the group: about $23.7 mln EBITDA in one quarter."),
 ("Bottleneck", "The analysis identifies the <b>supply of serviceable GTF engines</b> as a potential bottleneck (own finding, not in the brief). Engines spend ~18 months off-wing; "
                "an A320neo that loses an engine flies again only when a spare is free. Fewer flying aircraft leave no spare aircraft in the schedule, so faults turn into cancellations and delays."),
 ("H1", "Without a free spare engine, a grounded A320neo waits for months, and the network loses its spare aircraft, so OTP falls."),
 ("H0", "(1) A320neo and A320ceo aircraft are available on the same share of days; (2) weekly OTP is the same in weeks with &le; 1 spare aircraft and other weeks (after season); "
        "(3) days on the ground are the same with and without a free spare engine; (4) before/after: each A320neo's Jun-Sep engine-grounded share is the same in 2025 and 2026; "
        "(5) competing reason: A320ceo availability is the same in 2025 and 2026 (no general maintenance improvement)."),
 ("Result", "Units: aircraft, weeks (Newey-West) or engine events, never single aircraft-days. "
            f"(1) H0 rejected: {r['H0-1'].groups}, p &lt; 0.001. (2) H0 rejected: {r['H0-2'].groups.replace('<', '&lt;')}, p &lt; 0.001; cancelled sectors 14.3% vs 0%. "
            f"(3) H0 rejected: {r['H0-3'].groups}, p &lt; 0.001. (4) H0 rejected: {r['H0-4'].groups}, all 13 aircraft improved, p &lt; 0.001. "
            f"(5) H0 not rejected: {r['H0-5'].groups}, p = {r['H0-5'].p_value}: the recovery came from engines, not from better maintenance overall."),
 ("Advice", "Goldratt: <b>exploit</b> (no new money): put every serviceable engine on the aircraft that flies the most sectors, keep A320ceos on the longest lines. "
            "<b>Subordinate</b>: plan the schedule to the engines you have, with at least 2 spare aircraft; rough what-if on the simulated data: OTP 2025 74.4% &rarr; 82.5%, at the cost of fewer seats sold. "
            "<b>Elevate</b>: lease spare engines and A320ceos for summer (as in 2026). <b>Repeat</b>: with zero groundings targeted for 2027, the next constraint is likely the aircraft turnaround."),
]
t = Table([[Paragraph(a, ML), Paragraph(b, M)] for a, b in six], colWidths=[25 * mm, 155 * mm])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#d5dbe1")),
                       ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
st += [t, Spacer(1, 5), Image("fig_memo.png", width=180 * mm, height=180 * mm * 3.6 / 10), Spacer(1, 3)]
st.append(Paragraph("Limits: simulated data on a real base (see data_note.pdf); the engine queue is part of the simulation, so the results show the likely size of the effect, not proof for the real airline, and do not show that engines are the only cause of delays. "
                    "The what-if is a rough estimate, not an achieved result. Hypotheses were written before the tests; all 5 are reported; alpha = 0.05.", S))
st.append(Paragraph("Sources: Aerospace Global News 13.11.2025; CAPA 06.05.2026; TravelExtra 11.08.2026; KASE 27.03.2024; IATA 24.06.2026; DKnews 09.2026 (OTP). Full links in data_note.pdf.", S))
doc.build(st)
print("built data_note.pdf, memo.pdf, data_dictionary.csv")
