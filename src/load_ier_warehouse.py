"""ETL loader for Phase 2 (IER): Postgres staging -> DuckDB star schema + summaries."""
import sys
import time

import duckdb
import psycopg2

from config import DB, DUCKDB_PATH
from load_warehouse import connect, run_sql_file, ready_batches

IER_STAGING = {
    "mfg": "stg_manufacturing",
    "delivery": "stg_manufacturer_delivery",
    "warehouse": "stg_warehouse_inventory",
}


def stage_ier_increment(con):
    for key, table in IER_STAGING.items():
        loaded = {r[0] for r in con.execute(
            "SELECT batch_id FROM etl_loaded_batches WHERE source_table = ?", [table]).fetchall()}
        pending = sorted(ready_batches(table) - loaded)
        in_list = ",".join("'" + b.replace("'", "''") + "'" for b in pending) or "''"
        pg_query = f"SELECT * FROM {table} WHERE validation_status = 'valid' AND batch_id IN ({in_list})"
        literal = pg_query.replace("'", "''")
        con.execute(f"CREATE OR REPLACE TABLE etl_raw_{key} AS "
                    f"SELECT * FROM postgres_query('pg', '{literal}')")
        n = con.execute(f"SELECT count(*) FROM etl_raw_{key}").fetchone()[0]
        print(f"  {table:<28} {len(pending)} new batch(es), {n:,} valid rows to load")


def load_ier_dimensions(con):
    t0 = time.time()
    run_sql_file(con, "10_dwh_ddl.sql")
    run_sql_file(con, "50_ier_ddl.sql")
    print("Reading new validated IER batches from staging ...")
    stage_ier_increment(con)
    run_sql_file(con, "51_ier_load_dimensions.sql")
    print(f"IER dimensions done in {time.time() - t0:.1f}s")


def load_ier_facts(con):
    t0 = time.time()
    run_sql_file(con, "50_ier_ddl.sql")
    try:
        con.execute("SELECT 1 FROM etl_raw_warehouse LIMIT 1")
    except duckdb.Error:
        sys.exit("No staged IER increment found. Run the IER dimension step first.")
    run_sql_file(con, "52_ier_load_facts.sql")
    for key, table in IER_STAGING.items():
        con.execute(f"""INSERT OR IGNORE INTO etl_loaded_batches
                        SELECT '{table}', batch_id, current_timestamp, count(*)
                        FROM etl_raw_{key} GROUP BY batch_id""")
    print(f"IER facts done in {time.time() - t0:.1f}s")


def build_ier_summaries():
    con = duckdb.connect(str(DUCKDB_PATH))
    t0 = time.time()
    try:
        run_sql_file(con, "53_ier_build_summaries.sql")
        print(f"IER summary tables rebuilt in {time.time() - t0:.1f}s")
        for t in [
            "sum_ier_warehouse_daily",
            "sum_ier_expiry_matrix",
            "sum_ier_fefo_warehouse",
            "sum_ier_replenishment_month",
            "sum_ier_batch_production",
        ]:
            n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            print(f"  {t:<30} {n:>8,} rows")
    finally:
        con.close()


if __name__ == "__main__":
    args = sys.argv[1:]
    step = next((a for a in args if a in ("dims", "facts", "summaries")), "all")
    if step in ("dims", "facts", "all"):
        con = connect()
        try:
            if step in ("dims", "all"):
                load_ier_dimensions(con)
            if step in ("facts", "all"):
                load_ier_facts(con)
        finally:
            con.close()
    if step in ("summaries", "all"):
        build_ier_summaries()
