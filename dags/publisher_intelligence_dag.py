from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    "owner": "airflow",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="publisher_intelligence_pipeline",
    default_args=default_args,
    description="End-to-end ELT orchestration: YouTube -> S3 -> Snowflake -> dbt",
    schedule_interval="@daily",
    start_date=datetime(2026, 9, 1),
    catchup=False,
    max_active_runs=1,
) as dag:

    # Stage 1: Extract telemetry and upload to S3 raw layer
    extract_youtube = BashOperator(
        task_id="extract_youtube",
        bash_command="python /opt/airflow/src/main_extract.py --execution-date {{ ds }}",
    )

    # Stage 2: Stage raw S3 payloads into Snowflake raw tables
    stage_snowflake = BashOperator(
        task_id="stage_snowflake",
        bash_command="python /opt/airflow/src/load/stage_snowflake.py --execution-date {{ ds }}",
    )

    source_freshness = BashOperator(
        task_id="source_freshness",
        bash_command="cd /opt/airflow/dbt_publisher_intel && dbt source freshness --profiles-dir .",
    )

    # Build and test in dependency order. This is not an atomic mart publication.
    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command="cd /opt/airflow/dbt_publisher_intel && dbt build --profiles-dir .",
    )

    # Enforce strict dependency ordering
    extract_youtube >> stage_snowflake >> source_freshness >> dbt_build
