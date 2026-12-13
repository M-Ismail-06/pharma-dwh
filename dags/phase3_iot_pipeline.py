"""Phase 3 (IoT cold chain) micro-batch pipeline: ingest one file -> validate -> dimensions -> facts, excursions, thermal exposure, batch log.
Trigger with config {"month": "initial"}, then {"month": "2026-01"}, then {"month": "2026-02"}."""
import sys
from datetime import datetime

sys.path.insert(0, "/opt/airflow/src")

from airflow import DAG
from airflow.operators.python import PythonOperator

import pipeline_tasks_iot as t

with DAG(
    dag_id="phase3_iot_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["phase3", "iot"],
    doc_md=__doc__,
    params={"month": "initial"},
) as dag:

    ingest = PythonOperator(
        task_id="ingest_iot",
        python_callable=t.ingest_iot,
        op_kwargs={"month": "{{ dag_run.conf.get('month', 'initial') }}"},
    )
    validate = PythonOperator(task_id="validate_iot", python_callable=t.validate_iot)
    dims = PythonOperator(task_id="load_iot_dimensions", python_callable=t.load_iot_dimensions)
    facts = PythonOperator(task_id="load_iot_facts", python_callable=t.load_iot_facts)

    publish = PythonOperator(task_id="publish_bi", python_callable=t.publish_iot_bi)
    metrics = PythonOperator(task_id="log_iot_metrics", python_callable=t.log_iot_metrics)

    ingest >> validate >> dims >> facts >> publish >> metrics
