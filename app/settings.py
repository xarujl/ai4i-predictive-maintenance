"""Environment-based application settings."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    kafka_bootstrap: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    telemetry_topic: str = os.getenv("TELEMETRY_TOPIC", "telemetry.events")
    maintenance_topic: str = os.getenv("MAINTENANCE_TOPIC", "maintenance.events")
    predictions_topic: str = os.getenv("PREDICTIONS_TOPIC", "predictions.events")
    postgres_dsn: str = os.getenv("POSTGRES_DSN", "postgresql://platform:platform@postgres:5432/platform")
    clickhouse_host: str = os.getenv("CLICKHOUSE_HOST", "clickhouse")
    clickhouse_port: int = int(os.getenv("CLICKHOUSE_PORT", "8123"))
    clickhouse_database: str = os.getenv("CLICKHOUSE_DATABASE", "analytics")
    clickhouse_user: str = os.getenv("CLICKHOUSE_USER", "default")
    clickhouse_password: str = os.getenv("CLICKHOUSE_PASSWORD", "")
    redis_host: str = os.getenv("REDIS_HOST", "redis")
    model_path: str = os.getenv("MODEL_PATH", "models/approved/model.cbm")
    model_version: str = os.getenv("MODEL_VERSION", "catboost-baseline-v1")
    prediction_threshold: float = float(os.getenv("PREDICTION_THRESHOLD", "0.30"))
    machine_count: int = int(os.getenv("MACHINE_COUNT", "100"))
    simulator_steps_per_second: float = float(os.getenv("SIMULATOR_STEPS_PER_SECOND", "1"))
    seed: int = int(os.getenv("SIMULATOR_SEED", "42"))
    metrics_port: int = int(os.getenv("METRICS_PORT", "8000"))


settings = Settings()
