FROM apache/airflow:2.10.5-python3.11
USER root
COPY --chown=airflow:0 . /opt/project
USER airflow
RUN pip install --no-cache-dir /opt/project[training] dbt-core==1.9.2 dbt-clickhouse==1.9.0
ENV PYTHONPATH=/opt/project
