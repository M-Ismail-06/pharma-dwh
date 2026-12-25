from datetime import datetime

import duckdb
import psycopg2

from config import DB, DUCKDB_PATH

DDL = """
CREATE TABLE IF NOT EXISTS storage_metrics (
  metric_id SERIAL PRIMARY KEY, captured_at TIMESTAMP, layer TEXT, table_name TEXT, domain TEXT,
  row_count BIGINT, size_mb NUMERIC(12,2), min_date DATE, max_date DATE, size_basis TEXT);
CREATE OR REPLACE VIEW v_storage_latest AS
  SELECT * FROM storage_metrics WHERE captured_at = (SELECT max(captured_at) FROM storage_metrics);
"""

PG_TABLES = {   # table: (domain, date column or None, date_fn)
    "stg_master_data": ("Master data", "effectivefromdate", "safe_date"),
    "stg_pharmacy_sales": ("Pharmacy sales", "salesdate", "safe_date"),
    "stg_hospital_demand": ("Hospital demand", "demandmonth", "safe_date"),
    "stg_manufacturing": ("Manufacturing (IER)", "orderdate", "safe_iso_date"),
    "stg_manufacturer_delivery": ("Replenishment (IER)", "dispatchdate", "safe_iso_date"),
    "stg_warehouse_inventory": ("Warehouse Inventory (IER)", "snapshotdate", "safe_iso_date"),
    "stg_iot_readings": ("IoT streaming (EET)", "left(eventtimestamputc, 10)", "safe_iso_date"),
    "ingestion_log": ("Pipeline logs", None, None),
    "rejected_records": ("Pipeline logs", None, None),
    "query_log": ("Pipeline logs", None, None),
}
DUCK_TABLES = {
    "dim_date": "Shared dimensions", "dim_geography": "Shared dimensions", "dim_medicine": "Master data",
    "dim_pharmacy": "Pharmacy sales", "dim_sales_profile": "Pharmacy sales", "fact_pharmacy_sales": "Pharmacy sales",
    "dim_hospital": "Hospital demand", "dim_demand_flags": "Hospital demand", "fact_hospital_demand": "Hospital demand",
    "sum_monthly_sales": "Pharmacy sales", "sum_medicine_month": "Pharmacy sales",
    "sum_pharmacy_month": "Pharmacy sales", "sum_channel_segment_month": "Pharmacy sales",
    "sum_delivery_otif": "Pharmacy sales", "sum_hospital_month": "Hospital demand",
    "dim_warehouse": "Warehouse Inventory (IER)", "dim_plant": "Manufacturing (IER)",
    "dim_carrier": "Replenishment (IER)", "dim_batch": "Manufacturing (IER)",
    "dim_storage_zone": "Warehouse Inventory (IER)", "dim_inventory_flags": "Warehouse Inventory (IER)",
    "dim_expiry_bucket": "Warehouse Inventory (IER)",
    "fact_inventory_snapshot": "Warehouse Inventory (IER)",
    "fact_replenishment": "Replenishment (IER)",
    "fact_batch_production": "Manufacturing (IER)",
    "sum_ier_warehouse_daily": "Warehouse Inventory (IER)",
    "sum_ier_expiry_matrix": "Warehouse Inventory (IER)",
    "sum_ier_fefo_warehouse": "Warehouse Inventory (IER)",
    "sum_ier_replenishment_month": "Replenishment (IER)",
    "sum_ier_batch_production": "Manufacturing (IER)",
    "dim_device": "IoT streaming (EET)", "dim_vehicle": "IoT streaming (EET)", "dim_time_of_day": "IoT streaming (EET)", "dim_reading_flags": "IoT streaming (EET)",
    "fact_sensor_reading": "IoT streaming (EET)", "fact_shipment_excursion": "IoT streaming (EET)", "stream_batch_log": "IoT streaming (EET)",
    "sum_thermal_exposure_hourly": "IoT streaming (EET)", "sum_iot_excursion_heatmap": "IoT streaming (EET)", "sum_iot_stream_daily": "IoT streaming (EET)",
    "sum_iot_carrier_warehouse": "IoT streaming (EET)", "sum_batch_cold_chain_trace": "IoT streaming (EET)",
    "sum_ai_medicine_360_month": "Enterprise Constellation (AI)",
    "sum_ai_warehouse_360_month": "Enterprise Constellation (AI)",
    "sum_ai_batch_lifecycle": "Enterprise Constellation (AI)",
    "ai_pipeline_sla_log": "Enterprise Constellation (AI)",
}
FACT_DATES = {
    "fact_pharmacy_sales": "sales_date_key",
    "fact_hospital_demand": "demand_month_date_key",
    "fact_inventory_snapshot": "snapshot_date_key",
    "fact_replenishment": "dispatch_date_key",
    "fact_batch_production": "order_date_key",
    "fact_sensor_reading": "date_key", "fact_shipment_excursion": "start_date_key",
}

now = datetime.now()
rows = []

pg = psycopg2.connect(**DB)
cur = pg.cursor()
cur.execute(DDL)
cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
pg_existing = {r[0] for r in cur.fetchall()}
for table, (domain, datecol, datefn) in PG_TABLES.items():
    if table not in pg_existing:
        continue
    if datecol:
        cur.execute(f"SELECT count(*), min({datefn}({datecol})), max({datefn}({datecol})) FROM {table}")
        n, mn, mx = cur.fetchone()
    else:
        cur.execute(f"SELECT count(*) FROM {table}")
        n, mn, mx = cur.fetchone()[0], None, None
    cur.execute("SELECT pg_total_relation_size(%s)", (table,))
    mb = cur.fetchone()[0] / 1_048_576
    rows.append((now, "staging (Postgres)", table, domain, n, round(mb, 2), mn, mx, "exact"))

d = duckdb.connect(str(DUCKDB_PATH), read_only=True)
existing = {r[0] for r in d.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()}
block = d.execute("SELECT block_size FROM pragma_database_size()").fetchone()[0]
for table, domain in DUCK_TABLES.items():
    if table not in existing:
        continue
    n = d.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    blocks = d.execute(f"SELECT count(DISTINCT block_id) FROM pragma_storage_info('{table}') "
                       f"WHERE block_id IS NOT NULL").fetchone()[0]
    mn = mx = None
    if table in FACT_DATES:
        mn, mx = d.execute(f"SELECT min(dd.full_date), max(dd.full_date) FROM {table} f "
                           f"JOIN dim_date dd ON dd.date_key = f.{FACT_DATES[table]}").fetchone()
    rows.append((now, "warehouse (DuckDB)", table, domain, n, round(blocks * block / 1_048_576, 2), mn, mx, "approx"))
d.close()
rows.append((now, "warehouse file", "pharma_dwh.duckdb (whole file)", "Warehouse file total", None,
             round(DUCKDB_PATH.stat().st_size / 1_048_576, 2), None, None, "exact"))

cur.executemany("""INSERT INTO storage_metrics
  (captured_at, layer, table_name, domain, row_count, size_mb, min_date, max_date, size_basis)
  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""", rows)
pg.commit()
pg.close()

print(f"{'layer':<20}{'table':<34}{'rows':>10}{'MB':>9}   dates")
for r in rows:
    print(f"{r[1]:<20}{r[2]:<34}{(r[4] if r[4] is not None else 0):>10,}{float(r[5]):>9.2f}   {r[6] or ''} {r[7] or ''}")