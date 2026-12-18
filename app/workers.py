"""Entrypoints for independent Kafka consumer groups."""

import logging
import json
import time
from datetime import datetime
from uuid import uuid4

import pandas as pd
from catboost import CatBoostClassifier

from app.contracts import MaintenanceEvent, PredictionEvent, TelemetryEvent
from app.database import write_maintenance, write_prediction, write_telemetry
from app.feast_online import FeastOnlineFeatures
from app.features import BASELINE_FEATURES, OnlineFeatureEngine, current_features
from app.kafka import consume_forever, publish
from app.metrics import INFERENCE, start
from app.settings import settings

logging.basicConfig(level=logging.INFO)


def db_writer() -> None:
    start(settings.metrics_port)

    def process(topic: str, data: dict) -> None:
        if topic == settings.telemetry_topic:
            TelemetryEvent.from_dict(data)
            write_telemetry(data)
        else:
            MaintenanceEvent.from_dict(data)
            write_maintenance(data)

    consume_forever("db-writer-v1", [settings.telemetry_topic, settings.maintenance_topic], process)


def prediction_writer() -> None:
    start(settings.metrics_port)

    def process(_topic: str, data: dict) -> None:
        PredictionEvent.from_dict(data)
        write_prediction(data)

    consume_forever("prediction-writer-v1", [settings.predictions_topic], process)


def predictor() -> None:
    start(settings.metrics_port)
    model = CatBoostClassifier()
    model.load_model(settings.model_path)
    manifest_path = settings.model_path.rsplit("/", 1)[0] + "/manifest.json"
    with open(manifest_path, encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)
    expected = list(model.feature_names_)
    if expected != BASELINE_FEATURES or manifest.get("features") != BASELINE_FEATURES:
        raise RuntimeError("Model feature manifest mismatch")
    if manifest.get("model_version") != settings.model_version:
        raise RuntimeError("MODEL_VERSION does not match the approved model manifest")
    if float(manifest.get("threshold", -1)) != settings.prediction_threshold:
        raise RuntimeError("PREDICTION_THRESHOLD does not match the approved model manifest")
    engine = OnlineFeatureEngine()
    online_features = FeastOnlineFeatures()

    def process(_topic: str, data: dict) -> None:
        event = TelemetryEvent.from_dict(data)
        snapshot = engine.transform(event)
        vector = online_features.publish_and_read(event.machine_id, event.timestamp,
                                                  current_features(event))
        frame = pd.DataFrame([[vector[name] for name in expected]], columns=expected)
        with INFERENCE.time():
            probability = float(model.predict_proba(frame)[0, 1])
        prediction = PredictionEvent(
            prediction_id=f"pred_{uuid4().hex}", event_id=event.event_id,
            machine_id=event.machine_id, timestamp=event.timestamp,
            model_version=settings.model_version, failure_probability=probability,
            predicted_failure=probability >= settings.prediction_threshold,
            threshold=settings.prediction_threshold,
        )
        publish(settings.predictions_topic, event.machine_id, prediction)
        # Rolling values are intentionally computed, but not passed to baseline.
        logging.debug("Rolling feature history count=%s", snapshot.history_count_15m)

    consume_forever("ml-predictor-v1", [settings.telemetry_topic], process)
