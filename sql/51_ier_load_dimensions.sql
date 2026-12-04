-- 51_ier_load_dimensions.sql : Load/upsert IER dimensions from etl_raw_mfg, etl_raw_delivery, etl_raw_warehouse.

-- Ensure dim_date covers 2022-2030
INSERT INTO dim_date (date_key, full_date, day_of_month, day_name, day_of_week, week_of_year,
                      month_number, month_name, year_month, quarter, year, is_weekend)
SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER), CAST(d AS DATE), day(d), dayname(d), isodow(d),
       weekofyear(d), month(d), monthname(d), strftime(d, '%Y-%m'), quarter(d), year(d), isodow(d) >= 6
FROM generate_series(TIMESTAMP '2022-01-01', TIMESTAMP '2030-12-31', INTERVAL 1 DAY) AS t(d)
WHERE CAST(strftime(d, '%Y%m%d') AS INTEGER) NOT IN (SELECT date_key FROM dim_date);

-- DimWarehouse (Type 1)
CREATE OR REPLACE TABLE etl_wh_agg AS
SELECT warehouse_id,
       max(warehouse_gln) AS warehouse_gln,
       max(warehouse_name) AS warehouse_name,
       max(city) AS city,
       max(state) AS state
FROM (
  SELECT trim(upper(destinationwarehouseid)) AS warehouse_id,
         trim(destinationwarehousegln) AS warehouse_gln,
         trim(destinationwarehousename) AS warehouse_name,
         trim(destinationcity) AS city,
         trim(destinationstate) AS state
  FROM etl_raw_delivery
  UNION ALL
  SELECT trim(upper(warehouseid)) AS warehouse_id,
         trim(warehousegln) AS warehouse_gln,
         trim(warehousename) AS warehouse_name,
         NULL AS city,
         NULL AS state
  FROM etl_raw_warehouse
) x
WHERE warehouse_id IS NOT NULL AND warehouse_id <> ''
GROUP BY 1;

INSERT INTO dim_warehouse (warehouse_key, warehouse_id, warehouse_gln, warehouse_name, city, state, us_region)
SELECT nextval('seq_warehouse_key'), a.warehouse_id, a.warehouse_gln, a.warehouse_name,
       COALESCE(a.city, 'Unknown'), COALESCE(a.state, 'NA'), COALESCE(r.us_region, 'Unknown')
FROM etl_wh_agg a
LEFT JOIN ref_state_region r ON r.state = a.state
WHERE NOT EXISTS (SELECT 1 FROM dim_warehouse d WHERE d.warehouse_id = a.warehouse_id);

UPDATE dim_warehouse AS d
SET warehouse_gln = COALESCE(a.warehouse_gln, d.warehouse_gln),
    warehouse_name = COALESCE(a.warehouse_name, d.warehouse_name),
    city = COALESCE(a.city, d.city),
    state = COALESCE(a.state, d.state),
    us_region = COALESCE(r.us_region, d.us_region)
FROM etl_wh_agg AS a
LEFT JOIN ref_state_region r ON r.state = a.state
WHERE d.warehouse_id = a.warehouse_id
  AND (d.warehouse_name IS DISTINCT FROM COALESCE(a.warehouse_name, d.warehouse_name)
       OR d.city IS DISTINCT FROM COALESCE(a.city, d.city));

-- DimPlant (Type 1)
CREATE OR REPLACE TABLE etl_plant_agg AS
SELECT plant_id, max(plant_gln) AS plant_gln, max(plant_name) AS plant_name
FROM (
  SELECT trim(upper(originplantid)) AS plant_id, trim(originplantgln) AS plant_gln, trim(originplantname) AS plant_name
  FROM etl_raw_delivery
  UNION ALL
  SELECT trim(upper(plantid)) AS plant_id, NULL AS plant_gln, NULL AS plant_name
  FROM etl_raw_mfg
) x
WHERE plant_id IS NOT NULL AND plant_id <> ''
GROUP BY 1;

INSERT INTO dim_plant (plant_key, plant_id, plant_gln, plant_name)
SELECT nextval('seq_plant_key'), a.plant_id, COALESCE(a.plant_gln, 'N/A'), COALESCE(a.plant_name, a.plant_id)
FROM etl_plant_agg a
WHERE NOT EXISTS (SELECT 1 FROM dim_plant d WHERE d.plant_id = a.plant_id);

UPDATE dim_plant AS d
SET plant_gln = COALESCE(a.plant_gln, d.plant_gln),
    plant_name = COALESCE(a.plant_name, d.plant_name)
FROM etl_plant_agg AS a
WHERE d.plant_id = a.plant_id
  AND (d.plant_name IS DISTINCT FROM COALESCE(a.plant_name, d.plant_name));

-- DimCarrier (Type 1)
CREATE OR REPLACE TABLE etl_carrier_agg AS
SELECT trim(upper(carrierid)) AS carrier_id,
       trim(transportmode) AS transport_mode,
       max(trim(carriername)) AS carrier_name
FROM etl_raw_delivery
WHERE carrierid IS NOT NULL AND trim(carrierid) <> ''
GROUP BY 1, 2;

