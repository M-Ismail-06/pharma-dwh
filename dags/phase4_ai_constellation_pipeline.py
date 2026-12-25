"""Phase 4 (Bonus / Milestone 5): Master All-Integrated (AI) Enterprise Fact Constellation DAG.
Unifies SDI (Phase 1), IER (Phase 2), and EET (Phase 3) with cross-mart dependency sensors,
24/7 multi-threaded simulation, SLA monitoring, and retry policies.
Trigger with {"initial_load": false} for live monthly refreshes.
"""
import sys
from datetime import datetime, timedelta

sys.path.insert(0, "/opt/airflow/src")

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.sensors.python import PythonSensor

import pipeline_tasks_ai as t


def on_sla_miss(dag, task_list, blocking_task_list, slas, blocking_tis):
    print(f"[SLA ALERT] DAG={dag.dag_id} missed SLA on tasks={[ti.task_id for ti in slas]}")


default_args = {
    "owner": "pharma-dwh",
    "retries": 2,
    "retry_delay": timedelta(seconds=30),
    "sla": timedelta(minutes=10),
}

with DAG(
    dag_id="phase4_ai_constellation_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    sla_miss_callback=on_sla_miss,
    tags=["phase4", "ai", "constellation", "bonus"],
    doc_md=__doc__,
    params={"initial_load": False},
) as dag:

    simulate_24x7_data = PythonOperator(
        task_id="simulate_24x7_data",
        python_callable=t.simulate_24x7_data,
        op_kwargs={"initial_load": "{{ dag_run.conf.get('initial_load', False) }}"},
    )
    ingest_all_to_staging = PythonOperator(
        task_id="ingest_all_to_staging",
        python_callable=t.ingest_all_to_staging,
    )
    validate_all_marts = PythonOperator(
        task_id="validate_all_marts",
        python_callable=t.validate_all_marts,
    )

    # Note: DuckDB allows a single writer at a time, so mart syncs run sequentially
    # before the cross-mart dependency sensor verifies all three marts are ready.
    sync_sdi_mart = PythonOperator(task_id="sync_sdi_mart", python_callable=t.sync_sdi_mart)
    sync_ier_mart = PythonOperator(task_id="sync_ier_mart", python_callable=t.sync_ier_mart)
    sync_eet_mart = PythonOperator(task_id="sync_eet_mart", python_callable=t.sync_eet_mart)

    verify_cross_mart_sensors = PythonSensor(
        task_id="verify_cross_mart_sensors",
        python_callable=t.check_cross_mart_dependencies,
        poke_interval=5,
        timeout=120,
        mode="poke",
    )

    build_constellation = PythonOperator(
        task_id="build_constellation",
        python_callable=t.build_constellation,
    )
    publish_bi = PythonOperator(
        task_id="publish_bi",
        python_callable=t.publish_bi,
    )
    log_constellation_metrics = PythonOperator(
        task_id="log_constellation_metrics",
        python_callable=t.log_constellation_metrics,
    )

    (
        simulate_24x7_data
        >> ingest_all_to_staging
        >> validate_all_marts
        >> sync_sdi_mart
        >> sync_ier_mart
        >> sync_eet_mart
        >> verify_cross_mart_sensors
        >> build_constellation
        >> publish_bi
        >> log_constellation_metrics
    )
