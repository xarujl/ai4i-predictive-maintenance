"""Online/offline feature definitions with strict event-time semantics."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta
import math

from app.contracts import TelemetryEvent

BASELINE_FEATURES = [
    "product_type", "air_temperature", "process_temperature", "rotational_speed",
    "torque", "tool_wear", "temperature_delta", "mechanical_power", "wear_torque",
]


def current_features(event: TelemetryEvent) -> dict[str, float | int | str]:
    t = event.telemetry
    features: dict[str, float | int | str] = {
        "product_type": event.product_type,
        "air_temperature": t.air_temperature,
        "process_temperature": t.process_temperature,
        "rotational_speed": t.rotational_speed,
        "torque": t.torque,
        "tool_wear": t.tool_wear,
        "temperature_delta": t.process_temperature - t.air_temperature,
        "mechanical_power": t.torque * t.rotational_speed * 2 * math.pi / 60,
        "wear_torque": t.tool_wear * t.torque,
    }
    if list(features) != BASELINE_FEATURES:
        raise RuntimeError("feature manifest order mismatch")
    return features


@dataclass(frozen=True)
class FeatureSnapshot:
    features: dict[str, float | int | str]
    history_count_15m: int
    complete_15m: bool


class OnlineFeatureEngine:
    """Rolling values only use observations strictly before the current event."""

    def __init__(self, history_minutes: int = 15) -> None:
        if history_minutes < 1:
            raise ValueError("history_minutes must be positive")
        self.window = timedelta(minutes=history_minutes)
        self._history: dict[str, deque[TelemetryEvent]] = defaultdict(deque)
        self._last_key: dict[str, tuple[datetime, int]] = {}

    def transform(self, event: TelemetryEvent) -> FeatureSnapshot:
        history = self._history[event.machine_id]
        timestamp = event.timestamp
        key = (timestamp, event.sequence_no)
        if event.machine_id in self._last_key and key < self._last_key[event.machine_id]:
            raise ValueError("events must be ordered by timestamp and sequence_no")
        cutoff = timestamp - self.window
        while history and history[0].timestamp < cutoff:
            history.popleft()
        prior = [row for row in history if row.timestamp < timestamp]
        snap = current_features(event)
        snap.update({
            "avg_torque_5m": self._mean(prior, timestamp - timedelta(minutes=5), "torque"),
            "max_temperature_5m": self._max_temp(prior, timestamp - timedelta(minutes=5)),
            "avg_speed_5m": self._mean(prior, timestamp - timedelta(minutes=5), "rotational_speed"),
            "avg_torque_15m": self._mean(prior, cutoff, "torque"),
            "max_temperature_15m": self._max_temp(prior, cutoff),
            "wear_rate_5m": self._wear_rate(prior, timestamp - timedelta(minutes=5)),
        })
        history.append(event)
        self._last_key[event.machine_id] = key
        return FeatureSnapshot(snap, len(prior), len(prior) >= 15)

    @staticmethod
    def _mean(rows: list[TelemetryEvent], since: datetime, field: str) -> float | None:
        values = [float(getattr(row.telemetry, field)) for row in rows if row.timestamp >= since]
        return sum(values) / len(values) if values else None

    @staticmethod
    def _max_temp(rows: list[TelemetryEvent], since: datetime) -> float | None:
        values = [row.telemetry.process_temperature for row in rows if row.timestamp >= since]
        return float(max(values)) if values else None

    @staticmethod
    def _wear_rate(rows: list[TelemetryEvent], since: datetime) -> float | None:
        values = [row for row in rows if row.timestamp >= since]
        if len(values) < 2:
            return None
        elapsed = (values[-1].timestamp - values[0].timestamp).total_seconds() / 60
        if elapsed <= 0 or values[-1].telemetry.tool_wear < values[0].telemetry.tool_wear:
            return None
        return (values[-1].telemetry.tool_wear - values[0].telemetry.tool_wear) / elapsed
