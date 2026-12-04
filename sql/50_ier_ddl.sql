-- 50_ier_ddl.sql : Inventory, Expiry & Replenishment (IER) mart. Additive and safe to re-run.

CREATE SEQUENCE IF NOT EXISTS seq_warehouse_key START 1;
CREATE SEQUENCE IF NOT EXISTS seq_plant_key START 1;
CREATE SEQUENCE IF NOT EXISTS seq_carrier_key START 1;
CREATE SEQUENCE IF NOT EXISTS seq_batch_key START 1;
CREATE SEQUENCE IF NOT EXISTS seq_zone_key START 1;
CREATE SEQUENCE IF NOT EXISTS seq_inv_flags_key START 1;



-- ---------- Dimensions ----------
CREATE TABLE IF NOT EXISTS dim_warehouse (
  warehouse_key BIGINT PRIMARY KEY, warehouse_id VARCHAR NOT NULL UNIQUE, warehouse_gln VARCHAR,
  warehouse_name VARCHAR, city VARCHAR, state VARCHAR, us_region VARCHAR);

CREATE TABLE IF NOT EXISTS dim_plant (
  plant_key BIGINT PRIMARY KEY, plant_id VARCHAR NOT NULL UNIQUE, plant_gln VARCHAR, plant_name VARCHAR);

CREATE TABLE IF NOT EXISTS dim_carrier (
  carrier_key BIGINT PRIMARY KEY, carrier_id VARCHAR NOT NULL, carrier_name VARCHAR,
  transport_mode VARCHAR, UNIQUE (carrier_id, transport_mode));

CREATE TABLE IF NOT EXISTS dim_batch (
  batch_key BIGINT PRIMARY KEY, production_batch_id VARCHAR NOT NULL UNIQUE,
  manufacturing_order_id VARCHAR, medicine_id VARCHAR, expiry_date DATE,
  batch_status VARCHAR, quality_test_status VARCHAR);

CREATE TABLE IF NOT EXISTS dim_storage_zone (
  zone_key BIGINT PRIMARY KEY, storage_zone_id VARCHAR NOT NULL UNIQUE, warehouse_id VARCHAR,
  zone_type VARCHAR, storage_condition VARCHAR);

-- Junk dimension: low-cardinality flags and status combined into one table
CREATE TABLE IF NOT EXISTS dim_inventory_flags (
  flag_key BIGINT PRIMARY KEY, stockout_flag BOOLEAN, near_expiry_flag BOOLEAN,
  fefo_compliance_flag BOOLEAN, cycle_count_performed_flag BOOLEAN, inventory_status VARCHAR,
  UNIQUE (stockout_flag, near_expiry_flag, fefo_compliance_flag, cycle_count_performed_flag, inventory_status));

-- Static bucket dimension (rows are fixed, so no sequence)
CREATE TABLE IF NOT EXISTS dim_expiry_bucket (
  expiry_bucket_key INTEGER PRIMARY KEY, bucket_label VARCHAR, min_days INTEGER,
  max_days INTEGER, sort_order INTEGER);

