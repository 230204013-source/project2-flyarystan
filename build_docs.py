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
res = pd.read_csv("results_summary.csv")
ACCESSED = "13 Dec 2026"

# ---------------------------------------------------------------- dictionary
D = [
 ("flight_id", "Anonymous flight record ID", "categorical (ID)", "-", "FS000001-FS999999", "none"),
 ("flight_date", "Aircraft operating day", "date", "yyyy-mm-dd", "2026-01-01..2026-08-31", "none"),
 ("sched_dep_local", "Scheduled departure, local time", "datetime", "yyyy-mm-dd hh:mm", "same period (+ up to 03:00 next day)", "none"),
 ("month", "Month of flight_date", "numeric (int)", "month", "1-8", "none"),
 ("season", "winter (Dec-Feb) / spring (Mar-May) / summer (Jun-Aug)", "categorical", "-", "3 values", "none"),
 ("dep_hour", "Hour of scheduled departure", "numeric (int)", "hour", "0-23", "none"),
 ("time_of_day", "morning (<12) / afternoon (12-16) / evening (17+)", "categorical", "-", "3 values", "none"),
 ("aircraft_id", "Anonymous aircraft line (not a real tail number)", "categorical", "-", "AC01-AC08", "none"),
 ("rotation_leg", "Order of this flight in the aircraft's day", "numeric (int)", "count", "1-6", "none"),
 ("is_first_wave", "True if first flight of the day (no inbound aircraft)", "boolean", "-", "True/False", "none"),
 ("origin", "Departure airport, IATA", "categorical", "-", "ALA, NQZ, CIT, KGF, GUW, SCO, UKK, AKX, PWQ", "none"),
 ("destination", "Arrival airport, IATA", "categorical", "-", "same set", "none"),
 ("route", "origin-destination", "categorical", "-", "22 routes", "none"),
 ("block_time_sched_min", "Scheduled gate-to-gate time", "numeric", "minutes", "45-190", "none (zeros restored)"),
 ("sched_turn_min", "Scheduled ground time before this flight", "numeric", "minutes", "30-60", "blank = first wave (structural)"),
 ("turn_group", "tight_le35 / standard_gt35 / first_wave", "categorical", "-", "3 values", "none"),
 ("inbound_arr_delay_min", "Arrival delay of the same aircraft's previous flight", "numeric", "minutes", "-30..500", "blank = first wave (structural)"),
 ("inbound_late_15", "1 if inbound arrived >15 min late", "numeric (0/1)", "-", "0, 1", "blank = first wave"),
 ("pax_booked", "Booked passengers", "numeric", "passengers", "1-188 (seen 61-188)", "blank = unknown / impossible in raw"),
 ("load_factor", "pax_booked / 188 seats", "numeric", "share", "0-1", "blank if pax_booked blank"),
 ("primary_cause", "Cause of delay that started at this flight", "categorical", "-", "none, technical, ground_handling, weather, crew, atc_airport", "none"),
 ("primary_delay_min", "Minutes of delay that started at this flight", "numeric", "minutes", ">= 0", "none"),
 ("reactionary_delay_min", "Minutes inherited from the late inbound aircraft (IATA codes 91-96 logic)", "numeric", "minutes", ">= 0", "none"),
 ("dep_delay_min", "Actual minus scheduled departure (negative = early)", "numeric", "minutes", "-5..500", "none"),
 ("arr_delay_min", "Actual minus scheduled arrival", "numeric", "minutes", "-30..500", "blank = lost in export (1.6%)"),
 ("on_time_15", "TARGET: 1 if dep_delay_min <= 15 (industry OTP rule)", "numeric (0/1)", "-", "0, 1", "none"),
]
dd = pd.DataFrame(D, columns=["column", "meaning", "type", "unit", "allowed_range", "missing_value_code"])
assert list(dd["column"]) == list(clean.columns), "dictionary must match data_clean.csv"
dd.to_csv("data_dictionary.csv", index=False)

