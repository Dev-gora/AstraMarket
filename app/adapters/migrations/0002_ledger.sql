-- 0002_ledger.sql: never-overwritten predictions, snapshots, events, recommendations, outcomes
CREATE TABLE predictions (
  id                      TEXT PRIMARY KEY,
  context                 TEXT NOT NULL DEFAULT 'LIVE' CHECK (context IN ('LIVE','BACKTEST','REPLAY','SHADOW')),
  kind                    TEXT NOT NULL CHECK (kind IN ('RECOMMENDATION','MODEL_FORECAST')),
  instrument_id           TEXT NOT NULL REFERENCES instruments(id),
  market                  TEXT NOT NULL CHECK (market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  timeframe               TEXT NOT NULL,
  horizon_bars            INTEGER NOT NULL CHECK (horizon_bars > 0),
  horizon_label           TEXT NOT NULL,
  as_of                   TEXT NOT NULL,
  created_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  valid_from              TEXT NOT NULL,
  valid_until             TEXT,
  eval_due_at             TEXT NOT NULL,
  band_pct                TEXT NOT NULL,
  label                   TEXT,
  direction_bias          TEXT CHECK (direction_bias IS NULL OR direction_bias IN ('BULLISH','NEUTRAL','BEARISH')),
  composite_score         TEXT,
  confidence              TEXT,
  model_id                TEXT,
  source_run_id           TEXT,
  source_run_type         TEXT CHECK (source_run_type IS NULL OR source_run_type IN ('SCAN','BACKTEST','REPLAY','MANUAL')),
  supersedes_prediction_id TEXT REFERENCES predictions(id),
  supersede_reason        TEXT,
  created_by              TEXT NOT NULL DEFAULT 'SYSTEM' CHECK (created_by IN ('SYSTEM','USER','SCHEDULE')),
  CHECK (kind <> 'RECOMMENDATION' OR horizon_label IN ('SWING','MEDIUM','SHORT','LONG')),
  CHECK (kind <> 'MODEL_FORECAST' OR model_id IS NOT NULL),
  CHECK (supersedes_prediction_id IS NULL OR supersedes_prediction_id <> id)
);
CREATE INDEX idx_predictions_due ON predictions(eval_due_at) WHERE kind = 'RECOMMENDATION';
CREATE INDEX idx_predictions_instrument ON predictions(instrument_id, context, created_at DESC);

CREATE TABLE prediction_snapshots (
  prediction_id       TEXT PRIMARY KEY REFERENCES predictions(id),
  snapshot_version    TEXT NOT NULL,
  payload_json        TEXT NOT NULL CHECK (json_valid(payload_json)),
  payload_sha256      TEXT NOT NULL,
  prev_snapshot_sha256 TEXT,
  created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_snapshots_prev ON prediction_snapshots(prev_snapshot_sha256);

CREATE TABLE prediction_events (
  id             TEXT PRIMARY KEY,
  prediction_id  TEXT NOT NULL REFERENCES predictions(id),
  event_type     TEXT NOT NULL CHECK (event_type IN
                  ('CREATED','ACTIVATED','TRIGGERED','INVALIDATED','SUPERSEDED','EXPIRED',
                   'HORIZON_ENDED','SCORED','VOIDED','CLOSED','CORRECTED')),
  event_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  effective_at   TEXT NOT NULL,
  details_json   TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  created_by     TEXT NOT NULL DEFAULT 'SYSTEM'
);
CREATE INDEX idx_pred_events_pred ON prediction_events(prediction_id, event_at);

CREATE TABLE prediction_status (
  prediction_id  TEXT PRIMARY KEY REFERENCES predictions(id),
  status         TEXT NOT NULL CHECK (status IN
                  ('ACTIVE','TRIGGERED','SCORED','SUPERSEDED','INVALIDATED','EXPIRED','VOID','CLOSED')),
  last_event_id  TEXT REFERENCES prediction_events(id),
  updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  instrument_id  TEXT,
  timeframe      TEXT,
  horizon_label  TEXT,
  kind           TEXT
);
CREATE UNIQUE INDEX uq_prediction_status_active
  ON prediction_status(instrument_id, timeframe, horizon_label, kind)
  WHERE status = 'ACTIVE' AND kind = 'RECOMMENDATION';

CREATE TABLE recommendations (
  prediction_id          TEXT PRIMARY KEY REFERENCES predictions(id),
  instrument_id          TEXT NOT NULL REFERENCES instruments(id),
  label                  TEXT NOT NULL CHECK (label IN
                          ('BUY','BUY MORE','HOLD','PARTIAL SELL','SELL','WATCHLIST','IGNORE','NO TRADE',
                           'DATA_STALE','INSUFFICIENT_DATA','DATA_UNAVAILABLE')),
  sub_labels_json        TEXT CHECK (sub_labels_json IS NULL OR json_valid(sub_labels_json)),
  position_context       TEXT NOT NULL DEFAULT 'NOT_HELD' CHECK (position_context IN ('HELD','NOT_HELD','UNKNOWN')),
  position_source        TEXT CHECK (position_source IS NULL OR position_source IN ('PAPER','REAL_FLAG','EXISTING_INVESTMENT','NONE')),
  reason_codes_json      TEXT NOT NULL CHECK (json_valid(reason_codes_json)),
  matched_rule_id        TEXT,
  composite_score_raw    TEXT,
  composite_score        TEXT,
  confidence             TEXT,
  confidence_parts_json  TEXT CHECK (confidence_parts_json IS NULL OR json_valid(confidence_parts_json)),
  module_scores_json     TEXT NOT NULL CHECK (json_valid(module_scores_json)),
  weights_used_json      TEXT NOT NULL CHECK (json_valid(weights_used_json)),
  settings_snapshot_id   TEXT,
  entry_price            TEXT,
  entry_zone_low         TEXT,
  entry_zone_high        TEXT,
  trigger_price          TEXT,
  trigger_rule           TEXT,
  stop_price             TEXT,
  stop_method            TEXT,
  stop_distance_pct      TEXT,
  target_1               TEXT,
  target_2               TEXT,
  rr_t1                  TEXT,
  rr_primary             TEXT,
  r_unit                 TEXT,
  suggested_units        TEXT,
  position_value         TEXT,
  max_loss               TEXT,
  risk_pct               TEXT,
  costs_estimate         TEXT,
  risk_plan_json         TEXT NOT NULL CHECK (json_valid(risk_plan_json)),
  limits_check_json      TEXT CHECK (limits_check_json IS NULL OR json_valid(limits_check_json)),
  evidence_json          TEXT NOT NULL CHECK (json_valid(evidence_json)),
  invalidation_json      TEXT NOT NULL CHECK (json_valid(invalidation_json)),
  explanation_text       TEXT NOT NULL,
  explanation_version    TEXT NOT NULL,
  created_at             TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  CHECK (label NOT IN ('BUY','BUY MORE') OR (stop_price IS NOT NULL AND target_2 IS NOT NULL AND rr_primary IS NOT NULL))
);
CREATE INDEX idx_recommendations_instrument ON recommendations(instrument_id, created_at DESC);
CREATE INDEX idx_recommendations_label ON recommendations(label, created_at DESC);

CREATE TABLE outcomes (
  id                   TEXT PRIMARY KEY,
  prediction_id        TEXT NOT NULL REFERENCES predictions(id),
  kind                 TEXT NOT NULL DEFAULT 'FINAL' CHECK (kind IN ('FINAL','PARTIAL_T1','COUNTERFACTUAL')),
  evaluated_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  outcome              TEXT NOT NULL CHECK (outcome IN ('WIN','LOSS','NEUTRAL','VOID')),
  status_code          TEXT NOT NULL CHECK (status_code IN
                        ('STOPPED','T1_HIT','T2_HIT','HORIZON_ENDED','SUPERSEDED','EXPIRED',
                         'INVALIDATED','VOID_DATA','TRIGGERED_ONLY')),
  return_pct           TEXT,
  return_r             TEXT,
  mfe_r                TEXT,
  mae_r                TEXT,
  first_touch          TEXT CHECK (first_touch IS NULL OR first_touch IN ('STOP','T1','T2','NONE')),
  benchmark_return_pct TEXT,
  horizon_end_at       TEXT,
  data_delay_bars      INTEGER,
  details_json         TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  UNIQUE (prediction_id, kind)
);
CREATE INDEX idx_outcomes_pred ON outcomes(prediction_id);

CREATE TRIGGER predictions_no_update BEFORE UPDATE ON predictions
BEGIN SELECT RAISE(ABORT, 'predictions are never overwritten'); END;
CREATE TRIGGER predictions_no_delete BEFORE DELETE ON predictions
BEGIN SELECT RAISE(ABORT, 'predictions are never deleted'); END;
CREATE TRIGGER prediction_snapshots_no_update BEFORE UPDATE ON prediction_snapshots
BEGIN SELECT RAISE(ABORT, 'prediction snapshots are immutable'); END;
CREATE TRIGGER prediction_snapshots_no_delete BEFORE DELETE ON prediction_snapshots
BEGIN SELECT RAISE(ABORT, 'prediction snapshots are immutable'); END;
CREATE TRIGGER prediction_events_no_update BEFORE UPDATE ON prediction_events
BEGIN SELECT RAISE(ABORT, 'prediction events are append-only'); END;
CREATE TRIGGER prediction_events_no_delete BEFORE DELETE ON prediction_events
BEGIN SELECT RAISE(ABORT, 'prediction events are append-only'); END;
CREATE TRIGGER outcomes_no_update BEFORE UPDATE ON outcomes
BEGIN SELECT RAISE(ABORT, 'outcomes are append-only'); END;
CREATE TRIGGER outcomes_no_delete BEFORE DELETE ON outcomes
BEGIN SELECT RAISE(ABORT, 'outcomes are append-only'); END;
CREATE TRIGGER recommendations_no_update BEFORE UPDATE ON recommendations
BEGIN SELECT RAISE(ABORT, 'recommendations are append-only'); END;
CREATE TRIGGER recommendations_no_delete BEFORE DELETE ON recommendations
BEGIN SELECT RAISE(ABORT, 'recommendations are append-only'); END;
