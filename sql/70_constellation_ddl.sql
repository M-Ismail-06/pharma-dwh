-- 70_constellation_ddl.sql : Phase 4 (All Integrated / AI) Enterprise Fact Constellation tables.

CREATE TABLE IF NOT EXISTS ai_pipeline_sla_log (
  run_id VARCHAR PRIMARY KEY,
  dag_id VARCHAR,
  run_ts TIMESTAMP DEFAULT current_timestamp,
  duration_seconds DOUBLE,
  sla_target_seconds DOUBLE,
  sla_status VARCHAR,
  sdi_rows BIGINT,
  ier_rows BIGINT,
  eet_rows BIGINT,
  constellation_rows BIGINT,
  notes VARCHAR
);

CREATE TABLE IF NOT EXISTS sum_ai_medicine_360_month (
  year_month VARCHAR,
  medicine_id VARCHAR,
  generic_name VARCHAR,
  therapeutic_class VARCHAR,
  is_cold_chain BOOLEAN,
  pharmacy_packs_sold BIGINT,
  pharmacy_net_sales_usd DOUBLE,
  pharmacy_gross_margin_usd DOUBLE,
  hospital_forecast_packs BIGINT,
  hospital_consumed_packs BIGINT,
  hospital_unfulfilled_packs BIGINT,
  released_production_packs BIGINT,
  replenished_packs BIGINT,
  avg_daily_closing_stock DOUBLE,
  stockout_events BIGINT,
  near_expiry_value_usd DOUBLE,
  PRIMARY KEY (year_month, medicine_id)
);

CREATE TABLE IF NOT EXISTS sum_ai_warehouse_360_month (
  year_month VARCHAR,
  warehouse_id VARCHAR,
  warehouse_name VARCHAR,
  us_region VARCHAR,
  avg_daily_closing_stock DOUBLE,
  warehouse_capacity_qty BIGINT,
  stockout_events BIGINT,
  overstock_events BIGINT,
  near_expiry_value_usd DOUBLE,
  fefo_compliance_pct DOUBLE,
  inbound_shipment_lines BIGINT,
  inbound_otif_pct DOUBLE,
  inbound_freight_usd DOUBLE,
  outbound_deliveries BIGINT,
  outbound_otif_pct DOUBLE,
  iot_breach_readings BIGINT,
  iot_degree_hours DOUBLE,
  PRIMARY KEY (year_month, warehouse_id)
);

CREATE TABLE IF NOT EXISTS sum_ai_batch_lifecycle (
  production_batch_id VARCHAR PRIMARY KEY,
  medicine_id VARCHAR,
  generic_name VARCHAR,
  therapeutic_class VARCHAR,
  plant_id VARCHAR,
  released_qty BIGINT,
  production_cost_usd DOUBLE,
  shipped_to_wh_qty BIGINT,
  replenishment_otif_pct DOUBLE,
  latest_wh_closing_qty BIGINT,
  expired_wh_qty BIGINT,
  iot_breach_readings BIGINT,
  iot_degree_hours DOUBLE,
  pharmacy_packs_sold BIGINT,
  pharmacy_net_sales_usd DOUBLE
);