# ---------------------------------------------------------------- styles
H1 = ParagraphStyle("h1", fontName="DVB", fontSize=13, leading=16, spaceAfter=4)
H2 = ParagraphStyle("h2", fontName="DVB", fontSize=9.5, leading=12, spaceBefore=3, spaceAfter=1, textColor=colors.HexColor("#1f3b57"))
B = ParagraphStyle("b", fontName="DV", fontSize=7.3, leading=9.0)
S = ParagraphStyle("s", fontName="DV", fontSize=5.8, leading=6.8)
SB = ParagraphStyle("sb", parent=S, fontName="DVB")


def tbl(data, widths, style=S, head=SB):
    rows = [[Paragraph(str(c), head if i == 0 else style) for c in r] for i, r in enumerate(data)]
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b8c2cc")),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf2")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    return t


SOURCES = [
 ("Bizmedia.kz, 10 Sep 2026", "FlyArystan summer OTP 84% (Jun-Aug 2026) vs 73% a year earlier", "https://bizmedia.kz/2026-09-10-kazahstanu-est-chem-gorditsya-flyarystan-prevzoshel-srednij-pokazatel-punktualnosti-evropejskih-aviakompanij/"),
 ("DKnews.kz, Sep 2026", "OTP Jan-Aug 2026 = 81% vs 76% in Jan-Aug 2025 (calibration target)", "https://dknews.kz/en/articles-in-english/404376-flyarystan-posts-its-best-summer-on-time-performance"),
 ("Kapital.kz (Civil Aviation Committee)", "Fine 1,000 MRP (3.69 mln tenge): no hotel/transfer after Almaty-Astana delay", "https://kapital.kz/gosudarstvo/128470/flyarystan-vyplatit-shtraf-v-razmere-3-6-mln-tenge.html"),
 ("BES.media, 24 Jul 2024", "Fine 3.6 mln tenge after 11 July Almaty-Karaganda delay", "https://bes.media/news/flyarystan-i-scat-oshtrafovali-na-36-mln-tenge-za-nenadlezhashee-okazanie-uslug-pri-zaderzhke-reysa-bfdf8c/"),
 ("BES.media, 19 Dec 2025", "FlyArystan names delay causes: turnaround (harder with short intervals), crew duty limits, ground handling, technical checks, weather", "https://bes.media/amp/chto-polozheno-passazhiram-v-sluchae-zaderzhki-reysa-rasskazali-vo-flyarystan/"),
 ("Caravan.kz, 2026", "Complaint: flight moved 18+ h, missed connection", "https://www.caravan.kz/news/oni-rasschityvajut-chto-vy-ustanete-zhdat-kazahstanka-rasskazala-kak-dobilas-vozvrata-ot-flyarystan-no-ostalnym-tak-ne-povezlo/"),
 ("EUROCONTROL CODA Digest 2024", "Reactionary (knock-on) delay = 46% of delay minutes, largest cause (analog calibration)", "https://www.eurocontrol.int/archive_download/all/node/15406"),
 ("EUROCONTROL Data Snapshot #59", "Prioritising first rotations reduced reactionary delay in 2025 (supports the advice)", "https://www.eurocontrol.int/publication/eurocontrol-data-snapshot-59-better-first-wave-performance"),
]

# ---------------------------------------------------------------- data note
doc = SimpleDocTemplate("data_note.pdf", pagesize=A4, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=6 * mm, bottomMargin=5 * mm)
st = [Paragraph("Data note: FlyArystan flight log (simulated on a real base), Jan-Aug 2026", H1)]
st.append(Paragraph(f"<b>Files:</b> data_raw.csv ({sum(1 for _ in open('data_raw.csv')) - 1:,} rows, 16 cols) &rarr; data_clean.csv ({len(clean):,} rows, {clean.shape[1]} cols). "
                    "Generated by simulate_raw.py (numpy seed 2026); cleaned by analysis.ipynb (same code as clean_and_test.py). Re-running both gives identical files. "
                    "Real numbers with URL and access date: real_anchors.csv (11 rows); the notebook checks simulated vs real (all gaps &le; 3.5 pp). A/B pilot of the fix: simulate_ab.py &rarr; data_ab_pilot.csv (seed 2027). "
                    f"All sources accessed {ACCESSED}.", B))
