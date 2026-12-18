"""Deterministic virtual fleet simulator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import time

import numpy as np

from app.contracts import MaintenanceEvent, Telemetry, TelemetryEvent


@dataclass
class Machine:
    machine_id: str
    product_type: str
    rng: np.random.Generator
    tool_wear: int = 0
    sequence_no: int = 0
    needs_reset: bool = False


class FleetSimulator:
    def __init__(self, machine_count: int = 100, seed: int = 42,
                 start_time: datetime | None = None) -> None:
        if machine_count < 1:
            raise ValueError("machine_count must be positive")
        self.timestamp = start_time or datetime.now(timezone.utc).replace(second=0, microsecond=0)
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() != timedelta(0):
            raise ValueError("start_time must be UTC")
        seed_sequence = np.random.SeedSequence(seed)
        streams = seed_sequence.spawn(machine_count)
        product_types = (["L"] * round(machine_count * 0.6)
                         + ["M"] * round(machine_count * 0.3))
        product_types = (product_types + ["H"] * machine_count)[:machine_count]
        self.machines = [Machine(f"M-{i + 1:04d}", product_types[i],
                                 np.random.default_rng(streams[i]))
                         for i in range(machine_count)]
        self._event_no = 0
        self._maintenance_no = 0

    def step(self) -> tuple[list[TelemetryEvent], list[MaintenanceEvent]]:
        events: list[TelemetryEvent] = []
        maintenance: list[MaintenanceEvent] = []
        timestamp = self.timestamp
        for machine in self.machines:
            if machine.needs_reset:
                machine.tool_wear = 0
                machine.needs_reset = False
            rng = machine.rng
            machine.sequence_no += 1
            machine.tool_wear = min(253, machine.tool_wear + int(rng.integers(1, 6)))
            air = float(rng.normal(300.0, 2.0))
            process = air + float(rng.normal(10.0, 1.5))
            speed = int(np.clip(rng.normal(1500, 120), 1000, 3000))
            torque = float(np.clip(rng.normal(40, 8), 3, 80))
            self._event_no += 1
            events.append(TelemetryEvent(
                event_id=f"evt_{self._event_no:012d}", machine_id=machine.machine_id,
                sequence_no=machine.sequence_no, timestamp=timestamp,
                product_type=machine.product_type,
                telemetry=Telemetry(air, process, speed, torque, machine.tool_wear),
            ))
            if machine.tool_wear == 253:
                self._maintenance_no += 1
                maintenance.append(MaintenanceEvent(
                    event_id=f"mnt_{self._maintenance_no:012d}",
                    machine_id=machine.machine_id, timestamp=timestamp,
                ))
                machine.needs_reset = True
        self.timestamp += timedelta(minutes=1)
        return events, maintenance


def run() -> None:
    from app.kafka import publish
    from app.settings import settings

    fleet = FleetSimulator(settings.machine_count, settings.seed)
    interval = 1 / max(settings.simulator_steps_per_second, 0.01)
    while True:
        telemetry, maintenance = fleet.step()
        for event in telemetry:
            publish(settings.telemetry_topic, event.machine_id, event)
        for event in maintenance:
            publish(settings.maintenance_topic, event.machine_id, event)
        time.sleep(interval)


if __name__ == "__main__":
    run()
