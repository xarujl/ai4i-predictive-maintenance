"""Streamlit dashboard for the local predictive-maintenance prototype."""

from __future__ import annotations

from collections import deque
from datetime import datetime
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from industrial_intelligence.predictor import Predictor
from industrial_intelligence.simulation import MACHINE_COUNT, Simulator


ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models/catboost_baseline.cbm"
MANIFEST_PATH = ROOT / "models/manifest.json"
HISTORY_LIMIT = 500


@st.cache_resource
def load_predictor() -> Predictor:
    return Predictor(MODEL_PATH, MANIFEST_PATH)


def reset_session(seed: int) -> None:
    start = datetime.fromisoformat(os.getenv("SIMULATION_START_TIME", "2026-01-01T00:00:00+00:00"))
    st.session_state.simulator = Simulator(seed=seed, start_time=start)
    st.session_state.active_seed = seed
    st.session_state.history = deque(maxlen=HISTORY_LIMIT)
    st.session_state.latest_by_machine = {}


st.set_page_config(page_title="Industrial Intelligence Platform", layout="wide")

try:
    predictor = load_predictor()
except (FileNotFoundError, ValueError, KeyError) as exc:
    st.error(f"Не удалось загрузить модель: {exc}")
    st.stop()

if "simulator" not in st.session_state:
    reset_session(int(os.getenv("SIMULATION_SEED", "42")))

with st.sidebar:
    st.header("Управление симуляцией")
    st.metric("Активный seed", st.session_state.active_seed)
    requested_seed = st.number_input("Seed для сброса", min_value=0, max_value=2**31 - 1,
                                     value=int(st.session_state.active_seed), step=1)
    step_clicked = st.button("Симулировать один шаг", type="primary", use_container_width=True)
    reset_clicked = st.button("Сбросить симуляцию", use_container_width=True)

if reset_clicked:
    reset_session(int(requested_seed))
elif step_clicked:
    generated_events = st.session_state.simulator.step()
    predictions = [predictor.predict(event) for event in generated_events]
    for event, prediction in zip(generated_events, predictions, strict=True):
        event_dict = event.to_dict()
        prediction_dict = prediction.to_dict()
        st.session_state.history.append({"event": event_dict, "prediction": prediction_dict})
        st.session_state.latest_by_machine[event.machine_id] = {
            "event": event_dict,
            "prediction": prediction_dict,
        }

simulator: Simulator = st.session_state.simulator
latest = st.session_state.latest_by_machine
current_timestamp = (simulator.current_time.replace(microsecond=0).isoformat().replace("+00:00", "Z")
                     if simulator.total_events == 0 else
                     next(reversed(latest.values()))["event"]["timestamp"])
high_risk_count = sum(
    item["prediction"]["predicted_failure"] for item in latest.values()
)

metric_cols = st.columns(4)
metric_cols[0].metric("Станков", MACHINE_COUNT)
metric_cols[1].metric("Виртуальное время", current_timestamp)
metric_cols[2].metric("Событий создано", simulator.total_events)
metric_cols[3].metric("Высокий прогнозируемый риск", high_risk_count)
st.caption(f"Модель: {predictor.model_version} · порог: {predictor.threshold:.2f} · seed: {simulator.seed}")

rows = []
for machine in simulator.machines.values():
    result = latest.get(machine.machine_id)
    prediction = result["prediction"] if result else {}
    rows.append({
        "machine_id": machine.machine_id,
        "product_type": machine.product_type,
        "air_temperature_K": round(machine.air_temperature_K, 2),
        "process_temperature_K": round(machine.process_temperature_K, 2),
        "rotational_speed_rpm": machine.rotational_speed_rpm,
        "torque_Nm": round(machine.torque_Nm, 2),
        "tool_wear_min": machine.tool_wear_min,
        "failure_probability": prediction.get("failure_probability"),
        "predicted_failure": prediction.get("predicted_failure"),
        "operational_status": machine.operational_status,
    })
table = pd.DataFrame(rows)

st.subheader("Состояние оборудования")

chart_left, chart_right = st.columns(2)
with chart_left:
    st.subheader("Распределение вероятностей отказа")
    probabilities = table["failure_probability"].dropna()
    if not probabilities.empty:
        st.bar_chart(probabilities.reset_index(drop=True), y_label="Вероятность")
    else:
        st.info("Нажмите «Симулировать один шаг», чтобы получить первые прогнозы.")

with chart_right:
    st.subheader("Температура процесса по истории")
    temperature_history = [
        {"timestamp": item["event"]["timestamp"], "process_temperature_K": item["event"]["telemetry"]["process_temperature_K"]}
        for item in st.session_state.history
    ]
    if temperature_history:
        chart_data = pd.DataFrame(temperature_history)
        st.line_chart(chart_data, x="timestamp", y="process_temperature_K", y_label="K")
    else:
        st.info("История появится после симуляции первого шага.")

st.subheader("Последние события и прогнозы")
if st.session_state.history:
    history_rows = []
    for item in reversed(st.session_state.history):
        event = item["event"]
        prediction = item["prediction"]
        history_rows.append({
            "timestamp": event["timestamp"],
            "machine_id": event["machine_id"],
            "sequence_no": event["sequence_no"],
            "tool_wear_min": event["telemetry"]["tool_wear_min"],
            "failure_probability": prediction["failure_probability"],
            "predicted_failure": prediction["predicted_failure"],
        })
    st.dataframe(pd.DataFrame(history_rows[:20]), use_container_width=True, hide_index=True)
    st.caption(f"В истории {len(st.session_state.history)} из максимум {HISTORY_LIMIT} записей за эту сессию.")
else:
    st.info("История пока пуста.")
