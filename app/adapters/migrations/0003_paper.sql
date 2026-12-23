-- 0003_paper.sql: simulated paper accounts, orders, fills, positions, cash ledger, tax entries
-- There is no link to any real broker.
CREATE TABLE paper_accounts (
  id              TEXT PRIMARY KEY,
  name            TEXT NOT NULL,
  account_type    TEXT NOT NULL DEFAULT 'MAIN' CHECK (account_type IN ('MAIN','REPLAY')),
  currency        TEXT NOT NULL CHECK (currency IN ('INR','USDT')),
  starting_cash   TEXT NOT NULL,
  status          TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','ARCHIVED')),
  archived_reason TEXT,
  opened_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  archived_at     TEXT,
  reset_from_account_id TEXT REFERENCES paper_accounts(id)
);

CREATE TABLE paper_orders (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  side            TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  order_type      TEXT NOT NULL CHECK (order_type IN ('MARKET','LIMIT','STOP','TAKE_PROFIT')),
  quantity        TEXT NOT NULL CHECK (CAST(quantity AS REAL) > 0),
  limit_price     TEXT,
  trigger_price   TEXT,
  validity        TEXT NOT NULL DEFAULT 'DAY' CHECK (validity IN ('DAY','GTC')),
  status          TEXT NOT NULL DEFAULT 'PENDING'
                  CHECK (status IN ('PENDING','PARTIALLY_FILLED','FILLED','CANCELLED','REJECTED','EXPIRED')),
  parent_order_id TEXT REFERENCES paper_orders(id),
  bracket_group   TEXT,
  linked_prediction_id TEXT REFERENCES predictions(id),
  idempotency_key TEXT UNIQUE,
  reject_reason   TEXT,
  status_history_json TEXT CHECK (status_history_json IS NULL OR json_valid(status_history_json)),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  filled_at       TEXT,
  CHECK (order_type <> 'LIMIT' OR limit_price IS NOT NULL),
  CHECK (order_type <> 'STOP' OR trigger_price IS NOT NULL),
  CHECK (order_type <> 'TAKE_PROFIT' OR trigger_price IS NOT NULL)
);
CREATE INDEX idx_paper_orders_account ON paper_orders(account_id, status);

CREATE TABLE paper_fills (
  id              TEXT PRIMARY KEY,
  order_id        TEXT NOT NULL REFERENCES paper_orders(id),
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  side            TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  quantity        TEXT NOT NULL CHECK (CAST(quantity AS REAL) > 0),
  price           TEXT NOT NULL CHECK (CAST(price AS REAL) > 0),
  slippage        TEXT NOT NULL DEFAULT '0',
  brokerage       TEXT NOT NULL DEFAULT '0',
  stt             TEXT NOT NULL DEFAULT '0',
  exchange_charge TEXT NOT NULL DEFAULT '0',
  sebi_charge     TEXT NOT NULL DEFAULT '0',
  stamp_duty      TEXT NOT NULL DEFAULT '0',
  gst             TEXT NOT NULL DEFAULT '0',
  exchange_fee    TEXT NOT NULL DEFAULT '0',
  other_fees      TEXT NOT NULL DEFAULT '0',
  total_costs     TEXT NOT NULL DEFAULT '0',
  cost_preset     TEXT NOT NULL,
  fill_bar_time   TEXT NOT NULL,
  fill_reason     TEXT NOT NULL CHECK (fill_reason IN ('MARKET','LIMIT','STOP','TAKE_PROFIT','GAP','EOD_MARK','MANUAL')),
  realized_pl     TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (order_id, fill_bar_time)
);
CREATE INDEX idx_paper_fills_account ON paper_fills(account_id, fill_bar_time);

CREATE TABLE paper_positions (
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  quantity        TEXT NOT NULL DEFAULT '0',
  avg_cost        TEXT NOT NULL DEFAULT '0',
  realized_pl     TEXT NOT NULL DEFAULT '0',
  currency        TEXT NOT NULL,
  working_stop    TEXT,
  target_1        TEXT,
  target_2        TEXT,
  initial_risk    TEXT,
  linked_prediction_id TEXT REFERENCES predictions(id),
  opened_at       TEXT,
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (account_id, instrument_id),
  CHECK (CAST(quantity AS REAL) >= 0)
);

CREATE TABLE paper_cash_ledger (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  entry_type      TEXT NOT NULL CHECK (entry_type IN
                   ('OPENING','DEPOSIT','WITHDRAWAL','TRADE_BUY','TRADE_SELL','FEE',
                    'TAX_TDS','DIVIDEND','CORPORATE_ACTION','ADJUSTMENT','REVERSAL')),
  amount          TEXT NOT NULL CHECK (CAST(amount AS REAL) <> 0),
  currency        TEXT NOT NULL CHECK (currency IN ('INR','USDT')),
  linked_fill_id  TEXT REFERENCES paper_fills(id),
  linked_order_id TEXT REFERENCES paper_orders(id),
  reverses_entry_id TEXT REFERENCES paper_cash_ledger(id),
  note            TEXT,
  occurred_at     TEXT NOT NULL,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_paper_cash_account_time ON paper_cash_ledger(account_id, occurred_at);

CREATE TABLE paper_tax_entries (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  tax_type        TEXT NOT NULL CHECK (tax_type IN ('TDS','STT','CAPITAL_GAINS_ESTIMATE')),
  amount          TEXT NOT NULL,
  currency        TEXT NOT NULL,
  linked_fill_id  TEXT REFERENCES paper_fills(id),
  occurred_at     TEXT NOT NULL,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TRIGGER paper_fills_no_update BEFORE UPDATE ON paper_fills
BEGIN SELECT RAISE(ABORT, 'paper fills are append-only'); END;
CREATE TRIGGER paper_fills_no_delete BEFORE DELETE ON paper_fills
BEGIN SELECT RAISE(ABORT, 'paper fills are append-only'); END;
CREATE TRIGGER paper_cash_no_update BEFORE UPDATE ON paper_cash_ledger
BEGIN SELECT RAISE(ABORT, 'paper cash ledger is append-only'); END;
CREATE TRIGGER paper_cash_no_delete BEFORE DELETE ON paper_cash_ledger
BEGIN SELECT RAISE(ABORT, 'paper cash ledger is append-only'); END;
CREATE TRIGGER paper_tax_no_update BEFORE UPDATE ON paper_tax_entries
BEGIN SELECT RAISE(ABORT, 'paper tax entries are append-only'); END;
CREATE TRIGGER paper_tax_no_delete BEFORE DELETE ON paper_tax_entries
BEGIN SELECT RAISE(ABORT, 'paper tax entries are append-only'); END;
