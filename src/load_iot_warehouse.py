"""ETL loader for Phase 3 (IoT): Postgres staging -> DuckDB star schema."""
import sys
import time
from load_warehouse import connect, run_sql_file, ready_batches

TABLE = "stg_iot_readings"


def stage_iot_increment(con):
    loaded = {r[0] for r in con.execute(
        "SELECT batch_id FROM etl_loaded_batches WHERE source_table = ?", [TABLE]).fetchall()}
    pending = sorted(ready_batches(TABLE) - loaded)
    in_list = ",".join("'" + b.replace("'", "''") + "'" for b in pending) or "''"
    q = f"SELECT * FROM {TABLE} WHERE validation_status = 'valid' AND batch_id IN ({in_list})"
    con.execute("CREATE OR REPLACE TABLE etl_raw_iot AS SELECT * FROM postgres_query('pg', '" + q.replace("'", "''") + "')")
    n = con.execute("SELECT count(*) FROM etl_raw_iot").fetchone()[0]
    print(f"  {TABLE}: {len(pending)} new batch(es), {n:,} valid rows to load")


def load_iot_dimensions(con):
    t0 = time.time()
    run_sql_file(con, "60_iot_ddl.sql")
    stage_iot_increment(con)
    run_sql_file(con, "61_iot_load_dimensions.sql")
    print(f"IoT dimensions done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    con = connect()
    try:
        load_iot_dimensions(con)
    finally:
        con.close()