INSERT INTO dim_carrier (carrier_key, carrier_id, carrier_name, transport_mode)
SELECT nextval('seq_carrier_key'), a.carrier_id, a.carrier_name, a.transport_mode
FROM etl_carrier_agg a
WHERE NOT EXISTS (SELECT 1 FROM dim_carrier d WHERE d.carrier_id = a.carrier_id AND d.transport_mode = a.transport_mode);

-- DimBatch (Type 1)
CREATE OR REPLACE TABLE etl_batch_agg AS
SELECT production_batch_id,
       max(manufacturing_order_id) AS manufacturing_order_id,
       max(medicine_id) AS medicine_id,
       max(expiry_date) AS expiry_date,
       max(batch_status) AS batch_status,
       max(quality_test_status) AS quality_test_status
FROM (
  SELECT trim(productionbatchid) AS production_batch_id,
         trim(manufacturingorderid) AS manufacturing_order_id,
         trim(upper(medicineid)) AS medicine_id,
         TRY_CAST(left(trim(expirydate), 10) AS DATE) AS expiry_date,
         trim(batchstatus) AS batch_status,
         trim(qualityteststatus) AS quality_test_status
  FROM etl_raw_mfg
  UNION ALL
  SELECT trim(productionbatchid) AS production_batch_id,
         NULL AS manufacturing_order_id,
         trim(upper(medicineid)) AS medicine_id,
         TRY_CAST(left(trim(batchexpirydate), 10) AS DATE) AS expiry_date,
         NULL AS batch_status,
         NULL AS quality_test_status
  FROM etl_raw_warehouse
) x
WHERE production_batch_id IS NOT NULL AND production_batch_id <> ''
GROUP BY 1;

INSERT INTO dim_batch (batch_key, production_batch_id, manufacturing_order_id, medicine_id, expiry_date, batch_status, quality_test_status)
SELECT nextval('seq_batch_key'), a.production_batch_id,
       COALESCE(a.manufacturing_order_id, 'N/A'), a.medicine_id, a.expiry_date,
       COALESCE(a.batch_status, 'Unknown'), COALESCE(a.quality_test_status, 'Unknown')
FROM etl_batch_agg a
WHERE NOT EXISTS (SELECT 1 FROM dim_batch d WHERE d.production_batch_id = a.production_batch_id);

UPDATE dim_batch AS d
SET manufacturing_order_id = COALESCE(a.manufacturing_order_id, d.manufacturing_order_id),
    batch_status = COALESCE(a.batch_status, d.batch_status),
    quality_test_status = COALESCE(a.quality_test_status, d.quality_test_status)
FROM etl_batch_agg AS a
WHERE d.production_batch_id = a.production_batch_id
  AND (d.batch_status IS DISTINCT FROM COALESCE(a.batch_status, d.batch_status)
       OR d.quality_test_status IS DISTINCT FROM COALESCE(a.quality_test_status, d.quality_test_status));

-- DimStorageZone (Type 1)
INSERT INTO dim_storage_zone (zone_key, storage_zone_id, warehouse_id, zone_type, storage_condition)
SELECT nextval('seq_zone_key'), z.zone_id, z.warehouse_id,
       CASE WHEN z.zone_id LIKE '%COLD%' OR z.storage_condition = '2-8 C' THEN 'Cold Chain' ELSE 'Ambient' END,
       z.storage_condition
FROM (
  SELECT DISTINCT trim(storagezoneid) AS zone_id,
         trim(upper(warehouseid)) AS warehouse_id,
         trim(storagecondition) AS storage_condition
  FROM etl_raw_warehouse
  WHERE storagezoneid IS NOT NULL AND trim(storagezoneid) <> ''
) z
WHERE NOT EXISTS (SELECT 1 FROM dim_storage_zone d WHERE d.storage_zone_id = z.zone_id);

-- DimInventoryFlags (Junk dimension)
INSERT INTO dim_inventory_flags (flag_key, stockout_flag, near_expiry_flag, fefo_compliance_flag, cycle_count_performed_flag, inventory_status)
SELECT nextval('seq_inv_flags_key'), f.stockout_flag, f.near_expiry_flag, f.fefo_flag, f.cycle_flag, f.inv_status
FROM (
  SELECT DISTINCT
         (trim(upper(stockoutflag)) = 'Y') AS stockout_flag,
         (trim(upper(nearexpiryflag)) = 'Y') AS near_expiry_flag,
         (trim(upper(fefocomplianceflag)) = 'Y') AS fefo_flag,
         (trim(upper(cyclecountperformedflag)) = 'Y') AS cycle_flag,
         trim(inventorystatus) AS inv_status
  FROM etl_raw_warehouse
) f
WHERE NOT EXISTS (
  SELECT 1 FROM dim_inventory_flags d
  WHERE d.stockout_flag = f.stockout_flag
    AND d.near_expiry_flag = f.near_expiry_flag
    AND d.fefo_compliance_flag = f.fefo_flag
    AND d.cycle_count_performed_flag = f.cycle_flag
    AND d.inventory_status = f.inv_status
);
