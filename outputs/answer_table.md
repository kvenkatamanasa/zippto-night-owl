# Answer table: the 12 business questions

All answers on cleaned, delivered orders; night = 00:00-03:59 IST; since launch = on/after 2026-09-28 00:00 IST. Queries are DuckDB SQL (`sql/00_setup.sql` creates the views; `sql/01_answers.sql` has all 12). Reproduce: `python3 src/02_answers.py`.

## Q1. Delivered orders after cleaning (all 16 weeks)

**Answer: 316,981**

```sql
SELECT count(*) AS delivered_orders FROM orders;
```

## Q2. Net GMV (GMV - refunds) by city since launch, ranked

**Answer: 1. Bengaluru ₹32,123,771.74; 2. Mumbai ₹29,164,027.49; 3. Gurugram ₹17,017,372.66; 4. Hyderabad ₹16,815,852.52**

```sql
SELECT rank() OVER (ORDER BY sum(gmv - refund_amt) DESC) AS rnk, city,
       round(sum(gmv),2) AS gmv, round(sum(refund_amt),2) AS refunds, round(sum(gmv - refund_amt),2) AS net_gmv
FROM post GROUP BY city ORDER BY net_gmv DESC;
```

## Q3. Share of orders since launch that are night orders (%)

**Answer: 16.89% (29,343 of 173,726)**

```sql
SELECT round(100.0 * avg(is_night::INT), 2) AS night_share_pct, sum(is_night::INT) AS night_orders, count(*) AS all_orders FROM post;
```

## Q4. Average order value (GMV) night vs day since launch

**Answer: Night ₹475.08 · Day ₹575.3**

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS band, count(*) AS orders, round(avg(gmv),2) AS aov
FROM post GROUP BY is_night ORDER BY is_night DESC;
```

## Q5. On-time % (delivered_minutes <= promised_minutes) night vs day since launch

**Answer: Night 80.31% · Day 66.58%**

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS band, count(*) AS orders,
       round(100.0 * avg(on_time::INT),2) AS on_time_pct
FROM post GROUP BY is_night ORDER BY is_night DESC;
```

## Q6. Contribution margin per order, night vs day since launch

**Answer: Night ₹-21.52 · Day ₹97.17 per order**

```sql
-- net_revenue = 22% x (GMV - discount) + delivery_fee ; CM = net_revenue - rider(hour) - packaging(7) - night store cost
-- night store cost = ALL night-enabled store-nights (16 stores x 56 nights x Rs2300) spread over night orders
WITH agg AS (
  SELECT is_night, count(*) AS orders, sum(net_revenue) AS rev, sum(rider_cost) AS rider, sum(packaging_cost) AS pack
  FROM post GROUP BY is_night),
fixed AS (SELECT sum(store_cost) AS store_cost FROM night_store_cost_city)
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS band, orders,
       round(rev/orders,2) AS net_rev_per_order, round(rider/orders,2) AS rider_per_order, round(pack/orders,2) AS pack_per_order,
       round(CASE WHEN is_night THEN store_cost/orders ELSE 0 END,2) AS store_per_order,
       round((rev - rider - pack - CASE WHEN is_night THEN store_cost ELSE 0 END)/orders,2) AS cm_per_order
FROM agg, fixed ORDER BY is_night DESC;
```

## Q7. City with the most negative contribution margin per night order

**Answer: Hyderabad (₹-52.14/night order; then Gurugram ₹-50.65, Mumbai ₹-9.41, Bengaluru ₹-1.77)**

```sql
SELECT n.city, n.orders, round((n.rev - n.rider - n.pack - c.store_cost)/n.orders,2) AS cm_per_night_order,
       round(c.store_cost/n.orders,2) AS store_cost_per_order
FROM (SELECT city, count(*) AS orders, sum(net_revenue) AS rev, sum(rider_cost) AS rider, sum(packaging_cost) AS pack
      FROM post WHERE is_night GROUP BY city) n
JOIN night_store_cost_city c USING (city) ORDER BY cm_per_night_order;
```

## Q8. Night repeat rate: % of customers with >=1 night order since launch who placed >=2

**Answer: 85.72% (7,687 of 8,968)**

```sql
WITH c AS (SELECT customer_id, count(*) AS n FROM post WHERE is_night GROUP BY customer_id)
SELECT count(*) AS night_customers, sum((n>=2)::INT) AS repeaters, round(100.0*avg((n>=2)::INT),2) AS night_repeat_pct FROM c;
```

## Q9. Refund rate (refunded GMV / GMV) night vs day since launch

**Answer: Night 2.72% · Day 1.81%**

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS band, round(sum(refund_amt),2) AS refunded_gmv, round(sum(gmv),2) AS gmv,
       round(100.0*sum(refund_amt)/sum(gmv),2) AS refund_rate_pct
FROM post GROUP BY is_night ORDER BY is_night DESC;
```

## Q10. Duplicate rows removed (same order_id appearing again; refund rows included) - computed on RAW

**Answer: 3,702 rows (3,579 order rows + 123 duplicated refund rows)**

```sql
WITH r AS (SELECT order_id, row_number() OVER (PARTITION BY order_id ORDER BY source_system) AS rn FROM raw_orders)
SELECT count(*) FILTER (WHERE rn>1) AS duplicate_rows_removed,
       count(*) FILTER (WHERE rn>1 AND NOT order_id LIKE '%-R') AS order_rows,
       count(*) FILTER (WHERE rn>1 AND order_id LIKE '%-R') AS refund_rows FROM r;
```

## Q11. Raw rows with UTC timestamps (ISO 'Z' suffix = legacy_pos)

**Answer: 102,224 (all legacy_pos rows, ISO 'Z')**

```sql
SELECT count(*) AS utc_rows, count(*) FILTER (WHERE source_system='legacy_pos') AS legacy_pos_rows FROM raw_orders WHERE created_at LIKE '%Z';
```

## Q12. Experiment: night orders per ASSIGNED user since launch, free_delivery vs control

**Answer: Free delivery 0.7467 vs control 0.6501 night orders per assigned user → lift +14.85% (95% CI +10.0% to +19.7%)**

```sql
WITH g AS (SELECT experiment_group, count(*) AS users FROM exp GROUP BY 1),
     n AS (SELECT experiment_group, count(*) AS night_orders FROM post WHERE is_night GROUP BY 1)
SELECT g.experiment_group, g.users, n.night_orders, round(n.night_orders::DOUBLE/g.users,4) AS night_orders_per_user,
       round(100.0*((SELECT n.night_orders::DOUBLE/g.users FROM n JOIN g USING(experiment_group) WHERE experiment_group='free_delivery')
                    /(SELECT n.night_orders::DOUBLE/g.users FROM n JOIN g USING(experiment_group) WHERE experiment_group='control') - 1),2) AS lift_pct_free_vs_control
FROM g JOIN n USING (experiment_group) ORDER BY experiment_group DESC;
```
