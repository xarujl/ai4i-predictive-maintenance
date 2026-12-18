"""Prometheus instrumentation shared by worker processes."""

from prometheus_client import Counter, Histogram, start_http_server

MESSAGES = Counter("platform_messages_total", "Kafka messages processed", ["consumer", "result"])
ERRORS = Counter("platform_processing_errors_total", "Kafka processing failures", ["consumer"])
INFERENCE = Histogram("platform_inference_seconds", "Model inference latency")


def start(port: int) -> None:
    start_http_server(port)
