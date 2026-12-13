"""Return the IoT mart to its initial-load state so the Jan and Feb refreshes can be replayed live."""
import re
import runpy
import shutil
import sys
from pathlib import Path
import psycopg2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DB, DROPZONE, PROCESSED
from load_warehouse import connect, run_sql_file

PATTERN = "07_iot_streaming_data_rev_2026-%"


def reset_postgres():
    pg = psycopg2.connect(**DB)
    cur = pg.cursor()
    cur.execute("SELECT DISTINCT batch_id FROM stg_iot_readings WHERE source_file LIKE %s", (PATTERN,))
    batches = [r[0] for r in cur.fetchall()]
    if batches:
        cur.execute("DELETE FROM stg_iot_readings WHERE batch_id = ANY(%s)", (batches,))
        cur.execute("DELETE FROM rejected_records WHERE batch_id = ANY(%s)", (batches,))
        cur.execute("DELETE FROM ingestion_log WHERE batch_id = ANY(%s) OR file_name LIKE %s", (batches, PATTERN))
    pg.commit()
    pg.close()
    print("postgres: removed refresh batches", batches)
    return batches


def reset_warehouse(batches):
    con = connect()
    if batches:
        ids = ",".join("'" + b + "'" for b in batches)
        con.execute(f"DELETE FROM fact_sensor_reading WHERE load_batch_id IN ({ids})")
        con.execute(f"DELETE FROM stream_batch_log WHERE batch_id IN ({ids})")
        con.execute(f"DELETE FROM etl_loaded_batches WHERE source_table = 'stg_iot_readings' AND batch_id IN ({ids})")
    for f in ("62b_iot_excursions.sql", "63_iot_thermal_exposure.sql", "64_iot_bi_summaries.sql", "65_iot_batch_trace.sql"):
        run_sql_file(con, f)
    n = con.execute("SELECT count(*) FROM fact_sensor_reading").fetchone()[0]
    b = con.execute("SELECT count(*) FROM stream_batch_log").fetchone()[0]
    con.close()
    print(f"warehouse: {n:,} readings, {b} batch(es) left")


def restore_files():
    DROPZONE.mkdir(parents=True, exist_ok=True)
    done = set()
    for f in sorted(PROCESSED.glob("07_iot_streaming_data_rev_2026-*.csv")):
        name = re.match(r"(07_iot_streaming_data_rev_2026-\d\d)", f.name).group(1) + ".csv"
        if name not in done:
            shutil.move(str(f), str(DROPZONE / name))
            done.add(name)
    print("dropzone:", sorted(p.name for p in DROPZONE.glob("*.csv")))


if __name__ == "__main__":
    reset_warehouse_batches = reset_postgres()
    reset_warehouse(reset_warehouse_batches)
    restore_files()
    runpy.run_path(str(Path(__file__).resolve().parent / "publish_bi.py"), run_name="__main__")
