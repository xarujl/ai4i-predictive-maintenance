"""Simple JSON-compatible contracts for telemetry and prediction."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import math
from typing import Any


SCHEMA_VERSION = "1.0"
PRODUCT_TYPES = {"L", "M", "H"}
TELEMETRY_FIELDS = {
    "air_temperature_K",
    "process_temperature_K",
    "rotational_speed_rpm",
    "torque_Nm",
    "tool_wear_min",
}
TELEMETRY_RANGES = {
    "air_temperature_K": (295.3, 304.5),
    "process_temperature_K": (305.7, 313.8),
    "rotational_speed_rpm": (1168, 2886),
    "torque_Nm": (3.8, 76.6),
    "tool_wear_min": (0, 253),
}


@dataclass(frozen=True)
class TelemetryEvent:
    schema_version: str
    event_id: str
    machine_id: str
    sequence_no: int
    timestamp: str
    product_type: str
    telemetry: dict[str, int | float]

    def validate(self) -> None:
        if not isinstance(self.schema_version, str):
            raise ValueError("schema_version must be a string")
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"Unsupported schema_version: {self.schema_version}")
        if not isinstance(self.event_id, str) or not isinstance(self.machine_id, str):
            raise ValueError("event_id and machine_id must be strings")
        if not self.event_id or not self.machine_id:
            raise ValueError("event_id and machine_id must be non-empty")
        if isinstance(self.sequence_no, bool) or not isinstance(self.sequence_no, int) or self.sequence_no < 1:
            raise ValueError("sequence_no must be a positive integer")
        if not isinstance(self.product_type, str) or self.product_type not in PRODUCT_TYPES:
            raise ValueError(f"product_type must be one of {sorted(PRODUCT_TYPES)}")
        if not isinstance(self.timestamp, str):
            raise ValueError("timestamp must be an ISO 8601 timestamp")
        try:
            parsed_timestamp = datetime.fromisoformat(self.timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp must be an ISO 8601 timestamp") from exc
        if parsed_timestamp.tzinfo is None:
            raise ValueError("timestamp must include a timezone")
        if not isinstance(self.telemetry, dict):
            raise ValueError("telemetry must be an object")
        if set(self.telemetry) != TELEMETRY_FIELDS:
            missing = TELEMETRY_FIELDS - set(self.telemetry)
            extra = set(self.telemetry) - TELEMETRY_FIELDS
            raise ValueError(f"Invalid telemetry fields; missing={sorted(missing)}, extra={sorted(extra)}")
        for field, (minimum, maximum) in TELEMETRY_RANGES.items():
            value = self.telemetry[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{field} must be a finite number")
            if not minimum <= value <= maximum:
                raise ValueError(f"{field} must be within [{minimum}, {maximum}]")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TelemetryEvent":
        required = {"schema_version", "event_id", "machine_id", "sequence_no", "timestamp", "product_type", "telemetry"}
        if not isinstance(data, dict) or set(data) != required:
            raise ValueError(f"Event fields must be exactly: {sorted(required)}")
        event = cls(**data)
        event.validate()
        return event


@dataclass(frozen=True)
class Prediction:
    event_id: str
    machine_id: str
    model_version: str
    failure_probability: float
    threshold: float
    predicted_failure: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
