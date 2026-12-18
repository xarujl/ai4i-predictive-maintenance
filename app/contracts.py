"""Versioned and validated event contracts used on Kafka topics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import math
from typing import Any, TypeVar


def _utc(value: str | datetime) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a UTC offset")
    if parsed.utcoffset().total_seconds() != 0:
        raise ValueError("timestamp must be UTC")
    return parsed.astimezone(timezone.utc)


def _timestamp(value: datetime) -> str:
    return _utc(value).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class Telemetry:
    air_temperature: float
    process_temperature: float
    rotational_speed: int
    torque: float
    tool_wear: int

    def __post_init__(self) -> None:
        for field in ("air_temperature", "process_temperature", "torque"):
            value = getattr(self, field)
            if not math.isfinite(value):
                raise ValueError(f"{field} must be finite")
        if not 250 <= self.air_temperature <= 350:
            raise ValueError("air_temperature outside supported range")
        if not 250 <= self.process_temperature <= 400:
            raise ValueError("process_temperature outside supported range")
        if not 0 <= self.rotational_speed <= 10000:
            raise ValueError("rotational_speed outside supported range")
        if not 0 <= self.torque <= 1000:
            raise ValueError("torque outside supported range")
        if not 0 <= self.tool_wear <= 253:
            raise ValueError("tool_wear must be in [0, 253]")


@dataclass(frozen=True, slots=True)
class TelemetryEvent:
    event_id: str
    machine_id: str
    sequence_no: int
    timestamp: datetime
    product_type: str
    telemetry: Telemetry
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if not self.event_id or not self.machine_id:
            raise ValueError("event_id and machine_id are required")
        if self.sequence_no < 1:
            raise ValueError("sequence_no must be positive")
        if self.product_type not in {"L", "M", "H"}:
            raise ValueError("product_type must be L, M or H")
        _utc(self.timestamp)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "event_id": self.event_id,
            "machine_id": self.machine_id,
            "sequence_no": self.sequence_no,
            "timestamp": _timestamp(self.timestamp),
            "product_type": self.product_type,
            "telemetry": asdict(self.telemetry),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TelemetryEvent":
        if data.get("schema_version") != "1.0":
            raise ValueError("unsupported telemetry schema_version")
        return cls(
            event_id=str(data["event_id"]),
            machine_id=str(data["machine_id"]),
            sequence_no=int(data["sequence_no"]),
            timestamp=_utc(data["timestamp"]),
            product_type=str(data["product_type"]),
            telemetry=Telemetry(**data["telemetry"]),
        )


@dataclass(frozen=True, slots=True)
class MaintenanceEvent:
    event_id: str
    machine_id: str
    timestamp: datetime
    event_type: str = "tool_replacement"
    description: str = "Scheduled tool replacement"
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if self.schema_version != "1.0" or not self.event_id or not self.machine_id:
            raise ValueError("invalid maintenance event identity or schema")
        if self.event_type != "tool_replacement":
            raise ValueError("unsupported maintenance event_type")
        _utc(self.timestamp)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MaintenanceEvent":
        if data.get("schema_version") != "1.0":
            raise ValueError("unsupported maintenance schema_version")
        return cls(event_id=str(data["event_id"]), machine_id=str(data["machine_id"]),
                   timestamp=_utc(data["timestamp"]), event_type=str(data["event_type"]),
                   description=str(data["description"]))

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "timestamp": _timestamp(self.timestamp)}


@dataclass(frozen=True, slots=True)
class PredictionEvent:
    prediction_id: str
    event_id: str
    machine_id: str
    timestamp: datetime
    model_version: str
    failure_probability: float
    predicted_failure: bool
    threshold: float
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if self.schema_version != "1.0" or not self.prediction_id or not self.event_id or not self.machine_id:
            raise ValueError("invalid prediction event identity or schema")
        if not self.model_version:
            raise ValueError("model_version is required")
        _utc(self.timestamp)
        if not 0 <= self.failure_probability <= 1:
            raise ValueError("failure_probability must be in [0, 1]")
        if not 0 <= self.threshold <= 1:
            raise ValueError("threshold must be in [0, 1]")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PredictionEvent":
        if data.get("schema_version") != "1.0":
            raise ValueError("unsupported prediction schema_version")
        return cls(prediction_id=str(data["prediction_id"]), event_id=str(data["event_id"]),
                   machine_id=str(data["machine_id"]), timestamp=_utc(data["timestamp"]),
                   model_version=str(data["model_version"]),
                   failure_probability=float(data["failure_probability"]),
                   predicted_failure=bool(data["predicted_failure"]),
                   threshold=float(data["threshold"]))

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["timestamp"] = _timestamp(self.timestamp)
        return result


Event = TypeVar("Event", TelemetryEvent, MaintenanceEvent, PredictionEvent)


def encode_event(event: Any) -> bytes:
    return json.dumps(event.to_dict(), separators=(",", ":")).encode("utf-8")


def decode_telemetry(payload: bytes) -> TelemetryEvent:
    return TelemetryEvent.from_dict(json.loads(payload))
