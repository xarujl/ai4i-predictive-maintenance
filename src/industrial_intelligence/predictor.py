"""CatBoost inference using the exported baseline artifact and manifest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier

from .schemas import Prediction, TelemetryEvent


RAW_FEATURES = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]
EXPECTED_FEATURES = RAW_FEATURES + ["temperature_delta", "mechanical_power", "wear_torque"]


class Predictor:
    """Load CatBoost once and predict failure risk for telemetry events."""

    def __init__(self, model_path: str | Path, manifest_path: str | Path):
        self.model_path = Path(model_path)
        self.manifest_path = Path(manifest_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"CatBoost model not found: {self.model_path}")
        if not self.manifest_path.is_file():
            raise FileNotFoundError(f"Model manifest not found: {self.manifest_path}")
        self.manifest: dict[str, Any] = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if self.manifest.get("features") != EXPECTED_FEATURES:
            raise ValueError("Manifest feature names/order do not match the baseline")
        if self.manifest.get("categorical_features") != ["Type"]:
            raise ValueError("Manifest must declare Type as the categorical feature")
        threshold = self.manifest.get("threshold")
        if not isinstance(threshold, (int, float)) or not 0 <= threshold <= 1:
            raise ValueError("Manifest threshold must be in [0, 1]")
        self.model = CatBoostClassifier()
        self.model.load_model(str(self.model_path))
        if list(self.model.feature_names_) != EXPECTED_FEATURES:
            raise ValueError("Model feature names/order do not match the baseline")
        self.threshold = float(threshold)
        self.model_version = str(self.manifest["model_version"])

    def prepare_features(self, event: TelemetryEvent) -> pd.DataFrame:
        """Validate event and create one-row DataFrame in training column order."""
        event.validate()
        telemetry = event.telemetry
        row = {
            "Type": event.product_type,
            "Air temperature [K]": telemetry["air_temperature_K"],
            "Process temperature [K]": telemetry["process_temperature_K"],
            "Rotational speed [rpm]": telemetry["rotational_speed_rpm"],
            "Torque [Nm]": telemetry["torque_Nm"],
            "Tool wear [min]": telemetry["tool_wear_min"],
        }
        row["temperature_delta"] = row["Process temperature [K]"] - row["Air temperature [K]"]
        row["mechanical_power"] = row["Torque [Nm]"] * row["Rotational speed [rpm]"] * 2 * np.pi / 60
        row["wear_torque"] = row["Tool wear [min]"] * row["Torque [Nm]"]
        return pd.DataFrame([row], columns=EXPECTED_FEATURES)

    def predict(self, event: TelemetryEvent) -> Prediction:
        features = self.prepare_features(event)
        probability = float(self.model.predict_proba(features)[0, 1])
        if not 0 <= probability <= 1:
            raise RuntimeError(f"CatBoost returned invalid probability: {probability}")
        return Prediction(
            event_id=event.event_id,
            machine_id=event.machine_id,
            model_version=self.model_version,
            failure_probability=probability,
            threshold=self.threshold,
            predicted_failure=probability >= self.threshold,
        )
