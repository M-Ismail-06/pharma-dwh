-- 71_constellation_build.sql : Populate Enterprise Fact Constellation summaries unifying SDI, IER, and EET.

-- 1. Medicine 360 Monthly Constellation (Demand + Supply + Inventory)
CREATE OR REPLACE TABLE sum_ai_medicine_360_month AS
WITH med_dim AS (
  SELECT DISTINCT medicine_id,
         FIRST(generic_name) OVER (PARTITION BY medicine_id ORDER BY valid_from DESC) AS generic_name,
         FIRST(therapeutic_class) OVER (PARTITION BY medicine_id ORDER BY valid_from DESC) AS therapeutic_class,
         FIRST(is_cold_chain) OVER (PARTITION BY medicine_id ORDER BY valid_from DESC) AS is_cold_chain
  FROM dim_medicine
  WHERE medicine_key > 0
),
sales_m AS (
  SELECT d.year_month, m.medicine_id,
         SUM(f.quantity_sold_packs) AS pharmacy_packs_sold,
         SUM(f.net_sales_usd) AS pharmacy_net_sales_usd,
         SUM(f.gross_margin_usd) AS pharmacy_gross_margin_usd
  FROM fact_pharmacy_sales f
  JOIN dim_date d ON d.date_key = f.sales_date_key
  JOIN dim_medicine m ON m.medicine_key = f.medicine_key
  WHERE m.medicine_key > 0
  GROUP BY 1, 2
),
hosp_m AS (
  SELECT d.year_month, m.medicine_id,
         SUM(f.forecast_demand_packs) AS hospital_forecast_packs,
         SUM(f.consumed_quantity_packs) AS hospital_consumed_packs,
         SUM(f.unfulfilled_demand_packs) AS hospital_unfulfilled_packs
  FROM fact_hospital_demand f
  JOIN dim_date d ON d.date_key = f.demand_month_date_key
  JOIN dim_medicine m ON m.medicine_key = f.medicine_key
  WHERE m.medicine_key > 0
  GROUP BY 1, 2
),
prod_m AS (
  SELECT d.year_month, m.medicine_id,
         SUM(f.released_qty) AS released_production_packs
  FROM fact_batch_production f
  JOIN dim_date d ON d.date_key = f.order_date_key
  JOIN dim_medicine m ON m.medicine_key = f.medicine_key
  WHERE m.medicine_key > 0
  GROUP BY 1, 2
),
repl_m AS (
  SELECT d.year_month, m.medicine_id,
         SUM(f.received_qty) AS replenished_packs
  FROM fact_replenishment f
  JOIN dim_date d ON d.date_key = f.delivery_date_key
  JOIN dim_medicine m ON m.medicine_key = f.medicine_key
  WHERE m.medicine_key > 0
  GROUP BY 1, 2
),
inv_daily AS (
  SELECT d.year_month, f.snapshot_date_key, m.medicine_id,
         SUM(f.closing_qty) AS day_closing,
         SUM(CASE WHEN fl.stockout_flag THEN 1 ELSE 0 END) AS day_stockouts,
         SUM(CASE WHEN fl.near_expiry_flag THEN f.at_risk_value_usd ELSE 0.0 END) AS day_near_exp_usd
  FROM fact_inventory_snapshot f
  JOIN dim_date d ON d.date_key = f.snapshot_date_key
  JOIN dim_medicine m ON m.medicine_key = f.medicine_key
  JOIN dim_inventory_flags fl ON fl.flag_key = f.flag_key
  WHERE m.medicine_key > 0
  GROUP BY 1, 2, 3
),
inv_m AS (
  SELECT year_month, medicine_id,
         ROUND(AVG(day_closing), 1) AS avg_daily_closing_stock,
         SUM(day_stockouts) AS stockout_events,
         ROUND(MAX(day_near_exp_usd), 2) AS near_expiry_value_usd
  FROM inv_daily
  GROUP BY 1, 2
),
keys AS (
  SELECT year_month, medicine_id FROM sales_m
  UNION SELECT year_month, medicine_id FROM hosp_m
  UNION SELECT year_month, medicine_id FROM prod_m
  UNION SELECT year_month, medicine_id FROM repl_m
  UNION SELECT year_month, medicine_id FROM inv_m
)
SELECT
  k.year_month,
  k.medicine_id,
  COALESCE(md.generic_name, 'Unknown') AS generic_name,
  COALESCE(md.therapeutic_class, 'Unknown') AS therapeutic_class,
  COALESCE(md.is_cold_chain, FALSE) AS is_cold_chain,
  COALESCE(s.pharmacy_packs_sold, 0) AS pharmacy_packs_sold,
  ROUND(COALESCE(s.pharmacy_net_sales_usd, 0.0), 2) AS pharmacy_net_sales_usd,
  ROUND(COALESCE(s.pharmacy_gross_margin_usd, 0.0), 2) AS pharmacy_gross_margin_usd,
  COALESCE(h.hospital_forecast_packs, 0) AS hospital_forecast_packs,
  COALESCE(h.hospital_consumed_packs, 0) AS hospital_consumed_packs,
  COALESCE(h.hospital_unfulfilled_packs, 0) AS hospital_unfulfilled_packs,
  COALESCE(p.released_production_packs, 0) AS released_production_packs,
  COALESCE(r.replenished_packs, 0) AS replenished_packs,
  COALESCE(i.avg_daily_closing_stock, 0.0) AS avg_daily_closing_stock,
  COALESCE(i.stockout_events, 0) AS stockout_events,
  COALESCE(i.near_expiry_value_usd, 0.0) AS near_expiry_value_usd
