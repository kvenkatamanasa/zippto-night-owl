-- Views over the cleaned data (produced by src/01_clean.py). DuckDB dialect.
CREATE OR REPLACE VIEW orders AS SELECT * FROM read_parquet('data/clean/orders_clean.parquet');
CREATE OR REPLACE VIEW stores AS SELECT * FROM read_csv_auto('data/raw/stores.csv');
CREATE OR REPLACE VIEW exp    AS SELECT * FROM read_csv_auto('data/raw/experiment_assignment.csv');
CREATE OR REPLACE VIEW raw_orders AS SELECT * FROM read_csv('data/raw/orders.csv', all_varchar=true);

-- since-launch cohort (28 Sep 2026 00:00 IST) and fixed night-store cost parameters
CREATE OR REPLACE VIEW post AS SELECT * FROM orders WHERE created_ist >= TIMESTAMP '2026-09-28 00:00:00';

CREATE OR REPLACE VIEW params AS
SELECT 2300.0 AS store_night_cost,
       (SELECT count(*) FROM stores WHERE night_enabled) AS night_stores,
       date_diff('day', DATE '2026-09-28', (SELECT max(order_date) FROM orders)::DATE) + 1 AS nights;

-- fixed night store cost per city for ALL store-nights since launch (incl. store-nights with zero orders)
CREATE OR REPLACE VIEW night_store_cost_city AS
SELECT s.city, count(*) AS night_stores, count(*) * p.nights * p.store_night_cost AS store_cost
FROM stores s, params p WHERE s.night_enabled GROUP BY s.city, p.nights, p.store_night_cost;
