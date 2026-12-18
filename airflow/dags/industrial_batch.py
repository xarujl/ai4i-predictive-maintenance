"""Manually triggered batch transformation and candidate-model pipeline."""

from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG(
    dag_id="industrial_intelligence_batch",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    doc_md="Run dbt data checks and train an unapproved candidate from AI4I data.",
) as dag:
    replicate_operational_data = BashOperator(
        task_id="replicate_postgres_to_clickhouse",
        bash_command="cd /opt/project && python -m app.replicate",
        retries=2,
    )
    dbt_build = BashOperator(
        task_id="dbt_build_and_test",
        bash_command="cd /opt/project/dbt && dbt build --profiles-dir .",
    )
    train_candidate = BashOperator(
        task_id="train_candidate",
        bash_command="cd /opt/project && python -m app.train --data data/raw/ai4i2020.csv",
    )
    replicate_operational_data >> dbt_build >> train_candidate
