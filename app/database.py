"""Idempotent PostgreSQL persistence for Kafka events."""

from datetime import datetime

import psycopg

from app.settings import settings


def connect() -> psycopg.Connection:
    return psycopg.connect(settings.postgres_dsn)


def write_telemetry(data: dict) -> None:
    t = data["telemetry"]
    with connect() as conn:
        conn.execute("""INSERT INTO machines(machine_id, product_type) VALUES (%s,%s)
          ON CONFLICT(machine_id) DO NOTHING""", (data["machine_id"], data["product_type"]))
        conn.execute("""INSERT INTO telemetry(event_id,machine_id,sequence_no,event_time,
          air_temperature,process_temperature,rotational_speed,torque,tool_wear)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
          (data["event_id"], data["machine_id"], data["sequence_no"],
           datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00")),
           t["air_temperature"], t["process_temperature"], t["rotational_speed"],
           t["torque"], t["tool_wear"]))


def write_maintenance(data: dict) -> None:
    with connect() as conn:
        conn.execute("""INSERT INTO maintenance_events(event_id,machine_id,event_time,event_type,description)
          VALUES (%s,%s,%s,%s,%s) ON CONFLICT(event_id) DO NOTHING""",
          (data["event_id"], data["machine_id"], datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00")),
           data["event_type"], data["description"]))


def write_prediction(data: dict) -> None:
    with connect() as conn:
        conn.execute("""INSERT INTO predictions(prediction_id,event_id,machine_id,event_time,model_version,
          failure_probability,predicted_failure,threshold) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
          ON CONFLICT DO NOTHING""",
          (data["prediction_id"], data["event_id"], data["machine_id"],
           datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00")), data["model_version"],
           data["failure_probability"], data["predicted_failure"], data["threshold"]))