FROM keys k
LEFT JOIN med_dim md ON md.medicine_id = k.medicine_id
LEFT JOIN sales_m s ON s.year_month = k.year_month AND s.medicine_id = k.medicine_id
LEFT JOIN hosp_m h ON h.year_month = k.year_month AND h.medicine_id = k.medicine_id
LEFT JOIN prod_m p ON p.year_month = k.year_month AND p.medicine_id = k.medicine_id
LEFT JOIN repl_m r ON r.year_month = k.year_month AND r.medicine_id = k.medicine_id
LEFT JOIN inv_m i ON i.year_month = k.year_month AND i.medicine_id = k.medicine_id;

-- 2. Warehouse 360 Monthly Constellation (Inventory + Inbound Replenishment + Outbound OTIF + IoT Cold Chain)
CREATE OR REPLACE TABLE sum_ai_warehouse_360_month AS
WITH inv_d AS (
  SELECT year_month, snapshot_date, warehouse_id,
         SUM(total_closing_qty) AS day_closing,
         MAX(warehouse_capacity_qty) AS wh_cap,
         SUM(stockout_events) AS stockouts,
         SUM(overstock_events) AS overstocks,
         SUM(near_expiry_value_usd) AS near_exp_usd
  FROM sum_ier_warehouse_daily
  GROUP BY 1, 2, 3
),
inv_m AS (
  SELECT year_month, warehouse_id,
         ROUND(AVG(day_closing), 1) AS avg_daily_closing_stock,
         MAX(wh_cap) AS warehouse_capacity_qty,
         SUM(stockouts) AS stockout_events,
         SUM(overstocks) AS overstock_events,
         ROUND(MAX(near_exp_usd), 2) AS near_expiry_value_usd
  FROM inv_d
  GROUP BY 1, 2
),
fefo_m AS (
  SELECT year_month, warehouse_id,
         ROUND(100.0 * SUM(fefo_compliant_snapshots) / NULLIF(SUM(total_snapshots), 0), 2) AS fefo_compliance_pct
  FROM sum_ier_fefo_warehouse
  GROUP BY 1, 2
),
inb_m AS (
  SELECT year_month, warehouse_id,
         SUM(shipment_lines) AS inbound_shipment_lines,
         ROUND(100.0 * SUM(otif_lines) / NULLIF(SUM(shipment_lines), 0), 2) AS inbound_otif_pct,
         ROUND(SUM(freight_cost_usd), 2) AS inbound_freight_usd
  FROM sum_ier_replenishment_month
  GROUP BY 1, 2
),
out_m AS (
  SELECT year_month, warehouse_id,
         SUM(deliveries) AS outbound_deliveries,
         ROUND(100.0 * SUM(otif_deliveries) / NULLIF(SUM(deliveries), 0), 2) AS outbound_otif_pct
  FROM sum_delivery_otif
  GROUP BY 1, 2
),
iot_m AS (
  SELECT d.year_month, w.warehouse_id,
         SUM(s.temp_breach_flag::INT) AS iot_breach_readings,
         ROUND(SUM(s.degrees_outside_range) * 3.0, 2) AS iot_degree_hours
  FROM fact_sensor_reading s
  JOIN dim_date d ON d.date_key = s.date_key
  JOIN dim_warehouse w ON w.warehouse_key = s.warehouse_key
  JOIN dim_reading_flags rf ON rf.flag_key = s.flag_key
  WHERE rf.reading_quality NOT ILIKE 'suspect%' AND w.warehouse_key > 0
  GROUP BY 1, 2
),
keys AS (
  SELECT year_month, warehouse_id FROM inv_m
  UNION SELECT year_month, warehouse_id FROM inb_m
  UNION SELECT year_month, warehouse_id FROM out_m
  UNION SELECT year_month, warehouse_id FROM iot_m
)
SELECT
  k.year_month,
  k.warehouse_id,
  COALESCE(w.warehouse_name, k.warehouse_id) AS warehouse_name,
  COALESCE(w.us_region, 'Unknown') AS us_region,
  COALESCE(i.avg_daily_closing_stock, 0.0) AS avg_daily_closing_stock,
  COALESCE(i.warehouse_capacity_qty, 0) AS warehouse_capacity_qty,
  COALESCE(i.stockout_events, 0) AS stockout_events,
  COALESCE(i.overstock_events, 0) AS overstock_events,
  COALESCE(i.near_expiry_value_usd, 0.0) AS near_expiry_value_usd,
  COALESCE(f.fefo_compliance_pct, 0.0) AS fefo_compliance_pct,
  COALESCE(ib.inbound_shipment_lines, 0) AS inbound_shipment_lines,
  COALESCE(ib.inbound_otif_pct, 0.0) AS inbound_otif_pct,
  COALESCE(ib.inbound_freight_usd, 0.0) AS inbound_freight_usd,
  COALESCE(ob.outbound_deliveries, 0) AS outbound_deliveries,
  COALESCE(ob.outbound_otif_pct, 0.0) AS outbound_otif_pct,
  COALESCE(t.iot_breach_readings, 0) AS iot_breach_readings,
  COALESCE(t.iot_degree_hours, 0.0) AS iot_degree_hours
