"""Build Phase 4 (AI) Enterprise Fact Constellation tables in DuckDB and record SLA metrics."""
import sys
import time
from datetime import datetime

import duckdb
import psycopg2

from config import DB, DUCKDB_PATH
from load_warehouse import run_sql_file

SLA_TARGET_SECONDS = 600.0  # 10-minute master pipeline SLA


def build_constellation():
    t0 = time.time()
    con = duckdb.connect(str(DUCKDB_PATH))
    try:
        run_sql_file(con, "70_constellation_ddl.sql")
        run_sql_file(con, "71_constellation_build.sql")
        counts = {}
        for tbl in ("sum_ai_medicine_360_month", "sum_ai_warehouse_360_month", "sum_ai_batch_lifecycle"):
            counts[tbl] = con.execute(f"SELECT count(*) FROM {tbl}").fetchone()[0]
            print(f"  {tbl:<30} {counts[tbl]:>8,} rows")
        print(f"Constellation built in {time.time() - t0:.1f}s")
        return counts
    finally:
        con.close()


def log_sla(run_id, dag_id, duration_seconds, sla_target=SLA_TARGET_SECONDS, notes=""):
    status = "MET" if duration_seconds <= sla_target else "BREACHED"
    con = duckdb.connect(str(DUCKDB_PATH))
    try:
        run_sql_file(con, "70_constellation_ddl.sql")
        sdi_rows = con.execute(
            "SELECT (SELECT count(*) FROM fact_pharmacy_sales) + (SELECT count(*) FROM fact_hospital_demand)"
        ).fetchone()[0]
        ier_rows = con.execute(
            "SELECT (SELECT count(*) FROM fact_inventory_snapshot) + (SELECT count(*) FROM fact_replenishment) + (SELECT count(*) FROM fact_batch_production)"
        ).fetchone()[0]
        eet_rows = con.execute(
            "SELECT (SELECT count(*) FROM fact_sensor_reading) + (SELECT count(*) FROM fact_shipment_excursion)"
        ).fetchone()[0]
        const_rows = con.execute(
            "SELECT (SELECT count(*) FROM sum_ai_medicine_360_month) + (SELECT count(*) FROM sum_ai_warehouse_360_month) + (SELECT count(*) FROM sum_ai_batch_lifecycle)"
        ).fetchone()[0]
        con.execute(
            """INSERT OR REPLACE INTO ai_pipeline_sla_log
               (run_id, dag_id, run_ts, duration_seconds, sla_target_seconds, sla_status,
                sdi_rows, ier_rows, eet_rows, constellation_rows, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                run_id, dag_id, datetime.utcnow(), round(duration_seconds, 2), sla_target, status,
                int(sdi_rows), int(ier_rows), int(eet_rows), int(const_rows), notes,
            ],
        )
        print(f"SLA logged: run_id={run_id} status={status} ({duration_seconds:.1f}s / {sla_target:.0f}s)")
    finally:
        con.close()


if __name__ == "__main__":
    build_constellation()