st.append(Paragraph("1. Where the data comes from", H2))
st.append(Paragraph("FlyArystan does not publish flight-level delay data, so the log is <b>simulated</b> and calibrated to public numbers. "
                    "<b>Real numbers taken:</b> OTP Jan-Aug 2026 = 81% (simulated: 81.7%); summer OTP 84% (simulated: 83.8%); reactionary share of delay minutes &asymp; 46% "
                    "(EUROCONTROL 2024; simulated: 49.5%); delay causes listed by FlyArystan; real domestic routes from Almaty (ALA) and Astana (NQZ) with public block times; A320neo 188 seats. "
                    "<b>Generated:</b> 8 aircraft lines, 4-6 flights a day from 06:00-07:30; scheduled turns 30-60 min (52% at 30-35 min, as low-cost carriers plan); "
                    "needed ground time = 25 + 0.08&times;(pax&minus;155)&#8314; + N(0, 4) min; primary delays per cause with seasonal probabilities, Gamma size; knock-on = how late the aircraft is ready. Parameters: simulate_raw.py.", B))
st.append(Paragraph("2. Sources", H2))
st.append(tbl([("Source", "What was taken", "URL")] + SOURCES, [34 * mm, 66 * mm, 90 * mm]))
st.append(Paragraph("3. Data dictionary (data_clean.csv; also data_dictionary.csv)", H2))
st.append(tbl([tuple(dd.columns)] + [tuple(r) for r in dd.values], [31 * mm, 62 * mm, 19 * mm, 19 * mm, 34 * mm, 25 * mm]))
st.append(Paragraph("4. Raw &rarr; clean (12 steps, details printed in the notebook)", H2))
st.append(Paragraph("159 exact duplicate rows removed &middot; 2,656 dd.mm.yyyy dates parsed (54 flights after midnight keep the operating day) &middot; 850+850 airport codes trimmed/upper-cased &middot; "
                    "cause labels in Russian/English/upper case unified to 6 values &middot; 350 delays written as '1:05' or '23 мин' converted to minutes &middot; "
                    "pax_booked: 317 missing codes ('', 'н/д', 'NA') and 25 impossible values (0, &minus;1, 250, 999 &gt; 188 seats) set to blank, rows kept because the tests do not need pax &middot; "
                    "12 arr_delay = &minus;999 sentinels set to blank &middot; 10 block times = 0 restored from the route schedule &middot; 1,944 first-wave blanks in turn/inbound columns are structural, kept with a flag &middot; "
                    "49 delays &gt; 180 min (0.5%) kept as real aircraft-on-ground events, tests repeated with Mann-Whitney.", B))
st.append(Paragraph("5. What is missing, bias check, what it must not be used for", H2))
st.append(Paragraph("Missing: international routes, cancellations, real tail numbers, crew rosters, airport slot data, a 2025 flight-level baseline. "
                    "<b>Bias:</b> the data covers Jan-Aug 2026 and 8 domestic aircraft lines only. Winter months are worse than summer, so the period mix moves the averages. "
                    "Most importantly, <b>the simulation itself contains a knock-on mechanism</b>, so the tests give the likely size of the effect, "
                    "not proof for the real airline (it depends on my assumed turn times). Cancelled flights are missing, so the worst days look better than they were (results biased toward smaller delays). "
                    "Real IATA delay codes (91-96 vs 0-89) from FlyArystan or from the airports would confirm or reject the finding.", B))
st.append(Paragraph("<b>Must not be used</b> for statements about real individual flights, crews or dates; not as official FlyArystan statistics; not for passenger compensation claims; not to rank airports or ground handlers. "
                    "No personal data: no names, phones, IIN or addresses; aircraft and flight IDs are invented.", B))
doc.build(st)

