"""Phase 2 (IER) master pipeline: generate -> ingest -> validate -> dimensions -> facts -> summaries -> publish BI -> metrics.
Trigger with config {"initial_load": true} to load the original IER CSVs instead of generating a new month."""
import sys
from datetime import datetime

sys.path.insert(0, "/opt/airflow/src")

from airflow import DAG
from airflow.operators.python import PythonOperator

import pipeline_tasks_ier as t

with DAG(
    dag_id="phase2_ier_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["phase2", "ier"],
    doc_md=__doc__,
    params={"initial_load": False},
) as dag:

    generate_ier_data = PythonOperator(
        task_id="generate_ier_data",
        python_callable=t.generate_ier_data,
        op_kwargs={"initial_load": "{{ dag_run.conf.get('initial_load', False) }}"},
    )
    ingest_to_staging = PythonOperator(task_id="ingest_to_staging", python_callable=t.ingest_to_staging)
    validate = PythonOperator(task_id="validate", python_callable=t.validate_ier)
    load_ier_dimensions = PythonOperator(task_id="load_ier_dimensions", python_callable=t.load_ier_dimensions)
    load_ier_facts = PythonOperator(task_id="load_ier_facts", python_callable=t.load_ier_facts)
    build_ier_summaries = PythonOperator(task_id="build_ier_summaries", python_callable=t.build_ier_summaries)
    publish_bi = PythonOperator(task_id="publish_bi", python_callable=t.publish_bi)
    log_ier_metrics = PythonOperator(task_id="log_ier_metrics", python_callable=t.log_ier_metrics)

    (
        generate_ier_data
        >> ingest_to_staging
        >> validate
        >> load_ier_dimensions
        >> load_ier_facts
        >> build_ier_summaries
        >> publish_bi
        >> log_ier_metrics
    )
