-- 53_ier_build_summaries.sql : Pre-aggregated IER summary tables & ART indexes for sub-second BI & queries.

-- 1. Daily warehouse inventory & stockout/overstock monitoring (semi-additive: daily grain)
CREATE OR REPLACE TABLE sum_ier_warehouse_daily AS
SELECT
  d.full_date AS snapshot_date,
  d.year_month,
  w.warehouse_id,
  w.warehouse_name,
  w.us_region,
  z.storage_condition,
  COUNT(*) AS lot_snapshots,
  SUM(f.closing_qty) AS total_closing_qty,
  SUM(f.available_qty) AS total_available_qty,
  MAX(f.warehouse_capacity_qty) AS warehouse_capacity_qty,
  SUM(f.bin_capacity_qty) AS total_bin_capacity_qty,
  SUM(CASE WHEN fl.stockout_flag THEN 1 ELSE 0 END) AS stockout_events,
  SUM(CASE WHEN f.closing_qty > 0.85 * f.bin_capacity_qty THEN 1 ELSE 0 END) AS overstock_events,
  SUM(CASE WHEN fl.near_expiry_flag THEN f.closing_qty ELSE 0 END) AS near_expiry_qty,
  SUM(CASE WHEN fl.near_expiry_flag THEN f.at_risk_value_usd ELSE 0.0 END) AS near_expiry_value_usd,
  SUM(f.expired_qty) AS expired_qty,
  SUM(CASE WHEN fl.fefo_compliance_flag THEN 1 ELSE 0 END) AS fefo_compliant_events
FROM fact_inventory_snapshot f
JOIN dim_date d ON d.date_key = f.snapshot_date_key
JOIN dim_warehouse w ON w.warehouse_key = f.warehouse_key
JOIN dim_storage_zone z ON z.zone_key = f.zone_key
JOIN dim_inventory_flags fl ON fl.flag_key = f.flag_key
GROUP BY ALL;

-- 2. Expiry risk matrix (snapshot at end of each month + latest date flag)
CREATE OR REPLACE TABLE sum_ier_expiry_matrix AS
WITH month_end AS (
  SELECT d.year_month, MAX(f.snapshot_date_key) AS max_date_key
  FROM fact_inventory_snapshot f
  JOIN dim_date d ON d.date_key = f.snapshot_date_key
  GROUP BY d.year_month
),
overall_max AS (
  SELECT MAX(snapshot_date_key) AS latest_date_key FROM fact_inventory_snapshot
)
SELECT
  d.year_month,
  d.full_date AS snapshot_date,
  (f.snapshot_date_key = (SELECT latest_date_key FROM overall_max)) AS is_latest_snapshot,
  w.warehouse_id,
  w.warehouse_name,
  m.therapeutic_class,
  eb.expiry_bucket_key,
  eb.bucket_label,
  eb.sort_order,
  COUNT(*) AS lot_count,
  SUM(f.closing_qty) AS closing_qty,
  SUM(f.at_risk_value_usd) AS at_risk_value_usd,
  SUM(f.expired_qty) AS expired_qty
FROM fact_inventory_snapshot f
JOIN month_end me ON me.max_date_key = f.snapshot_date_key
JOIN dim_date d ON d.date_key = f.snapshot_date_key
JOIN dim_warehouse w ON w.warehouse_key = f.warehouse_key
JOIN dim_medicine m ON m.medicine_key = f.medicine_key
JOIN dim_expiry_bucket eb ON eb.expiry_bucket_key = f.expiry_bucket_key
GROUP BY ALL;

-- 3. FEFO compliance & inventory health per warehouse per month
CREATE OR REPLACE TABLE sum_ier_fefo_warehouse AS
SELECT
  d.year_month,
  w.warehouse_id,
  w.warehouse_name,
  w.us_region,
  z.storage_condition,
  COUNT(*) AS total_snapshots,
  SUM(CASE WHEN fl.fefo_compliance_flag THEN 1 ELSE 0 END) AS fefo_compliant_snapshots,
  ROUND(100.0 * SUM(CASE WHEN fl.fefo_compliance_flag THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS fefo_compliance_pct,
  SUM(CASE WHEN fl.stockout_flag THEN 1 ELSE 0 END) AS stockout_snapshots,
  SUM(CASE WHEN fl.near_expiry_flag THEN 1 ELSE 0 END) AS near_expiry_snapshots,
  SUM(f.shipped_qty) AS shipped_qty,
  SUM(f.damaged_qty) AS damaged_qty
FROM fact_inventory_snapshot f
JOIN dim_date d ON d.date_key = f.snapshot_date_key
JOIN dim_warehouse w ON w.warehouse_key = f.warehouse_key
JOIN dim_storage_zone z ON z.zone_key = f.zone_key
JOIN dim_inventory_flags fl ON fl.flag_key = f.flag_key
GROUP BY ALL;

-- 4. Replenishment & carrier OTIF monthly summary
CREATE OR REPLACE TABLE sum_ier_replenishment_month AS
SELECT
  d.year_month,
  w.warehouse_id,
  w.warehouse_name,
  p.plant_id,
  p.plant_name,
  c.carrier_id,
  c.carrier_name,
  c.transport_mode,
  COUNT(*) AS shipment_lines,
  SUM(f.shipped_qty) AS shipped_qty,
  SUM(f.received_qty) AS received_qty,
  SUM(f.damaged_qty) AS damaged_qty,
  SUM(f.short_qty) AS short_qty,
  SUM(f.otif_flag) AS otif_lines,
  AVG(f.transit_hours) AS avg_transit_hours,
  AVG(f.delay_days) AS avg_delay_days,
  SUM(f.freight_cost_usd) AS freight_cost_usd
FROM fact_replenishment f
JOIN dim_date d ON d.date_key = f.dispatch_date_key
JOIN dim_warehouse w ON w.warehouse_key = f.dest_warehouse_key
JOIN dim_plant p ON p.plant_key = f.plant_key
JOIN dim_carrier c ON c.carrier_key = f.carrier_key
GROUP BY ALL;

-- 5. Batch production monthly summary
CREATE OR REPLACE TABLE sum_ier_batch_production AS
SELECT
  d.year_month,
  p.plant_id,
  p.plant_name,
  m.therapeutic_class,
  COUNT(*) AS orders_count,
  SUM(f.planned_qty) AS planned_qty,
  SUM(f.actual_qty) AS actual_qty,
  SUM(f.rejected_qty) AS rejected_qty,
  SUM(f.released_qty) AS released_qty,
  AVG(f.yield_pct) AS avg_yield_pct,
  AVG(f.delay_days) AS avg_delay_days,
  SUM(f.total_cost_usd) AS total_cost_usd
FROM fact_batch_production f
JOIN dim_date d ON d.date_key = f.order_date_key
JOIN dim_plant p ON p.plant_key = f.plant_key
JOIN dim_medicine m ON m.medicine_key = f.medicine_key
GROUP BY ALL;

-- ART indexes for selective queries
DROP INDEX IF EXISTS ix_ier_snap_date;
CREATE INDEX ix_ier_snap_date ON fact_inventory_snapshot (snapshot_date_key);
DROP INDEX IF EXISTS ix_ier_snap_wh_bucket;
CREATE INDEX ix_ier_snap_wh_bucket ON fact_inventory_snapshot (warehouse_key, expiry_bucket_key);
DROP INDEX IF EXISTS ix_ier_repl_date;
CREATE INDEX ix_ier_repl_date ON fact_replenishment (dispatch_date_key);
