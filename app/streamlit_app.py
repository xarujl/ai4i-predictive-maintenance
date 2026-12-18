"""Operational and analytics dashboard; performs read-only bounded queries."""

import pandas as pd
import streamlit as st

from app.database import connect

st.set_page_config(page_title="Industrial Intelligence", layout="wide")
st.title("Industrial Intelligence Platform")
page = st.sidebar.radio("Раздел", ["Overview", "Equipment", "Analytics", "ML Center"])


def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    with connect() as conn:
        cursor = conn.execute(sql, params)
        return pd.DataFrame(cursor.fetchall(), columns=[column.name for column in cursor.description])


try:
    if page == "Overview":
        c1, c2, c3 = st.columns(3)
        c1.metric("Станки", query("SELECT count(*) AS n FROM machines")["n"][0])
        c2.metric("Измерения", query("SELECT count(*) AS n FROM telemetry")["n"][0])
        c3.metric("Предупреждения", query("SELECT count(*) AS n FROM predictions WHERE predicted_failure")["n"][0])
        st.subheader("Последние предупреждения")
        st.dataframe(query("SELECT machine_id,event_time,failure_probability,model_version FROM predictions ORDER BY event_time DESC LIMIT 100"), use_container_width=True)
        st.caption("Предсказания не являются фактической разметкой отказов.")
    elif page == "Equipment":
        machines = query("SELECT machine_id FROM machines ORDER BY machine_id")
        if not machines.empty:
            machine = st.selectbox("Станок", machines.machine_id.tolist())
            st.dataframe(query("""SELECT event_time,air_temperature,process_temperature,rotational_speed,torque,tool_wear
              FROM telemetry WHERE machine_id=%s ORDER BY event_time DESC LIMIT 500""", (machine,)), use_container_width=True)
            st.dataframe(query("SELECT event_time,failure_probability,predicted_failure,model_version FROM predictions WHERE machine_id=%s ORDER BY event_time DESC LIMIT 100", (machine,)), use_container_width=True)
    elif page == "Analytics":
        data = query("""SELECT date_trunc('hour',event_time) AS hour, avg(air_temperature) AS air_temperature,
          avg(torque) AS torque, avg(rotational_speed) AS speed FROM telemetry
          WHERE event_time > now() - interval '7 days' GROUP BY 1 ORDER BY 1 LIMIT 1000""")
        if not data.empty:
            st.line_chart(data.set_index("hour"))
        st.dataframe(query("SELECT machine_id,count(*) AS events,max(tool_wear) AS max_wear FROM telemetry GROUP BY machine_id ORDER BY events DESC LIMIT 100"))
    else:
        st.subheader("Model operations")
        st.write({"active_model": "Set MODEL_VERSION and MODEL_PATH in the predictor environment",
                  "feature_set": "ai4i-baseline-v1", "promotion": "Manual only"})
        st.dataframe(query("SELECT model_version,count(*) AS predictions,avg(failure_probability) AS mean_probability FROM predictions GROUP BY model_version ORDER BY model_version"))
except Exception as exc:
    st.warning(f"Хранилище пока недоступно: {exc}")
