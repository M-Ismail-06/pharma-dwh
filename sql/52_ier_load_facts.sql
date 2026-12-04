-- 52_ier_load_facts.sql : Incremental load of IER fact tables.

-- 1. FactBatchProduction (Accumulating snapshot, grain = 1 manufacturing order)
INSERT INTO fact_batch_production (
  manufacturing_order_id, order_date_key, completion_date_key, release_date_key, expiry_date_key,
  medicine_key, plant_key, batch_key,
  planned_qty, actual_qty, rejected_qty, released_qty, yield_pct, delay_days,
  cost_per_released_pack_usd, total_cost_usd, batch_id)
WITH mfg AS (
  SELECT
    trim(manufacturingorderid) AS mo_id,
    TRY_CAST(left(trim(orderdate), 10) AS DATE) AS order_date,
    TRY_CAST(left(trim(actualcompletiondate), 10) AS DATE) AS comp_date,
    TRY_CAST(left(trim(batchreleasedate), 10) AS DATE) AS rel_date,
    TRY_CAST(left(trim(expirydate), 10) AS DATE) AS exp_date,
    trim(upper(medicineid)) AS medicine_id,
    trim(upper(plantid)) AS plant_id,
    trim(productionbatchid) AS prod_batch_id,
    CAST(plannedquantitypacks AS INTEGER) AS planned_qty,
    CAST(actualquantitypacks AS INTEGER) AS actual_qty,
    CAST(rejectedquantitypacks AS INTEGER) AS rejected_qty,
    CAST(releasedquantitypacks AS INTEGER) AS released_qty,
    CAST(yieldpct AS DOUBLE) AS yield_pct,
    CAST(delaydays AS INTEGER) AS delay_days,
    TRY_CAST(costperreleasedpackusd AS DOUBLE) AS cost_per_pack,
    CAST(totalmanufacturingcostusd AS DOUBLE) AS total_cost,
    batch_id
  FROM etl_raw_mfg r
  WHERE NOT EXISTS (SELECT 1 FROM fact_batch_production f WHERE f.manufacturing_order_id = trim(r.manufacturingorderid))
)
SELECT
  mfg.mo_id,
  COALESCE(CAST(strftime(mfg.order_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(CAST(strftime(mfg.comp_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(CAST(strftime(mfg.rel_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(CAST(strftime(mfg.exp_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(m.medicine_key, mf.medicine_key, -1),
  COALESCE(p.plant_key, -1),
  COALESCE(b.batch_key, -1),
  mfg.planned_qty, mfg.actual_qty, mfg.rejected_qty, mfg.released_qty,
  mfg.yield_pct, mfg.delay_days, mfg.cost_per_pack, mfg.total_cost, mfg.batch_id
FROM mfg
LEFT JOIN dim_medicine m ON m.medicine_id = mfg.medicine_id AND m.medicine_key > 0
      AND mfg.order_date >= m.valid_from AND mfg.order_date < m.valid_to
LEFT JOIN v_medicine_first mf ON mf.medicine_id = mfg.medicine_id
LEFT JOIN dim_plant p ON p.plant_id = mfg.plant_id
LEFT JOIN dim_batch b ON b.production_batch_id = mfg.prod_batch_id;

-- 2. FactReplenishment (Transaction fact, grain = 1 shipment line)
INSERT INTO fact_replenishment (
  shipment_id, line_no, dispatch_date_key, promised_date_key, delivery_date_key,
  medicine_key, dest_warehouse_key, plant_key, carrier_key, batch_key,
  shipped_qty, received_qty, damaged_qty, short_qty, transit_hours, delay_days, otif_flag,
  freight_cost_usd, batch_id)
WITH dlv AS (
  SELECT
    trim(shipmentid) AS shipment_id,
    CAST(shipmentlinenumber AS INTEGER) AS line_no,
    TRY_CAST(left(trim(dispatchdate), 10) AS DATE) AS dispatch_date,
    TRY_CAST(left(trim(promiseddeliverydate), 10) AS DATE) AS promised_date,
    TRY_CAST(left(trim(actualdeliverydate), 10) AS DATE) AS delivery_date,
    trim(upper(medicineid)) AS medicine_id,
    trim(upper(destinationwarehouseid)) AS warehouse_id,
    trim(upper(originplantid)) AS plant_id,
    trim(upper(carrierid)) AS carrier_id,
    trim(transportmode) AS transport_mode,
    trim(productionbatchid) AS prod_batch_id,
    CAST(shippedquantitypacks AS INTEGER) AS shipped_qty,
    CAST(receivedquantitypacks AS INTEGER) AS received_qty,
    CAST(damagedquantitypacks AS INTEGER) AS damaged_qty,
    CAST(shortquantitypacks AS INTEGER) AS short_qty,
    CAST(transithours AS DOUBLE) AS transit_hours,
    CASE WHEN trim(upper(otifflag)) = 'Y' THEN 1 ELSE 0 END AS otif_flag,
    CAST(freightcostusd AS DOUBLE) AS freight_cost_usd,
    batch_id
  FROM etl_raw_delivery r
  WHERE NOT EXISTS (
    SELECT 1 FROM fact_replenishment f
    WHERE f.shipment_id = trim(r.shipmentid) AND f.line_no = CAST(r.shipmentlinenumber AS INTEGER)
  )
)
SELECT
  dlv.shipment_id, dlv.line_no,
  COALESCE(CAST(strftime(dlv.dispatch_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(CAST(strftime(dlv.promised_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(CAST(strftime(dlv.delivery_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(m.medicine_key, mf.medicine_key, -1),
  COALESCE(w.warehouse_key, -1),
  COALESCE(p.plant_key, -1),
  COALESCE(c.carrier_key, -1),
  COALESCE(b.batch_key, -1),
  dlv.shipped_qty, dlv.received_qty, dlv.damaged_qty, dlv.short_qty,
  dlv.transit_hours,
  GREATEST(0, CAST(date_diff('day', dlv.promised_date, dlv.delivery_date) AS INTEGER)),
  dlv.otif_flag, dlv.freight_cost_usd, dlv.batch_id
FROM dlv
LEFT JOIN dim_medicine m ON m.medicine_id = dlv.medicine_id AND m.medicine_key > 0
      AND dlv.dispatch_date >= m.valid_from AND dlv.dispatch_date < m.valid_to
LEFT JOIN v_medicine_first mf ON mf.medicine_id = dlv.medicine_id
LEFT JOIN dim_warehouse w ON w.warehouse_id = dlv.warehouse_id
LEFT JOIN dim_plant p ON p.plant_id = dlv.plant_id
LEFT JOIN dim_carrier c ON c.carrier_id = dlv.carrier_id AND c.transport_mode = dlv.transport_mode
LEFT JOIN dim_batch b ON b.production_batch_id = dlv.prod_batch_id;

-- 3. FactInventorySnapshot (Periodic snapshot, grain = 1 warehouse lot on 1 day)
INSERT INTO fact_inventory_snapshot (
  inventory_snapshot_id, warehouse_lot_id, snapshot_date_key, expiry_date_key,
  medicine_key, warehouse_key, batch_key, zone_key, flag_key, expiry_bucket_key,
  opening_qty, received_qty, transfer_in_qty, shipped_qty, transfer_out_qty,
  damaged_qty, expired_qty, closing_qty, available_qty, days_to_expiry,
  bin_capacity_qty, warehouse_capacity_qty, unit_cost_usd, at_risk_value_usd, batch_id)
WITH wh AS (
  SELECT
    trim(inventorysnapshotid) AS snap_id,
    trim(warehouselotid) AS lot_id,
    TRY_CAST(left(trim(snapshotdate), 10) AS DATE) AS snap_date,
    TRY_CAST(left(trim(batchexpirydate), 10) AS DATE) AS exp_date,
    trim(upper(medicineid)) AS medicine_id,
    trim(upper(warehouseid)) AS warehouse_id,
    trim(productionbatchid) AS prod_batch_id,
    trim(storagezoneid) AS zone_id,
    (trim(upper(stockoutflag)) = 'Y') AS stockout_flag,
    (trim(upper(nearexpiryflag)) = 'Y') AS near_expiry_flag,
    (trim(upper(fefocomplianceflag)) = 'Y') AS fefo_flag,
    (trim(upper(cyclecountperformedflag)) = 'Y') AS cycle_flag,
    trim(inventorystatus) AS inv_status,
    CAST(openingquantitypacks AS INTEGER) AS opening_qty,
    CAST(receivedquantitypacks AS INTEGER) AS received_qty,
    CAST(transferinquantitypacks AS INTEGER) AS transfer_in_qty,
    CAST(shippedquantitypacks AS INTEGER) AS shipped_qty,
    CAST(transferoutquantitypacks AS INTEGER) AS transfer_out_qty,
    CAST(damagedquantitypacks AS INTEGER) AS damaged_qty,
    CAST(expiredquantitypacks AS INTEGER) AS expired_qty,
    CAST(closingquantitypacks AS INTEGER) AS closing_qty,
    CAST(availablequantitypacks AS INTEGER) AS available_qty,
    CAST(daystoexpiry AS INTEGER) AS days_to_expiry,
    CAST(allocatedbincapacitypacks AS INTEGER) AS bin_cap,
    CAST(warehousetotalcapacitypacks AS INTEGER) AS wh_cap,
    batch_id
  FROM etl_raw_warehouse r
  WHERE NOT EXISTS (SELECT 1 FROM fact_inventory_snapshot f WHERE f.inventory_snapshot_id = trim(r.inventorysnapshotid))
)
SELECT
  wh.snap_id, wh.lot_id,
  COALESCE(CAST(strftime(wh.snap_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(CAST(strftime(wh.exp_date, '%Y%m%d') AS INTEGER), -1),
  COALESCE(m.medicine_key, mf.medicine_key, -1),
  COALESCE(w.warehouse_key, -1),
  COALESCE(b.batch_key, -1),
  COALESCE(z.zone_key, -1),
  COALESCE(fl.flag_key, -1),
  COALESCE(eb.expiry_bucket_key, -1),
  wh.opening_qty, wh.received_qty, wh.transfer_in_qty, wh.shipped_qty, wh.transfer_out_qty,
  wh.damaged_qty, wh.expired_qty, wh.closing_qty, wh.available_qty, wh.days_to_expiry,
  wh.bin_cap, wh.wh_cap,
  CAST(COALESCE(m.unit_manufacturing_cost_usd, mf.unit_manufacturing_cost_usd, 0.0) AS DOUBLE) AS unit_cost,
  CAST(wh.closing_qty * COALESCE(m.unit_manufacturing_cost_usd, mf.unit_manufacturing_cost_usd, 0.0) AS DOUBLE) AS at_risk_val,
  wh.batch_id
FROM wh
LEFT JOIN dim_medicine m ON m.medicine_id = wh.medicine_id AND m.medicine_key > 0
      AND wh.snap_date >= m.valid_from AND wh.snap_date < m.valid_to
LEFT JOIN v_medicine_first mf ON mf.medicine_id = wh.medicine_id
LEFT JOIN dim_warehouse w ON w.warehouse_id = wh.warehouse_id
LEFT JOIN dim_batch b ON b.production_batch_id = wh.prod_batch_id
LEFT JOIN dim_storage_zone z ON z.storage_zone_id = wh.zone_id
LEFT JOIN dim_inventory_flags fl
       ON fl.stockout_flag = wh.stockout_flag
      AND fl.near_expiry_flag = wh.near_expiry_flag
      AND fl.fefo_compliance_flag = wh.fefo_flag
      AND fl.cycle_count_performed_flag = wh.cycle_flag
      AND fl.inventory_status = wh.inv_status
LEFT JOIN dim_expiry_bucket eb
       ON eb.expiry_bucket_key > 0
      AND wh.days_to_expiry BETWEEN eb.min_days AND eb.max_days;
