"""Deterministic virtual machine and telemetry simulation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

from .schemas import SCHEMA_VERSION, TelemetryEvent


MACHINE_COUNT = 100
TOOL_WEAR_MAX = 253
STEP_INTERVAL = timedelta(minutes=1)


@dataclass
class MachineState:
    machine_id: str
    product_type: str
    air_temperature_K: float
    process_temperature_K: float
    rotational_speed_rpm: int
    torque_Nm: float
    tool_wear_min: int
    sequence_no: int = 0
    operational_status: str = "running"
    rng: np.random.Generator = field(repr=False, compare=False, default=None)


class Simulator:
    """Simulate 100 independent machines with one-minute virtual steps."""

    def __init__(self, seed: int = 42, start_time: datetime | None = None, machine_count: int = MACHINE_COUNT):
        if machine_count != MACHINE_COUNT:
            raise ValueError(f"The prototype simulates exactly {MACHINE_COUNT} machines")
        self.seed = int(seed)
        self.current_time = start_time or datetime(2026, 1, 1, tzinfo=timezone.utc)
        if self.current_time.tzinfo is None:
            raise ValueError("start_time must be timezone-aware")
        self.current_time = self.current_time.astimezone(timezone.utc)
        self.total_events = 0
        children = np.random.SeedSequence(self.seed).spawn(MACHINE_COUNT)
        self.machines: dict[str, MachineState] = {}
        for index, child in enumerate(children, start=1):
            rng = np.random.default_rng(child)
            machine_id = f"machine-{index:03d}"
            product_type = str(rng.choice(["L", "M", "H"], p=[0.6, 0.3, 0.1]))
            self.machines[machine_id] = MachineState(
                machine_id=machine_id,
                product_type=product_type,
                air_temperature_K=float(np.clip(rng.normal(300.005, 2.0), 295.3, 304.5)),
                process_temperature_K=float(np.clip(rng.normal(310.006, 1.484), 305.7, 313.8)),
                rotational_speed_rpm=int(np.clip(round(rng.normal(1538.776, 179.284)), 1168, 2886)),
                torque_Nm=float(np.clip(rng.normal(39.987, 9.969), 3.8, 76.6)),
                tool_wear_min=int(rng.integers(0, TOOL_WEAR_MAX)),
                rng=rng,
            )

    def step(self) -> list[TelemetryEvent]:
        """Advance the clock once and return one event per machine."""
        timestamp = self.current_time.isoformat(timespec="seconds").replace("+00:00", "Z")
        events: list[TelemetryEvent] = []
        reset_after_event: list[MachineState] = []
        for machine in self.machines.values():
            rng = machine.rng
            machine.air_temperature_K = float(np.clip(machine.air_temperature_K + rng.normal(0, 0.12), 295.3, 304.5))
            machine.process_temperature_K = float(np.clip(machine.process_temperature_K + rng.normal(0, 0.08), 305.7, 313.8))
            machine.rotational_speed_rpm = int(np.clip(round(machine.rotational_speed_rpm + rng.normal(0, 7)), 1168, 2886))
            machine.torque_Nm = float(np.clip(machine.torque_Nm + rng.normal(0, 0.45), 3.8, 76.6))
            machine.sequence_no += 1
            machine.tool_wear_min = min(machine.tool_wear_min + 1, TOOL_WEAR_MAX)
            event = TelemetryEvent(
                schema_version=SCHEMA_VERSION,
                event_id=f"{machine.machine_id}:{machine.sequence_no}",
                machine_id=machine.machine_id,
                sequence_no=machine.sequence_no,
                timestamp=timestamp,
                product_type=machine.product_type,
                telemetry={
                    "air_temperature_K": machine.air_temperature_K,
                    "process_temperature_K": machine.process_temperature_K,
                    "rotational_speed_rpm": machine.rotational_speed_rpm,
                    "torque_Nm": machine.torque_Nm,
                    "tool_wear_min": machine.tool_wear_min,
                },
            )
            event.validate()
            events.append(event)
            if machine.tool_wear_min == TOOL_WEAR_MAX:
                reset_after_event.append(machine)

        # Events retain the boundary reading; service resets the next step's state.
        for machine in reset_after_event:
            machine.tool_wear_min = 0
        self.total_events += len(events)
        self.current_time += STEP_INTERVAL
        return events
