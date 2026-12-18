"""Feast online feature publishing and retrieval backed by Redis."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from feast import FeatureStore

from app.features import BASELINE_FEATURES


class FeastOnlineFeatures:
    def __init__(self) -> None:
        self.store = FeatureStore(repo_path="feature_repo")
        from feature_repo.features import machine, machine_features

        self.store.apply([machine, machine_features])

    def publish_and_read(self, machine_id: str, event_time: datetime,
                         features: dict[str, float | int | str]) -> dict:
        frame = pd.DataFrame([{
            "machine_id": machine_id,
            "event_timestamp": event_time,
            **{name: features[name] for name in BASELINE_FEATURES},
        }])
        self.store.write_to_online_store("machine_features", frame)
        response = self.store.get_online_features(
            features=[f"machine_features:{name}" for name in BASELINE_FEATURES],
            entity_rows=[{"machine_id": machine_id}],
        ).to_dict()
        result = {name: response[f"machine_features__{name}"][0] for name in BASELINE_FEATURES}
        if any(value is None for value in result.values()):
            raise RuntimeError("Feast returned incomplete online features")
        return result