-- Unknown members
INSERT OR IGNORE INTO dim_warehouse VALUES (-1, 'N/A', 'N/A', 'Unknown', 'Unknown', 'NA', 'Unknown');
INSERT OR IGNORE INTO dim_plant VALUES (-1, 'N/A', 'N/A', 'Unknown');
INSERT OR IGNORE INTO dim_carrier VALUES (-1, 'N/A', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO dim_batch VALUES (-1, 'N/A', 'N/A', 'N/A', NULL, 'Unknown', 'Unknown');
INSERT OR IGNORE INTO dim_storage_zone VALUES (-1, 'N/A', 'N/A', 'Unknown', 'Unknown');
INSERT OR IGNORE INTO dim_inventory_flags VALUES (-1, FALSE, FALSE, FALSE, FALSE, 'Unknown');
INSERT OR IGNORE INTO dim_expiry_bucket VALUES
  (1, 'Expired',    -100000, 0,      1),
  (2, '1-30 days',  1,       30,     2),
  (3, '31-60 days', 31,      60,     3),
  (4, '61-90 days', 61,      90,     4),
  (5, '90+ days',   91,      100000, 5),
  (-1, 'Unknown',   NULL,    NULL,   99);

-- ---------- Role-playing date views over dim_date ----------
CREATE OR REPLACE VIEW dim_snapshot_date   AS SELECT date_key AS snapshot_date_key,   full_date AS snapshot_date,   year AS snapshot_year,   month_number AS snapshot_month,   year_month AS snapshot_year_month,   quarter AS snapshot_quarter   FROM dim_date;
CREATE OR REPLACE VIEW dim_expiry_date     AS SELECT date_key AS expiry_date_key,     full_date AS expiry_date,     year AS expiry_year,     month_number AS expiry_month,     year_month AS expiry_year_month,     quarter AS expiry_quarter     FROM dim_date;
CREATE OR REPLACE VIEW dim_dispatch_date   AS SELECT date_key AS dispatch_date_key,   full_date AS dispatch_date,   year AS dispatch_year,   month_number AS dispatch_month,   year_month AS dispatch_year_month,   quarter AS dispatch_quarter   FROM dim_date;
CREATE OR REPLACE VIEW dim_promised_date   AS SELECT date_key AS promised_date_key,   full_date AS promised_date,   year AS promised_year,   month_number AS promised_month,   year_month AS promised_year_month,   quarter AS promised_quarter   FROM dim_date;
CREATE OR REPLACE VIEW dim_delivery_date   AS SELECT date_key AS delivery_date_key,   full_date AS delivery_date,   year AS delivery_year,   month_number AS delivery_month,   year_month AS delivery_year_month,   quarter AS delivery_quarter   FROM dim_date;
CREATE OR REPLACE VIEW dim_order_date      AS SELECT date_key AS order_date_key,      full_date AS order_date,      year AS order_year,      month_number AS order_month,      year_month AS order_year_month,      quarter AS order_quarter      FROM dim_date;
CREATE OR REPLACE VIEW dim_completion_date AS SELECT date_key AS completion_date_key, full_date AS completion_date, year AS completion_year, month_number AS completion_month, year_month AS completion_year_month, quarter AS completion_quarter FROM dim_date;
CREATE OR REPLACE VIEW dim_release_date    AS SELECT date_key AS release_date_key,    full_date AS release_date,    year AS release_year,    month_number AS release_month,    year_month AS release_year_month,    quarter AS release_quarter    FROM dim_date;

-- ---------- Facts ----------
-- Periodic snapshot. Grain = one warehouse lot on one day. NOT additive across time.
CREATE TABLE IF NOT EXISTS fact_inventory_snapshot (
  inventory_snapshot_id VARCHAR PRIMARY KEY,            -- degenerate dimension
  warehouse_lot_id VARCHAR,                             -- degenerate dimension
  snapshot_date_key INTEGER NOT NULL, expiry_date_key INTEGER NOT NULL,
  medicine_key BIGINT NOT NULL, warehouse_key BIGINT NOT NULL, batch_key BIGINT NOT NULL,
  zone_key BIGINT NOT NULL, flag_key BIGINT NOT NULL, expiry_bucket_key INTEGER NOT NULL,
  opening_qty INTEGER, received_qty INTEGER, transfer_in_qty INTEGER, shipped_qty INTEGER,
  transfer_out_qty INTEGER, damaged_qty INTEGER, expired_qty INTEGER, closing_qty INTEGER,
  available_qty INTEGER, days_to_expiry INTEGER, bin_capacity_qty INTEGER, warehouse_capacity_qty INTEGER,
  unit_cost_usd DOUBLE, at_risk_value_usd DOUBLE,       -- derived at load time
  batch_id VARCHAR, load_timestamp TIMESTAMP DEFAULT current_timestamp);  -- batch_id = ETL load id

-- Transaction fact. Grain = one shipment line.
CREATE TABLE IF NOT EXISTS fact_replenishment (
  shipment_id VARCHAR NOT NULL, line_no INTEGER NOT NULL,
  dispatch_date_key INTEGER NOT NULL, promised_date_key INTEGER NOT NULL, delivery_date_key INTEGER NOT NULL,
  medicine_key BIGINT NOT NULL, dest_warehouse_key BIGINT NOT NULL, plant_key BIGINT NOT NULL,
  carrier_key BIGINT NOT NULL, batch_key BIGINT NOT NULL,
  shipped_qty INTEGER, received_qty INTEGER, damaged_qty INTEGER, short_qty INTEGER,
  transit_hours DOUBLE, delay_days INTEGER, otif_flag INTEGER, freight_cost_usd DOUBLE,
  batch_id VARCHAR, load_timestamp TIMESTAMP DEFAULT current_timestamp,
  PRIMARY KEY (shipment_id, line_no));

-- Accumulating snapshot. Grain = one manufacturing order (order -> completion -> release).
CREATE TABLE IF NOT EXISTS fact_batch_production (
  manufacturing_order_id VARCHAR PRIMARY KEY,
  order_date_key INTEGER NOT NULL, completion_date_key INTEGER NOT NULL,
  release_date_key INTEGER NOT NULL, expiry_date_key INTEGER NOT NULL,
  medicine_key BIGINT NOT NULL, plant_key BIGINT NOT NULL, batch_key BIGINT NOT NULL,
  planned_qty INTEGER, actual_qty INTEGER, rejected_qty INTEGER, released_qty INTEGER,
  yield_pct DOUBLE, delay_days INTEGER, cost_per_released_pack_usd DOUBLE, total_cost_usd DOUBLE,
  batch_id VARCHAR, load_timestamp TIMESTAMP DEFAULT current_timestamp);