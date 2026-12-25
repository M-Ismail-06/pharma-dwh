"""Copy the six DuckDB summary tables into Postgres (bi_* tables) so Grafana can chart them."""
import duckdb
import psycopg2
from psycopg2.extras import execute_values

from config import DB, DUCKDB_PATH

TABLES = {
    "sum_monthly_sales": "bi_monthly_sales",
    "sum_medicine_month": "bi_medicine_month",
    "sum_pharmacy_month": "bi_pharmacy_month",
    "sum_channel_segment_month": "bi_channel_segment_month",
    "sum_delivery_otif": "bi_delivery_otif",
    "sum_hospital_month": "bi_hospital_month",
    "sum_ier_warehouse_daily": "bi_ier_warehouse_daily",
    "sum_ier_expiry_matrix": "bi_ier_expiry_matrix",
    "sum_ier_fefo_warehouse": "bi_ier_fefo_warehouse",
    "sum_ier_replenishment_month": "bi_ier_replenishment_month",
    "sum_ier_batch_production": "bi_ier_batch_production",
    "sum_iot_excursion_heatmap": "bi_iot_excursion_heatmap",
    "sum_iot_stream_daily": "bi_iot_stream_daily",
    "sum_iot_carrier_warehouse": "bi_iot_carrier_warehouse",
    "sum_thermal_exposure_hourly": "bi_thermal_exposure_hourly",
    "fact_shipment_excursion": "bi_iot_excursions",
    "stream_batch_log": "bi_stream_batch_log",
    "dim_device": "bi_dim_device",
    "sum_batch_cold_chain_trace": "bi_batch_cold_chain_trace",
    "sum_ai_medicine_360_month": "bi_ai_medicine_360_month",
    "sum_ai_warehouse_360_month": "bi_ai_warehouse_360_month",
    "sum_ai_batch_lifecycle": "bi_ai_batch_lifecycle",
    "ai_pipeline_sla_log": "bi_ai_sla_log",
}
FLOATS = ("DECIMAL", "DOUBLE", "FLOAT", "HUGEINT")
INTS = ("BIGINT", "INTEGER", "SMALLINT", "TINYINT", "UBIGINT", "UINTEGER")


def run():
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    pg = psycopg2.connect(**DB)
    cur = pg.cursor()
    existing = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()}
    for src, dst in TABLES.items():
        if src not in existing:
            continue
        cols = [(r[0], r[1].upper()) for r in con.execute(f"DESCRIBE {src}").fetchall()]
        select, ddl = [], []
        for name, typ in cols:
            if typ.startswith(FLOATS):
                select.append(f'CAST("{name}" AS DOUBLE) AS "{name}"')
                ddl.append(f'"{name}" DOUBLE PRECISION')
            elif typ.startswith(INTS):
                select.append(f'CAST("{name}" AS BIGINT) AS "{name}"')
                ddl.append(f'"{name}" BIGINT')
            else:
                select.append(f'CAST("{name}" AS VARCHAR) AS "{name}"')
                ddl.append(f'"{name}" TEXT')
        rows = con.execute(f"SELECT {', '.join(select)} FROM {src}").fetchall()
        cur.execute(f"DROP TABLE IF EXISTS {dst}")
        cur.execute(f"CREATE TABLE {dst} ({', '.join(ddl)})")
        if rows:
            execute_values(cur, f"INSERT INTO {dst} VALUES %s", rows, page_size=5000)
        pg.commit()
        print(f"{dst}: {len(rows):,} rows")
    pg.close()
    con.close()


if __name__ == "__main__":
    run()