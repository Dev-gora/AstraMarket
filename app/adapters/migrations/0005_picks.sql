-- 0005_picks.sql: AI Stock Picks engine. Recommendations are permanent records.
-- Old picks are never updated or deleted; changes are appended to pick_updates and pick_outcomes.
CREATE TABLE pick_runs (
  id              TEXT PRIMARY KEY,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  data_as_of      TEXT,
  market_regime   TEXT,
  regime_text     TEXT,
  universe        INTEGER NOT NULL DEFAULT 0,
  analysed        INTEGER NOT NULL DEFAULT 0,
  counts_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(counts_json)),
  scan_run_id     TEXT,
  note            TEXT
);

CREATE TABLE stock_picks (
  id                 TEXT PRIMARY KEY,
  run_id             TEXT NOT NULL REFERENCES pick_runs(id),
  instrument_id      TEXT REFERENCES instruments(id),
  symbol             TEXT NOT NULL,
  name               TEXT NOT NULL,
  sector             TEXT,
  strategy           TEXT NOT NULL,
  categories_json    TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(categories_json)),
  is_best            INTEGER NOT NULL DEFAULT 0,
  action             TEXT NOT NULL CHECK (action IN ('BUY','WATCH','HOLD','REDUCE','EXIT','AVOID')),
  tracked_kind       TEXT NOT NULL DEFAULT 'SETUP' CHECK (tracked_kind IN ('SETUP','AVOID','HOLDING')),
  conviction         REAL NOT NULL,
  combined_score     REAL,
  confidence         REAL,
  coverage           REAL,
  analysis_label     TEXT,
  rule_id            TEXT,
  price_at_pick      TEXT NOT NULL,
  data_as_of         TEXT NOT NULL,
  market_regime      TEXT,
  entry_low          TEXT,
  entry_high         TEXT,
  stop               TEXT,
  target_1           TEXT,
  target_2           TEXT,
  rr_gross           REAL,
  rr_net             REAL,
  risk_pct           REAL,
  downside_pct       REAL,
  holding_period     TEXT NOT NULL,
  horizon_bars       INTEGER NOT NULL,
  horizon_bucket     TEXT NOT NULL,
  risk_level         TEXT NOT NULL,
  trend              TEXT,
  technical_trend    TEXT,
  fundamental_quality TEXT NOT NULL,
  dividend_yield_pct REAL,
  thesis             TEXT NOT NULL,
  why_selected       TEXT NOT NULL,
  expectation        TEXT NOT NULL,
  what_could_go_wrong TEXT NOT NULL,
  entry_conditions   TEXT NOT NULL,
  invalidation       TEXT NOT NULL,
  costs_json         TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(costs_json)),
  evidence_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(evidence_json)),
  indicators_json    TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(indicators_json)),
  news_json          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(news_json)),
  model_json         TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(model_json)),
  previous_pick_id   TEXT REFERENCES stock_picks(id),
  change_note        TEXT,
  created_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_stock_picks_symbol ON stock_picks(symbol, created_at DESC);
CREATE INDEX idx_stock_picks_run ON stock_picks(run_id);
CREATE INDEX idx_stock_picks_strategy ON stock_picks(strategy);

CREATE TRIGGER stock_picks_no_update BEFORE UPDATE ON stock_picks
BEGIN SELECT RAISE(ABORT, 'stock_picks is append-only'); END;
CREATE TRIGGER stock_picks_no_delete BEFORE DELETE ON stock_picks
BEGIN SELECT RAISE(ABORT, 'stock_picks is append-only'); END;

CREATE TABLE pick_updates (
  id           TEXT PRIMARY KEY,
  pick_id      TEXT NOT NULL REFERENCES stock_picks(id),
  update_type  TEXT NOT NULL CHECK (update_type IN ('SUPERSEDED','DROPPED','ACTION_CHANGE','LEVEL_CHANGE','STATUS_CHANGE','NOTE')),
  created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  old_json     TEXT,
  new_json     TEXT,
  reason       TEXT NOT NULL,
  price        TEXT,
  data_as_of   TEXT
);
CREATE INDEX idx_pick_updates_pick ON pick_updates(pick_id, created_at);
CREATE TRIGGER pick_updates_no_update BEFORE UPDATE ON pick_updates
BEGIN SELECT RAISE(ABORT, 'pick_updates is append-only'); END;
CREATE TRIGGER pick_updates_no_delete BEFORE DELETE ON pick_updates
BEGIN SELECT RAISE(ABORT, 'pick_updates is append-only'); END;

CREATE TABLE pick_outcomes (
  id               TEXT PRIMARY KEY,
  pick_id          TEXT NOT NULL REFERENCES stock_picks(id),
  evaluated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  data_as_of       TEXT NOT NULL,
  status           TEXT NOT NULL CHECK (status IN
                     ('ACTIVE','TARGET_1_HIT','STOP_HIT','EXPIRED','ENTRY_MISSED','SUPERSEDED','CLOSED')),
  outcome          TEXT NOT NULL CHECK (outcome IN ('OPEN','SUCCESS','FAILURE','NEUTRAL')),
  exit_date        TEXT,
  exit_price       TEXT,
  bars_held        INTEGER,
  return_pct       REAL,
  net_return_pct   REAL,
  r_multiple       REAL,
  mfe_pct          REAL,
  mae_pct          REAL,
  current_price    TEXT,
  current_return_pct REAL,
  entry_touched    INTEGER,
  note             TEXT
);
CREATE INDEX idx_pick_outcomes_pick ON pick_outcomes(pick_id, id);
CREATE TRIGGER pick_outcomes_no_update BEFORE UPDATE ON pick_outcomes
BEGIN SELECT RAISE(ABORT, 'pick_outcomes is append-only'); END;
CREATE TRIGGER pick_outcomes_no_delete BEFORE DELETE ON pick_outcomes
BEGIN SELECT RAISE(ABORT, 'pick_outcomes is append-only'); END;
