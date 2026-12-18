"""Consistent, repeatable PostgreSQL snapshots into ClickHouse raw tables.

Each target table is replaced atomically after its staging snapshot is fully
loaded. The PostgreSQL source uses one repeatable-read transaction so all
four tables represent the same source snapshot. Airflow serializes DAG runs.
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import TYPE_CHECKING

from app.settings import settings

if TYPE_CHECKING:
    import psycopg

logger = logging.getLogger(__name__)
CHUNK_SIZE = 25_000

# The telemetry query joins the machine dimension because product_type is a
# model feature, not a physical column in the operational telemetry table.
TABLES: dict[str, tuple[str, ...]] = {
    "machines": (
        "machine_id", "product_type", "created_at",
    ),
    "telemetry": (
        "event_id", "machine_id", "sequence_no", "event_time",
        "air_temperature", "process_temperature", "rotational_speed",
        "torque", "tool_wear", "product_type",
    ),
    "predictions": (
        "prediction_id", "event_id", "machine_id", "event_time", "model_version",
        "failure_probability", "predicted_failure", "threshold",
    ),
    "maintenance_events": (
        "event_id", "machine_id", "event_time", "event_type", "description",
    ),
}

QUERIES = {
    "machines": """SELECT machine_id, product_type, created_at FROM public.machines
        ORDER BY machine_id""",
    "telemetry": """SELECT t.event_id, t.machine_id, t.sequence_no, t.event_time,
        t.air_temperature, t.process_temperature, t.rotational_speed, t.torque,
        t.tool_wear, m.product_type
        FROM public.telemetry AS t JOIN public.machines AS m USING (machine_id)
        ORDER BY t.machine_id, t.sequence_no""",
    "predictions": """SELECT prediction_id, event_id, machine_id, event_time, model_version,
        failure_probability, predicted_failure, threshold
        FROM public.predictions ORDER BY prediction_id""",
    "maintenance_events": """SELECT event_id, machine_id, event_time, event_type, description
        FROM public.maintenance_events ORDER BY event_id""",
}

CLICKHOUSE_TYPES = {
    "machines": """machine_id String, product_type LowCardinality(String),
        created_at DateTime64(6, 'UTC'), _synced_at DateTime64(3, 'UTC')""",
    "telemetry": """event_id String, machine_id String, sequence_no Int64,
        event_time DateTime64(6, 'UTC'), air_temperature Float64,
        process_temperature Float64, rotational_speed Int32, torque Float64,
        tool_wear Int16, product_type LowCardinality(String), _synced_at DateTime64(3, 'UTC')""",
    "predictions": """prediction_id String, event_id String, machine_id String,
        event_time DateTime64(6, 'UTC'), model_version String,
        failure_probability Float64, predicted_failure Bool, threshold Float64,
        _synced_at DateTime64(3, 'UTC')""",
    "maintenance_events": """event_id String, machine_id String,
        event_time DateTime64(6, 'UTC'), event_type LowCardinality(String),
        description String, _synced_at DateTime64(3, 'UTC')""",
}

ORDER_KEYS = {
    "machines": "machine_id",
    "telemetry": "(machine_id, sequence_no)",
    "predictions": "(event_time, prediction_id)",
    "maintenance_events": "(event_time, event_id)",
}


def _create_table(client, table: str) -> None:
    columns = CLICKHOUSE_TYPES[table]
    order_key = ORDER_KEYS[table]
    for suffix in ("", "__staging"):
        client.command(f"""CREATE TABLE IF NOT EXISTS raw.{table}{suffix}
            ({columns}) ENGINE = MergeTree ORDER BY {order_key}""")


def _copy_table(pg_conn: psycopg.Connection, ch_client, table: str, synced_at: datetime) -> int:
    _create_table(ch_client, table)
    stage = f"raw.{table}__staging"
    ch_client.command(f"TRUNCATE TABLE {stage}")
    cursor_name = f"replicate_{table}"
    count = 0
    with pg_conn.cursor(name=cursor_name) as cursor:
        cursor.itersize = CHUNK_SIZE
        cursor.execute(QUERIES[table])
        while rows := cursor.fetchmany(CHUNK_SIZE):
            payload = [(*row, synced_at) for row in rows]
            ch_client.insert(f"{table}__staging", payload,
                             column_names=[*TABLES[table], "_synced_at"], database="raw")
            count += len(payload)
    ch_client.command(f"EXCHANGE TABLES raw.{table} AND {stage}")
    logger.info("Replicated %s rows into raw.%s", count, table)
    return count


def replicate() -> dict[str, int]:
    """Load a transactionally consistent operational snapshot into ClickHouse."""
    import clickhouse_connect
    import psycopg

    client = clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_user,
        password=settings.clickhouse_password,
    )
    client.command(f"CREATE DATABASE IF NOT EXISTS {settings.clickhouse_database}")
    if settings.clickhouse_database != "raw":
        client.command("CREATE DATABASE IF NOT EXISTS raw")

    counts: dict[str, int] = {}
    synced_at = datetime.now(timezone.utc)
    try:
        with psycopg.connect(settings.postgres_dsn) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            for table in TABLES:
                counts[table] = _copy_table(conn, client, table, synced_at)
    finally:
        client.close()
    logger.info("PostgreSQL → ClickHouse snapshot complete: %s", counts)
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    replicate()
