"""Train a reviewable candidate from the original AI4I 2020 observations."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import hashlib

import pandas as pd
from catboost import CatBoostClassifier
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split

from app.features import BASELINE_FEATURES


def train(data_path: Path, output: Path, threshold: float = 0.30) -> dict:
    df = pd.read_csv(data_path)
    target = "Machine failure"
    required = {"Type", "Air temperature [K]", "Process temperature [K]",
                "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]", target}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing AI4I columns: {sorted(missing)}")
    X = pd.DataFrame({
        "product_type": df["Type"].astype(str),
        "air_temperature": df["Air temperature [K]"],
        "process_temperature": df["Process temperature [K]"],
        "rotational_speed": df["Rotational speed [rpm]"],
        "torque": df["Torque [Nm]"],
        "tool_wear": df["Tool wear [min]"],
    })
    X["temperature_delta"] = X.process_temperature - X.air_temperature
    X["mechanical_power"] = X.torque * X.rotational_speed * 2 * 3.141592653589793 / 60
    X["wear_torque"] = X.tool_wear * X.torque
    X = X[BASELINE_FEATURES]
    y = df[target].astype(int)
    train_idx, holdout_idx = train_test_split(df.index, test_size=0.2, random_state=42, stratify=y)
    train_idx, val_idx = train_test_split(train_idx, test_size=0.2, random_state=42,
                                          stratify=y.loc[train_idx])
    model = CatBoostClassifier(iterations=500, depth=6, learning_rate=0.05, random_seed=42,
                               verbose=False, allow_writing_files=False, thread_count=2,
                               auto_class_weights="Balanced")
    model.fit(X.loc[train_idx], y.loc[train_idx], cat_features=["product_type"])
    probability = model.predict_proba(X.loc[holdout_idx])[:, 1]
    prediction = probability >= threshold
    metrics = {
        "PR-AUC": float(average_precision_score(y.loc[holdout_idx], probability)),
        "ROC-AUC": float(roc_auc_score(y.loc[holdout_idx], probability)),
        "Precision": float(precision_score(y.loc[holdout_idx], prediction, zero_division=0)),
        "Recall": float(recall_score(y.loc[holdout_idx], prediction, zero_division=0)),
        "F1": float(f1_score(y.loc[holdout_idx], prediction, zero_division=0)),
        "threshold": threshold,
        "validation_rows": int(len(val_idx)),
        "test_rows": int(len(holdout_idx)),
    }
    candidate = output / "candidates" / "ai4i-catboost"
    candidate.mkdir(parents=True, exist_ok=True)
    model_path = candidate / "model.cbm"
    model.save_model(str(model_path))
    manifest = {
        "model_version": "ai4i-catboost-candidate",
        "feature_set": "ai4i-baseline-v1",
        "features": BASELINE_FEATURES,
        "categorical_features": ["product_type"],
        "derived_features": {
            "temperature_delta": "process_temperature - air_temperature",
            "mechanical_power": "torque * rotational_speed * 2*pi / 60",
            "wear_torque": "tool_wear * torque",
        },
        "threshold": threshold,
        "metrics": metrics,
        "dataset": str(data_path),
        "dataset_sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
        "git_commit": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                      text=True, check=False).stdout.strip() or None,
        "confusion_matrix": confusion_matrix(y.loc[holdout_idx], prediction).tolist(),
        "status": "candidate; manual approval required",
    }
    (candidate / "manifest.json").write_text(json.dumps(manifest, indent=2))
    try:
        import mlflow

        mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
        with mlflow.start_run(run_name="ai4i-catboost-candidate"):
            mlflow.log_params({"iterations": 500, "depth": 6, "learning_rate": 0.05,
                               "feature_set": "ai4i-baseline-v1", "threshold": threshold})
            mlflow.log_metrics({k: v for k, v in metrics.items() if isinstance(v, (int, float))})
            mlflow.log_artifact(str(model_path))
            mlflow.log_artifact(str(candidate / "manifest.json"))
    except ImportError:
        print("MLflow is not installed; candidate and manifest were saved locally.")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data/raw/ai4i2020.csv"))
    parser.add_argument("--output", type=Path, default=Path("models"))
    parser.add_argument("--threshold", type=float, default=0.30)
    parser.add_argument("--approve", action="store_true", help="Manually copy candidate to approved model")
    args = parser.parse_args()
    manifest = train(args.data, args.output, args.threshold)
    if args.approve:
        approved = args.output / "approved"
        approved.mkdir(parents=True, exist_ok=True)
        source = args.output / "candidates" / "ai4i-catboost"
        shutil.copy2(source / "model.cbm", approved / "model.cbm")
        manifest["model_version"] = "ai4i-catboost-v1"
        manifest["status"] = "approved by explicit CLI action"
        (approved / "manifest.json").write_text(json.dumps(manifest, indent=2))
        print(f"Approved model copied to {approved}; approval was explicitly requested.")
    else:
        print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
