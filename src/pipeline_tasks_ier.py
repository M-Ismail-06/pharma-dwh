"""Task functions for the Phase 2 (IER) Airflow DAG."""
import runpy
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import RAW, DROPZONE  # noqa: E402

IER_RAW_FILES = [
    "01_master_data.csv",
    "02_manufacturing_data.csv",
    "03_manufacturer_delivery_data.csv",
    "04_warehouse_data.csv",
]


def generate_ier_data(initial_load=False):
    """Normal run: generate the next month of IER data. initial_load: copy original IER CSVs to dropzone."""
    if str(initial_load).lower() == "true":
        DROPZONE.mkdir(parents=True, exist_ok=True)
        for fname in IER_RAW_FILES:
            src = RAW / fname
            if src.exists():
                shutil.copy(src, DROPZONE / fname)
                print(f"copied original file {fname} to the drop zone")
        return "initial_load"
    from generator_ier import run_refresh
    return run_refresh()


def ingest_to_staging():
    from ingest import ingest_file
    files = sorted(DROPZONE.glob("*.csv"))
    if not files:
        print("Drop zone is empty.")
        return []
    results, failed = [], []
    for f in files:
        r = ingest_file(f)
        print(r)
        results.append({k: r[k] for k in ("file", "status", "rows_loaded")})
        if r["status"] == "failed":
            failed.append(r["file"])
    if failed:
        raise RuntimeError(f"Ingestion failed for: {failed}")
    return results


def validate_ier():
    import validate
    validate.run()


def load_ier_dimensions():
    import load_ier_warehouse as liw
    con = liw.connect()
    try:
        liw.load_ier_dimensions(con)
    finally:
        con.close()


def load_ier_facts():
    import load_ier_warehouse as liw
    con = liw.connect()
    try:
        liw.load_ier_facts(con)
    finally:
        con.close()


def build_ier_summaries():
    import load_ier_warehouse as liw
    liw.build_ier_summaries()


def publish_bi():
    runpy.run_path(str(SRC / "publish_bi.py"), run_name="__main__")


def log_ier_metrics():
    runpy.run_path(str(SRC / "collect_storage_metrics.py"), run_name="__main__")
    import run_queries_ier
    run_queries_ier.run("pipeline_ier", replace=False)