# ---------------------------------------------------------------- memo
r = {row.hypothesis.split()[0]: row for row in res.itertuples()}
doc = SimpleDocTemplate("memo.pdf", pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=10 * mm)
M = ParagraphStyle("m", fontName="DV", fontSize=8.8, leading=11.6)
ML = ParagraphStyle("ml", fontName="DVB", fontSize=8.8, leading=11.6, textColor=colors.HexColor("#1f3b57"))
st = [Paragraph("FlyArystan: late planes make the next flight late. The turnaround is the bottleneck.", H1),
      Paragraph("Data Analytics, Project 2, Task 2 &middot; 10,626 simulated flights, Jan-Aug 2026, calibrated to public OTP and EUROCONTROL data &middot; code and data in this repo", S),
      Spacer(1, 4)]
six = [
 ("Problem", "FlyArystan OTP was 73% in summer 2025 and 81% in Jan-Aug 2026: about 1 flight in 5 leaves more than 15 minutes late. Delays bring regulator fines (1,000 MRP, about 3.7 mln tenge, for poor passenger care) and complaints."),
 ("Bottleneck", "The ground turnaround between two flights of the same aircraft. Half of all delay minutes (52%) are not created on the flight itself but inherited from the late inbound aircraft. The average delay grows from 4.8 min on the 1st flight of the day to 18.6 min on the 6th."),
 ("H1", "A late inbound aircraft cannot be turned in a tight scheduled buffer (&le; 35 min), so the delay passes to the next flight."),
 ("H0", "(1) On-time share is the same after a late and after an on-time inbound; (2) mean departure delay is the same for tight (&le; 35 min) and standard (&gt; 35 min) turns; (3) mean delay is the same for the 1st flight and flights 4-6; (4) competing reason: ground-handling delays are equally common on full (&ge; 90%) and other flights."),
 ("Result", f"(1) H0 rejected: {r['H0-1'].groups} on time, p &lt; 0.001 (chi-square). (2) H0 rejected: {r['H0-2'].groups}, p = {r['H0-2'].p_value} (Welch), small on average, but after a late inbound only 20% of tight turns leave on time vs 43% of standard turns. "
            f"(3) H0 rejected: {r['H0-3'].groups}, p &lt; 0.001. (4) H0 not rejected: {r['H0-4'].groups}, p = {r['H0-4'].p_value}, so full planes are not the cause."),
 ("Advice", "Goldratt step 2 (exploit, no new money): add 10 min to tight turns only from the 3rd rotation on, where knock-on delay is biggest, and protect the first wave (06:00-08:00 departures on time). "
            "Direct effect alone: OTP 81.7% &rarr; 82.9%, before second-round savings. <b>Prove it with an A/B pilot</b> (Sep-Nov, aircraft-days split at random; H0: same OTP in A and B): "
            "in the simulated pilot, flights 3-6 went from 75% to 81% on time, p &lt; 0.001, so 3 months on 8 aircraft is enough to see the effect. "
            "Step 3: ground teams work to the rotation, with a 'hot turn' team for late inbounds. Step 4 (invest) only if not enough: a spare aircraft at ALA in summer."),
]
t = Table([[Paragraph(a, ML), Paragraph(b, M)] for a, b in six], colWidths=[25 * mm, 155 * mm])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#d5dbe1")),
                       ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
st += [t, Spacer(1, 5), Image("fig_memo.png", width=180 * mm, height=180 * mm * 3.6 / 10), Spacer(1, 3)]
st.append(Paragraph("Limits: simulated data on a real base (see data_note.pdf); the knock-on mechanism is part of the simulation, so the result shows the likely size of the effect, not proof for the real airline. "
                    "Hypotheses were written before the tests; all 5 are reported. alpha = 0.05. First step for FlyArystan: check with real IATA delay codes 91-96.", S))
st.append(Paragraph("Sources: Bizmedia 10.09.2026 and DKnews (OTP); Kapital.kz and BES.media 24.07.2024 (fines); BES.media 19.12.2025 (FlyArystan on delay causes); Caravan.kz (complaint); EUROCONTROL CODA Digest 2024 and Data Snapshot #59. Full links in data_note.pdf.", S))
doc.build(st)
print("built data_note.pdf, memo.pdf, data_dictionary.csv")
