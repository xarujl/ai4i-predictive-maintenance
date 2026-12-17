"""Recreate and export the selected CatBoost baseline offline.

Run from the repository root with the pinned project requirements installed.
The Streamlit application only loads the resulting artifact; it never trains.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from sklearn.model_selection import train_test_split


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data/raw/ai4i2020.csv"
MODEL_DIR = ROOT / "models"
FEATURES = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
    "temperature_delta",
    "mechanical_power",
    "wear_torque",
]


def main() -> None:
    if not DATA_PATH.is_file():
        raise FileNotFoundError(f"Training dataset not found: {DATA_PATH}")
    df = pd.read_csv(DATA_PATH)
    y = df["Machine failure"]
    train_val_idx, _test_idx = train_test_split(
        df.index, test_size=0.20, random_state=42, stratify=y
    )
    train_idx, _validation_idx = train_test_split(
        train_val_idx, test_size=0.20, random_state=42, stratify=y.loc[train_val_idx]
    )

    features = df[[
        "Type",
        "Air temperature [K]",
        "Process temperature [K]",
        "Rotational speed [rpm]",
        "Torque [Nm]",
        "Tool wear [min]",
    ]].copy()
    features["temperature_delta"] = df["Process temperature [K]"] - df["Air temperature [K]"]
    features["mechanical_power"] = df["Torque [Nm]"] * df["Rotational speed [rpm]"] * 2 * np.pi / 60
    features["wear_torque"] = df["Tool wear [min]"] * df["Torque [Nm]"]
    features = features[FEATURES]

    model = CatBoostClassifier(
        iterations=500,
        depth=6,
        learning_rate=0.05,
        random_seed=42,
        verbose=False,
        allow_writing_files=False,
        thread_count=2,
    )
    model.fit(features.loc[train_idx], y.loc[train_idx], cat_features=["Type"])

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODEL_DIR / "catboost_baseline.cbm"
    model.save_model(str(model_path))
    dataset_hash = hashlib.sha256(DATA_PATH.read_bytes()).hexdigest()
    manifest = {
        "model_version": "catboost-baseline-v1",
        "artifact": model_path.name,
        "model_type": "CatBoostClassifier",
        "threshold": 0.30,
        "categorical_features": ["Type"],
        "features": FEATURES,
        "derived_feature_formulas": {
            "temperature_delta": "Process temperature [K] - Air temperature [K]",
            "mechanical_power": "Torque [Nm] * Rotational speed [rpm] * 2*pi / 60",
            "wear_torque": "Tool wear [min] * Torque [Nm]",
        },
        "training_notebook": "notebooks/02_baseline.ipynb",
        "training_script": "scripts/export_baseline.py",
        "training_dataset": "data/raw/ai4i2020.csv",
        "training_dataset_sha256": dataset_hash,
        "split": {"test_size": 0.20, "validation_share_of_train_val": 0.20, "random_state": 42},
        "training_rows": int(len(train_idx)),
        "random_state": 42,
        "model_parameters": {
            "iterations": 500,
            "depth": 6,
            "learning_rate": 0.05,
            "auto_class_weights": None,
            "thread_count": 2,
        },
        "runtime_versions": {
            "python": platform.python_version(),
            "catboost": importlib.metadata.version("catboost"),
            "numpy": importlib.metadata.version("numpy"),
            "pandas": importlib.metadata.version("pandas"),
            "scikit-learn": importlib.metadata.version("scikit-learn"),
        },
    }
    (MODEL_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {model_path} trained on {len(train_idx)} rows")


if __name__ == "__main__":
    main()
