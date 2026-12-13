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


def load_iot_facts(con):
    t0 = time.time()
    run_sql_file(con, "62_iot_load_facts.sql")
    run_sql_file(con, "62b_iot_excursions.sql")
    run_sql_file(con, "63_iot_thermal_exposure.sql")
    run_sql_file(con, "64_iot_bi_summaries.sql")
    run_sql_file(con, "65_iot_batch_trace.sql")
    write_batch_log(con, time.time() - t0)
    con.execute("INSERT OR IGNORE INTO etl_loaded_batches SELECT 'stg_iot_readings', batch_id, current_timestamp, count(*) FROM etl_raw_iot GROUP BY batch_id")
    print(f"IoT facts done in {time.time() - t0:.1f}s")


def write_batch_log(con, secs):
    q = "SELECT batch_id, count(*) AS staged, count(*) FILTER (WHERE validation_status IS DISTINCT FROM 'valid') AS rejected FROM stg_iot_readings GROUP BY batch_id"
    con.execute("CREATE OR REPLACE TEMP TABLE pg_counts AS SELECT * FROM postgres_query('pg', '" + q.replace(chr(39), chr(39)*2) + "')")
    con.execute("""INSERT INTO stream_batch_log
        SELECT r.batch_id, current_timestamp, max(r.source_file), max(p.staged), count(*), max(p.rejected), count(*),
               count(*) FILTER (WHERE r.temperaturebreachflag = 'Y'), count(*) FILTER (WHERE r.readingquality ILIKE 'suspect%'), ?, 'success'
        FROM etl_raw_iot r JOIN pg_counts p ON p.batch_id = r.batch_id
        WHERE r.batch_id NOT IN (SELECT batch_id FROM stream_batch_log) GROUP BY r.batch_id""", [round(secs, 1)])


if __name__ == "__main__":
    con = connect()
    try:
        load_iot_dimensions(con)
        load_iot_facts(con)
    finally:
        con.close()
