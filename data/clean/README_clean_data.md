# Cleaned data (one file per raw file)

| Raw file | Clean file |
|---|---|
| orders.csv (340,249 rows) | orders_clean_1_before_launch.xlsx (143,255) + orders_clean_2_since_launch.xlsx (173,726) = 316,981 delivered orders |
| customers.csv | customers.xlsx (no changes needed, 42,000 rows) |
| experiment_assignment.csv | experiment_assignment.xlsx (no changes needed, 42,000 rows) |
| riders.csv | riders.xlsx (no changes needed, 240 rows) |
| stores.csv | stores.xlsx (no changes needed, 28 rows) |
| cost_rider_by_hour.csv | cost_rider_by_hour.xlsx (no changes needed, 24 rows) |
| cost_sheet.json | cost_sheet.xlsx |
| questions.md | questions_and_answers.xlsx (the 12 questions with answers) |
| README.md | this file; cleaning steps are in cleaning_log.xlsx |

Orders cleaning: UTC timestamps converted to IST, duplicates removed (3,702), city names standardised to 4 cities, test orders removed (900), refund rows attached to the original order (column refund_amount), cancelled orders excluded.
