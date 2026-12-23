-- 0001_core.sql: settings, instruments, market data, audit, jobs, sources
CREATE TABLE settings (
  key            TEXT PRIMARY KEY,
  value_json     TEXT NOT NULL CHECK (json_valid(value_json)),
  updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE audit_log (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  event_type     TEXT NOT NULL,
  actor          TEXT NOT NULL DEFAULT 'SYSTEM',
  details_json   TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE jobs (
  id             TEXT PRIMARY KEY,
  job_type       TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED','RUNNING','DONE','PARTIAL','FAILED','CANCELLED')),
  params_json    TEXT NOT NULL CHECK (json_valid(params_json)),
  progress       INTEGER NOT NULL DEFAULT 0,
  result_json    TEXT CHECK (result_json IS NULL OR json_valid(result_json)),
  error_text     TEXT,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  started_at     TEXT,
  finished_at    TEXT
);

CREATE TABLE source_health (
  source          TEXT PRIMARY KEY,
  status          TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (status IN ('UNKNOWN','OK','DEGRADED','DOWN')),
  last_success_at TEXT,
  last_error_at   TEXT,
  last_error      TEXT,
  failure_count   INTEGER NOT NULL DEFAULT 0,
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE instruments (
  id             TEXT PRIMARY KEY,
  market         TEXT NOT NULL CHECK (market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  exchange       TEXT NOT NULL CHECK (exchange IN ('NSE','BSE','COINDCX')),
  symbol         TEXT NOT NULL,
  name           TEXT NOT NULL,
  isin           TEXT,
  base_asset     TEXT,
  quote_asset    TEXT,
  pair_code      TEXT,
  currency       TEXT NOT NULL CHECK (currency IN ('INR','USDT')),
  timezone       TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','SUSPENDED','DELISTED','UNKNOWN')),
  listing_date   TEXT,
  first_candle_at TEXT,
  sector         TEXT,
  industry       TEXT,
  category       TEXT,
  tick_size      TEXT,
  qty_step       TEXT,
  min_qty        TEXT,
  min_value      TEXT,
  benchmark_id   TEXT REFERENCES instruments(id),
  is_beginner_universe INTEGER NOT NULL DEFAULT 0 CHECK (is_beginner_universe IN (0,1)),
  metadata_json  TEXT CHECK (metadata_json IS NULL OR json_valid(metadata_json)),
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (market, exchange, symbol)
);
CREATE INDEX idx_instruments_name ON instruments(name);
CREATE INDEX idx_instruments_market ON instruments(market, status);

CREATE TABLE candles (
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  timeframe      TEXT NOT NULL CHECK (timeframe IN ('1m','5m','15m','60m','4h','1d','1w','1M')),
  open_time      TEXT NOT NULL,
  open           TEXT NOT NULL CHECK (CAST(open AS REAL) > 0),
  high           TEXT NOT NULL CHECK (CAST(high AS REAL) > 0),
  low            TEXT NOT NULL CHECK (CAST(low AS REAL) > 0),
  close          TEXT NOT NULL CHECK (CAST(close AS REAL) > 0),
  volume         TEXT NOT NULL CHECK (CAST(volume AS REAL) >= 0),
  amount         TEXT,
  is_final       INTEGER NOT NULL DEFAULT 1 CHECK (is_final IN (0,1)),
  source         TEXT NOT NULL,
  ingested_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  known_at       TEXT NOT NULL,
  data_version   INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (instrument_id, timeframe, open_time, source),
  CHECK (CAST(high AS REAL) >= CAST(low AS REAL)),
  CHECK (CAST(high AS REAL) >= CAST(open AS REAL) AND CAST(high AS REAL) >= CAST(close AS REAL)),
  CHECK (CAST(low AS REAL) <= CAST(open AS REAL) AND CAST(low AS REAL) <= CAST(close AS REAL)),
  CHECK (is_final = 0 OR known_at > open_time)
);
CREATE INDEX idx_candles_lookup ON candles(instrument_id, timeframe, open_time DESC);
