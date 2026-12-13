"""Task functions for the Phase 3 (IoT) Airflow micro-batch DAG."""
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import DROPZONE, PROCESSED  # noqa: E402

INITIAL = "07_iot_streaming_data_initial.csv"


def ingest_iot(month="initial"):
    """Ingest exactly one IoT file: the initial load or one monthly refresh."""
    from ingest import ingest_file
    DROPZONE.mkdir(parents=True, exist_ok=True)
    if month == "initial" and (PROCESSED / INITIAL).exists():
        shutil.copy(PROCESSED / INITIAL, DROPZONE / INITIAL)
    files = sorted(DROPZONE.glob(f"07_iot*{month}*.csv"))
    if not files:
        raise RuntimeError(f"No IoT file for '{month}' in the drop zone")
    r = ingest_file(files[0])
    print(r)
    if r["status"] == "failed":
        raise RuntimeError(f"Ingestion failed: {r}")
    return {k: r[k] for k in ("file", "status", "rows_loaded")}


def validate_iot():
    import validate
    validate.run(only=["stg_iot_readings"])


def load_iot_dimensions():
    import load_iot_warehouse as liw
    con = liw.connect()
    try:
        liw.load_iot_dimensions(con)
    finally:
        con.close()


def load_iot_facts():
    import load_iot_warehouse as liw
    con = liw.connect()
    try:
        liw.load_iot_facts(con)
    finally:
        con.close()


def publish_iot_bi():
    import runpy
    runpy.run_path(str(SRC / "publish_bi.py"), run_name="__main__")


def log_iot_metrics():
    import runpy
    runpy.run_path(str(SRC / "collect_storage_metrics.py"), run_name="__main__")
    import run_queries_iot
    run_queries_iot.run("pipeline_iot", replace=False)
