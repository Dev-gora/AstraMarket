-- 0004_platform.sql: profile, holdings, watchlists, data quality, corporate actions, news,
-- model versions and predictions, promotions, historical replay. Old rows are never overwritten.
CREATE TABLE user_profile (
  id                    TEXT PRIMARY KEY CHECK (id = 'main'),
  available_cash_inr    TEXT NOT NULL DEFAULT '0',
  available_cash_usdt   TEXT NOT NULL DEFAULT '0',
  protected_savings     TEXT NOT NULL DEFAULT '0',
  monthly_investment    TEXT,
  risk_tolerance        TEXT NOT NULL DEFAULT 'MEDIUM' CHECK (risk_tolerance IN ('LOW','MEDIUM','HIGH')),
  notes                 TEXT,
  updated_at            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
INSERT OR IGNORE INTO user_profile (id) VALUES ('main');

CREATE TABLE holdings (
  id             TEXT PRIMARY KEY,
  instrument_id  TEXT REFERENCES instruments(id),
  symbol         TEXT NOT NULL,
  name           TEXT NOT NULL DEFAULT '',
  market         TEXT NOT NULL DEFAULT 'IN_STOCK' CHECK (market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  quantity       TEXT NOT NULL CHECK (CAST(quantity AS REAL) > 0),
  avg_cost       TEXT NOT NULL CHECK (CAST(avg_cost AS REAL) > 0),
  bought_on      TEXT,
  notes          TEXT,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_holdings_symbol ON holdings(symbol);

CREATE TABLE watchlists (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL UNIQUE,
  created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE watchlist_items (
  watchlist_id   TEXT NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  added_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (watchlist_id, instrument_id)
);
INSERT OR IGNORE INTO watchlists (id, name) VALUES ('wl_default', 'My Watchlist');

CREATE TABLE data_quality_reports (
  id             TEXT PRIMARY KEY,
  source         TEXT NOT NULL,
  instrument_id  TEXT,
  status         TEXT NOT NULL CHECK (status IN ('OK','WARN','FAILED')),
  rows           INTEGER NOT NULL DEFAULT 0,
  first_date     TEXT,
  last_date      TEXT,
  issues_json    TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(issues_json)),
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_dq_instrument ON data_quality_reports(instrument_id, created_at DESC);

CREATE TABLE corporate_actions (
  id             TEXT PRIMARY KEY,
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  action_type    TEXT NOT NULL CHECK (action_type IN ('DIVIDEND','SPLIT')),
  ex_date        TEXT NOT NULL,
  value          TEXT NOT NULL,
  details_json   TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  source         TEXT NOT NULL,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (instrument_id, action_type, ex_date, value)
);

CREATE TABLE news_items (
  id               TEXT PRIMARY KEY,
  instrument_id    TEXT REFERENCES instruments(id),
  external_id      TEXT NOT NULL,
  title            TEXT NOT NULL,
  publisher        TEXT,
  link             TEXT,
  published_at     TEXT,
  summary          TEXT,
  sentiment_score  REAL,
  sentiment_label  TEXT,
  fetched_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (instrument_id, external_id)
);
CREATE INDEX idx_news_instrument ON news_items(instrument_id, published_at DESC);

CREATE TABLE model_versions (
  id                 TEXT PRIMARY KEY,
  model_key          TEXT NOT NULL,
  market             TEXT NOT NULL CHECK (market IN ('IN_STOCK','CRYPTO')),
  horizon_bars       INTEGER NOT NULL CHECK (horizon_bars > 0),
  algorithm          TEXT NOT NULL,
  version            TEXT NOT NULL,
  status             TEXT NOT NULL DEFAULT 'CANDIDATE' CHECK (status IN ('CANDIDATE','ACTIVE','RETIRED','REJECTED')),
  feature_names_json TEXT NOT NULL CHECK (json_valid(feature_names_json)),
  params_json        TEXT NOT NULL CHECK (json_valid(params_json)),
  split_json         TEXT NOT NULL CHECK (json_valid(split_json)),
  metrics_json       TEXT NOT NULL CHECK (json_valid(metrics_json)),
  baselines_json     TEXT NOT NULL CHECK (json_valid(baselines_json)),
  artifact_path      TEXT,
  artifact_sha256    TEXT,
  trained_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  notes              TEXT
);
CREATE INDEX idx_model_versions_key ON model_versions(model_key, trained_at DESC);

CREATE TABLE model_predictions (
  id                  TEXT PRIMARY KEY,
  model_version_id    TEXT NOT NULL REFERENCES model_versions(id),
  instrument_id       TEXT NOT NULL REFERENCES instruments(id),
  as_of               TEXT NOT NULL,
  horizon_bars        INTEGER NOT NULL CHECK (horizon_bars > 0),
  up_probability      TEXT NOT NULL CHECK (CAST(up_probability AS REAL) >= 0 AND CAST(up_probability AS REAL) <= 1),
  expected_return_pct TEXT,
  score               TEXT,
  band_pct            TEXT NOT NULL DEFAULT '1.0',
  direction_bias      TEXT NOT NULL CHECK (direction_bias IN ('BULLISH','BEARISH','NEUTRAL')),
  created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (model_version_id, instrument_id, as_of, horizon_bars)
);
CREATE INDEX idx_model_predictions_inst ON model_predictions(instrument_id, as_of DESC);

CREATE TABLE model_promotions (
  id                TEXT PRIMARY KEY,
  model_key         TEXT NOT NULL,
  model_version_id  TEXT NOT NULL REFERENCES model_versions(id),
  decision          TEXT NOT NULL CHECK (decision IN ('PROMOTED','REJECTED')),
  reason_json       TEXT NOT NULL CHECK (json_valid(reason_json)),
  created_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE replay_runs (
  id            TEXT PRIMARY KEY,
  params_json   TEXT NOT NULL CHECK (json_valid(params_json)),
  status        TEXT NOT NULL DEFAULT 'RUNNING' CHECK (status IN ('RUNNING','DONE','PARTIAL','FAILED')),
  summary_json  TEXT,
  created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  finished_at   TEXT
);

CREATE TABLE replay_predictions (
  id                TEXT PRIMARY KEY,
  run_id            TEXT NOT NULL REFERENCES replay_runs(id),
  model_version_id  TEXT NOT NULL REFERENCES model_versions(id),
  instrument_id     TEXT NOT NULL REFERENCES instruments(id),
  symbol            TEXT NOT NULL,
  market            TEXT NOT NULL,
  as_of             TEXT NOT NULL,
  horizon_bars      INTEGER NOT NULL CHECK (horizon_bars > 0),
  direction_bias    TEXT NOT NULL CHECK (direction_bias IN ('BULLISH','BEARISH','NEUTRAL')),
  up_probability    TEXT,
  confidence        TEXT,
  entry             TEXT NOT NULL,
  stop              TEXT NOT NULL,
  target            TEXT NOT NULL,
  actual_outcome    TEXT NOT NULL CHECK (actual_outcome IN ('WIN','LOSS','NEUTRAL')),
  exit_reason       TEXT NOT NULL CHECK (exit_reason IN ('TARGET_HIT','STOP_HIT','HORIZON_ENDED')),
  actual_return_pct TEXT,
  net_return_pct    TEXT,
  mfe_pct           TEXT,
  mae_pct           TEXT,
  details_json      TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  created_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_replay_predictions_run ON replay_predictions(run_id);
CREATE INDEX idx_replay_predictions_inst ON replay_predictions(instrument_id, as_of DESC);

CREATE TRIGGER model_predictions_no_update BEFORE UPDATE ON model_predictions
BEGIN SELECT RAISE(ABORT, 'model predictions are never overwritten'); END;
CREATE TRIGGER model_predictions_no_delete BEFORE DELETE ON model_predictions
BEGIN SELECT RAISE(ABORT, 'model predictions are never deleted'); END;
CREATE TRIGGER replay_predictions_no_update BEFORE UPDATE ON replay_predictions
BEGIN SELECT RAISE(ABORT, 'replay predictions are never overwritten'); END;
CREATE TRIGGER replay_predictions_no_delete BEFORE DELETE ON replay_predictions
BEGIN SELECT RAISE(ABORT, 'replay predictions are never deleted'); END;
CREATE TRIGGER model_promotions_no_update BEFORE UPDATE ON model_promotions
BEGIN SELECT RAISE(ABORT, 'promotion log is append-only'); END;
CREATE TRIGGER model_promotions_no_delete BEFORE DELETE ON model_promotions
BEGIN SELECT RAISE(ABORT, 'promotion log is append-only'); END;
CREATE TRIGGER model_versions_no_delete BEFORE DELETE ON model_versions
BEGIN SELECT RAISE(ABORT, 'model versions are never deleted'); END;
