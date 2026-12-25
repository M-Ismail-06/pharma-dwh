"""Task functions for the Phase 4 (AI) Master Enterprise Fact Constellation Airflow DAG."""
import runpy
import shutil
import sys
import time
from pathlib import Path

import duckdb

SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import RAW, DROPZONE, DUCKDB_PATH  # noqa: E402


def simulate_24x7_data(initial_load=False):
    """Simulate 24/7 concurrent data across SDI, IER, and EET (or copy raw CSVs on initial_load)."""
    if str(initial_load).lower() == "true":
        DROPZONE.mkdir(parents=True, exist_ok=True)
        for f in sorted(RAW.glob("*.csv")):
            shutil.copy(f, DROPZONE / f.name)
            print(f"copied {f.name} to dropzone")
        return "initial_load"
    from simulate_24x7 import simulate_24x7
    return simulate_24x7(months=1, max_workers=3)


def ingest_all_to_staging():
    """Ingest all files currently in dropzone (master, mfg, delivery, warehouse, sales, hospital, iot)."""
    from ingest import ingest_file
    files = sorted(DROPZONE.glob("*.csv"))
    if not files:
        print("Dropzone is empty.")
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


def validate_all_marts():
    """Run SQL validation across all 7 staging tables."""
    import validate
    validate.run()


def sync_sdi_mart():
    """Incremental load of Phase 1 (SDI) dimensions, facts, and summaries."""
    import load_warehouse as lw
    con = lw.connect()
    try:
        lw.load_dimensions(con)
        lw.load_facts(con)
    finally:
        con.close()
    runpy.run_path(str(SRC / "build_summaries.py"), run_name="__main__")


def sync_ier_mart():
    """Incremental load of Phase 2 (IER) dimensions, facts, and summaries."""
    import load_ier_warehouse as liw
    con = liw.connect()
    try:
        liw.load_ier_dimensions(con)
        liw.load_ier_facts(con)
    finally:
        con.close()
    liw.build_ier_summaries()


def sync_eet_mart():
    """Incremental load of Phase 3 (EET / IoT) dimensions, facts, and summaries."""
    import load_iot_warehouse as liot
    con = liot.connect()
    try:
        liot.load_iot_dimensions(con)
        liot.load_iot_facts(con)
    finally:
        con.close()


def check_cross_mart_dependencies():
    """Cross-mart dependency sensor callable: returns True only when all 3 marts have valid fact rows."""
    if not DUCKDB_PATH.exists():
        return False
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        tables = {
            r[0]
            for r in con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
            ).fetchall()
        }
        required = {
            "fact_pharmacy_sales",
            "fact_hospital_demand",
            "fact_inventory_snapshot",
            "fact_replenishment",
            "fact_batch_production",
            "fact_sensor_reading",
        }
        if not required.issubset(tables):
            missing = sorted(required - tables)
            print(f"Cross-mart sensor waiting; missing tables: {missing}")
            return False
        counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in required}
        print(f"Cross-mart sensor check: {counts}")
        return all(v > 0 for v in counts.values())
    finally:
        con.close()


def build_constellation():
    """Build unified Enterprise Fact Constellation tables (sum_ai_*) in DuckDB."""
    import load_ai_constellation as lac
    return lac.build_constellation()


def publish_bi():
    """Publish all SDI + IER + EET + AI Constellation tables to Postgres for Grafana."""
    runpy.run_path(str(SRC / "publish_bi.py"), run_name="__main__")


def log_constellation_metrics(**context):
    """Collect storage metrics, benchmark Q31-Q35 constellation queries, and log pipeline SLA."""
    t_start = context.get("dag_run").start_date.timestamp() if context.get("dag_run") and context["dag_run"].start_date else time.time()
    duration = max(0.1, time.time() - t_start)
    run_id = context.get("run_id", f"manual_{int(time.time())}")
    dag_id = context["dag"].dag_id if context.get("dag") else "phase4_ai_constellation_pipeline"

    import load_ai_constellation as lac
    lac.log_sla(run_id=run_id, dag_id=dag_id, duration_seconds=duration, notes="Master Constellation Run")
    runpy.run_path(str(SRC / "publish_bi.py"), run_name="__main__")
    runpy.run_path(str(SRC / "collect_storage_metrics.py"), run_name="__main__")
    import run_queries_ai
    run_queries_ai.run("pipeline_ai", replace=False)
