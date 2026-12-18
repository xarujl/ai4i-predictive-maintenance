"""Feast definitions; offline materialization input is produced by dbt exports."""

from datetime import timedelta

from feast import Entity, FeatureView, Field, FileSource
from feast.types import Float32, Int64, String

machine = Entity(name="machine_id", join_keys=["machine_id"], description="Virtual equipment")
source = FileSource(
    name="machine_features_source",
    path="data/feast/offline/machine_features.parquet",
    timestamp_field="event_timestamp",
)
machine_features = FeatureView(
    name="machine_features",
    entities=[machine],
    ttl=timedelta(days=3650),
    schema=[
        Field(name="air_temperature", dtype=Float32),
        Field(name="process_temperature", dtype=Float32),
        Field(name="rotational_speed", dtype=Int64),
        Field(name="torque", dtype=Float32),
        Field(name="tool_wear", dtype=Int64),
        Field(name="temperature_delta", dtype=Float32),
        Field(name="mechanical_power", dtype=Float32),
        Field(name="wear_torque", dtype=Float32),
        Field(name="product_type", dtype=String),
    ],
    source=source,
    online=True,
    tags={"feature_set": "ai4i-baseline-v1"},
)
