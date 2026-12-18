CREATE TABLE IF NOT EXISTS machines (
  machine_id TEXT PRIMARY KEY,
  product_type CHAR(1) NOT NULL CHECK (product_type IN ('L', 'M', 'H')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS telemetry (
  event_id TEXT PRIMARY KEY,
  machine_id TEXT NOT NULL REFERENCES machines(machine_id),
  sequence_no BIGINT NOT NULL CHECK (sequence_no > 0),
  event_time TIMESTAMPTZ NOT NULL,
  air_temperature DOUBLE PRECISION NOT NULL,
  process_temperature DOUBLE PRECISION NOT NULL,
  rotational_speed INTEGER NOT NULL,
  torque DOUBLE PRECISION NOT NULL,
  tool_wear SMALLINT NOT NULL CHECK (tool_wear BETWEEN 0 AND 253),
  UNIQUE (machine_id, sequence_no)
);
CREATE INDEX IF NOT EXISTS telemetry_machine_time_idx ON telemetry(machine_id, event_time DESC);
CREATE INDEX IF NOT EXISTS telemetry_time_idx ON telemetry(event_time DESC);
CREATE TABLE IF NOT EXISTS maintenance_events (
  event_id TEXT PRIMARY KEY,
  machine_id TEXT NOT NULL REFERENCES machines(machine_id),
  event_time TIMESTAMPTZ NOT NULL,
  event_type TEXT NOT NULL,
  description TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS maintenance_machine_time_idx ON maintenance_events(machine_id, event_time DESC);
CREATE TABLE IF NOT EXISTS predictions (
  prediction_id TEXT PRIMARY KEY,
  event_id TEXT NOT NULL REFERENCES telemetry(event_id),
  machine_id TEXT NOT NULL REFERENCES machines(machine_id),
  event_time TIMESTAMPTZ NOT NULL,
  model_version TEXT NOT NULL,
  failure_probability DOUBLE PRECISION NOT NULL CHECK (failure_probability BETWEEN 0 AND 1),
  predicted_failure BOOLEAN NOT NULL,
  threshold DOUBLE PRECISION NOT NULL CHECK (threshold BETWEEN 0 AND 1),
  UNIQUE (event_id, model_version)
);
CREATE INDEX IF NOT EXISTS predictions_machine_time_idx ON predictions(machine_id, event_time DESC);
