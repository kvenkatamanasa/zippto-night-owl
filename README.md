# Zippto Night Owl: are late-night orders making or losing money?

**Answer: on today's numbers, losing.** Night orders contribute **-₹21.5 per order** vs **+₹97.2 by day** (about -₹632k in 8 weeks). The cause is fixed store cost: break-even is ~47 orders per store-night, the average is 33. Free delivery lifted night orders per user by +14.9% overall, but the lift faded from +37% (week 1) to 0% (week 8) and cost ~₹263k of margin. There is no sign of a night habit or daytime halo. Recommendation: end free delivery, consolidate thin-city night stores, re-test (see `outputs/cfo_memo.pdf`).

## Deliverables
| Requirement | Where |
|---|---|
| M1 Data quality (issues, rows affected, fix, before/after) | `outputs/report_with_memo.pdf` (memo = p.1, report = pp.2-10), `outputs/report.pdf` §1, `outputs/cleaning_log.json`, `src/01_clean.py` |
| M2 Unit economics by hour band and city | `outputs/report.pdf` §2, `outputs/unit_econ_band_city.csv` |
| M3 12 questions with queries | table below, `outputs/answer_table.md`, `sql/01_answers.sql` |
| M4 Experiment readout | `outputs/report.pdf` §4, `outputs/experiment.json`, `src/03_experiment.py`, `src/03b_adjusted.py` |
| M5 Dashboard | Live: https://claude.ai/artifact/34uXoAJ8S4W7rpFveL4vs2 · source `outputs/dashboard/index.html`; Streamlit version `app/streamlit_app.py` |
| M6 CFO memo (1 page) | `outputs/cfo_memo.pdf` (also page 1 of `outputs/report_with_memo.pdf`) |
| M7 AI judgment | `outputs/report.pdf` §7, `AI_JUDGMENT.md` |
| Bonus: day spillover, 4-week forecast | `outputs/report.pdf` §8, `outputs/night_forecast_weeks9_12.csv` |

## The 12 answers
Night = 00:00-03:59 IST; since launch = on/after 28 Sep 2026 00:00 IST; cleaned delivered orders.

| # | Question | Answer |
|---|---|---|
| 1 | Delivered orders after cleaning (all 16 weeks) | 316,981 |
| 2 | Net GMV (GMV - refunds) by city since launch, ranked | 1. Bengaluru ₹32,123,771.74; 2. Mumbai ₹29,164,027.49; 3. Gurugram ₹17,017,372.66; 4. Hyderabad ₹16,815,852.52 |
| 3 | Share of orders since launch that are night orders (%) | 16.89% (29,343 of 173,726) |
| 4 | Average order value (GMV) night vs day since launch | Night ₹475.08 · Day ₹575.3 |
| 5 | On-time % (delivered_minutes <= promised_minutes) night vs day since launch | Night 80.31% · Day 66.58% |
| 6 | Contribution margin per order, night vs day since launch | Night ₹-21.52 · Day ₹97.17 per order |
| 7 | City with the most negative contribution margin per night order | Hyderabad (₹-52.14/night order; then Gurugram ₹-50.65, Mumbai ₹-9.41, Bengaluru ₹-1.77) |
| 8 | Night repeat rate: % of customers with >=1 night order since launch who placed >=2 | 85.72% (7,687 of 8,968) |
| 9 | Refund rate (refunded GMV / GMV) night vs day since launch | Night 2.72% · Day 1.81% |
| 10 | Duplicate rows removed (same order_id appearing again; refund rows included) - computed on RAW | 3,702 rows (3,579 order rows + 123 duplicated refund rows) |
| 11 | Raw rows with UTC timestamps (ISO 'Z' suffix = legacy_pos) | 102,224 (all legacy_pos rows, ISO 'Z') |
| 12 | Experiment: night orders per ASSIGNED user since launch, free_delivery vs control | Free delivery 0.7467 vs control 0.6501 night orders per assigned user → lift +14.85% (95% CI +10.0% to +19.7%) |

Each answer's SQL is in `outputs/answer_table.md`. All 12 were also recomputed from the raw files with separate pandas code and matched.

## Reproduce
```bash
pip install -r requirements.txt
# put the dataset files (orders.csv, customers.csv, ...) in data/raw/
python3 src/01_clean.py          # cleaning + log
python3 src/02_answers.py        # 12 SQL answers (DuckDB)
python3 src/03_experiment.py && python3 src/03b_adjusted.py
python3 src/04_unit_econ_bonus.py && python3 src/05_policy_scenarios.py
python3 src/06_figures.py && python3 src/08_dashboard_data.py && python3 src/07_report.py
streamlit run app/streamlit_app.py
```

## Key method choices
* De-duplicate on `order_id` (not whole-row): copies differ in city spelling and timestamp format. 3,702 rows removed (3,579 order + 123 refund rows).
* `legacy_pos` timestamps are UTC (102,224 rows); +5:30 applied. The app and legacy copies of the same order match to the second after conversion.
* Refunds are separate negative rows; joined to the original order, which keeps its hour and city.
* Margin = 22% x (GMV - discount) + delivery fee - rider(hour) - Rs7 packaging - Rs2,300 x all 16 night store-nights x 56 nights, including empty ones.
* Experiment: intent-to-treat on all 42,000 assigned users; user-clustered regression for the novelty trend; adjusted estimate as a check.
