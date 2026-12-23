# Text for the submission form

**Repository:** https://github.com/<your-username>/zippto-night-owl

**Live dashboard link:** Streamlit Community Cloud URL (deploy steps in the chat; main file `app/streamlit_app.py`)

**Report link:** https://github.com/<your-username>/zippto-night-owl/blob/main/outputs/report_with_memo.pdf

**What you built, in 3 lines:**
Cleaned 340k raw order rows (UTC/IST mix, 3,702 duplicates, 13 city spellings, refund rows, test orders) to 316,981 delivered orders and answered the 12 questions in DuckDB SQL: night orders earn -Rs21.5 each vs +Rs97.2 by day, because Rs2,300 per store-night needs ~47 orders and the average is 33.
Read the free-delivery experiment (clean randomisation, +14.9% night orders per user, CIs, adjusted check): the lift fades from +37% in week 1 to 0% by week 8 and costs ~Rs263k of margin, with no habit or daytime halo; plus a day-spillover test and a 4-week forecast.
Built a filterable Streamlit dashboard (city, hour band, week, experiment group, city-to-store drill-down), a 1-page CFO memo (end free delivery, consolidate thin-city night stores, re-test) and an AI-judgment note listing four places the AI was wrong; next I'd test store consolidation as a live pilot.