FROM keys k
LEFT JOIN dim_warehouse w ON w.warehouse_id = k.warehouse_id
LEFT JOIN inv_m i ON i.year_month = k.year_month AND i.warehouse_id = k.warehouse_id
LEFT JOIN fefo_m f ON f.year_month = k.year_month AND f.warehouse_id = k.warehouse_id
LEFT JOIN inb_m ib ON ib.year_month = k.year_month AND ib.warehouse_id = k.warehouse_id
LEFT JOIN out_m ob ON ob.year_month = k.year_month AND ob.warehouse_id = k.warehouse_id
LEFT JOIN iot_m t ON t.year_month = k.year_month AND t.warehouse_id = k.warehouse_id;

-- 3. End-to-End Batch Lifecycle Constellation
CREATE OR REPLACE TABLE sum_ai_batch_lifecycle AS
WITH prod AS (
  SELECT b.production_batch_id,
         MAX(m.medicine_id) AS medicine_id,
         MAX(m.generic_name) AS generic_name,
         MAX(m.therapeutic_class) AS therapeutic_class,
         MAX(p.plant_id) AS plant_id,
         SUM(f.released_qty) AS released_qty,
         ROUND(SUM(f.total_cost_usd), 2) AS production_cost_usd
  FROM fact_batch_production f
  JOIN dim_batch b ON b.batch_key = f.batch_key
  JOIN dim_medicine m ON m.medicine_key = f.medicine_key
  JOIN dim_plant p ON p.plant_key = f.plant_key
  WHERE b.batch_key > 0
  GROUP BY 1
),
repl AS (
  SELECT b.production_batch_id,
         SUM(f.shipped_qty) AS shipped_to_wh_qty,
         ROUND(100.0 * SUM(f.otif_flag) / NULLIF(COUNT(*), 0), 2) AS replenishment_otif_pct
  FROM fact_replenishment f
  JOIN dim_batch b ON b.batch_key = f.batch_key
  WHERE b.batch_key > 0
  GROUP BY 1
),
wh_latest AS (
  SELECT b.production_batch_id,
         MAX(f.snapshot_date_key) AS max_dk,
         SUM(f.expired_qty) AS expired_wh_qty
  FROM fact_inventory_snapshot f
  JOIN dim_batch b ON b.batch_key = f.batch_key
  WHERE b.batch_key > 0
  GROUP BY 1
),
wh_closing AS (
  SELECT b.production_batch_id,
         SUM(f.closing_qty) AS latest_wh_closing_qty
  FROM fact_inventory_snapshot f
  JOIN dim_batch b ON b.batch_key = f.batch_key
  JOIN wh_latest wl ON wl.production_batch_id = b.production_batch_id AND wl.max_dk = f.snapshot_date_key
  GROUP BY 1
),
iot_b AS (
  SELECT production_batch_id,
         SUM(breach_readings) AS iot_breach_readings,
         ROUND(SUM(degree_hours), 2) AS iot_degree_hours
  FROM sum_batch_cold_chain_trace
  GROUP BY 1
),
sales_b AS (
  SELECT production_batch_id,
         SUM(quantity_sold_packs) AS pharmacy_packs_sold,
         ROUND(SUM(net_sales_usd), 2) AS pharmacy_net_sales_usd
  FROM fact_pharmacy_sales
  WHERE production_batch_id IS NOT NULL
  GROUP BY 1
)
SELECT
  p.production_batch_id,
  p.medicine_id,
  p.generic_name,
  p.therapeutic_class,
  p.plant_id,
  p.released_qty,
  p.production_cost_usd,
  COALESCE(r.shipped_to_wh_qty, 0) AS shipped_to_wh_qty,
  COALESCE(r.replenishment_otif_pct, 0.0) AS replenishment_otif_pct,
  COALESCE(wc.latest_wh_closing_qty, 0) AS latest_wh_closing_qty,
  COALESCE(wl.expired_wh_qty, 0) AS expired_wh_qty,
  COALESCE(i.iot_breach_readings, 0) AS iot_breach_readings,
  COALESCE(i.iot_degree_hours, 0.0) AS iot_degree_hours,
  COALESCE(s.pharmacy_packs_sold, 0) AS pharmacy_packs_sold,
  COALESCE(s.pharmacy_net_sales_usd, 0.0) AS pharmacy_net_sales_usd
FROM prod p
LEFT JOIN repl r ON r.production_batch_id = p.production_batch_id
LEFT JOIN wh_latest wl ON wl.production_batch_id = p.production_batch_id
LEFT JOIN wh_closing wc ON wc.production_batch_id = p.production_batch_id
LEFT JOIN iot_b i ON i.production_batch_id = p.production_batch_id
LEFT JOIN sales_b s ON s.production_batch_id = p.production_batch_id;
