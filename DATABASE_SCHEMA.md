# DATABASE SCHEMA — Local Storage Design

Version: 1.0 (schema baseline)
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md`, `TECHNICAL_ARCHITECTURE.md`
Target engines: SQLite 3.35+ (hot data and system of record), Apache Parquet (large historical datasets)

---

## 1. Purpose and core rules

This document defines every table, relationship, constraint, and Parquet dataset for the local database. It covers user profiles, financial goals, cash and protected savings, existing investments, market data, candles, indicators, predictions and snapshots, model versions, recommendation history, paper trades, portfolio history, backtesting, news and sentiment, performance metrics, and settings.

Design rules:

1. **SQLite is the system of record.** All decisions, user data, and business state live in `finance.db`. Parquet holds large, append-only historical datasets that are expensive to keep as SQLite rows. Parquet never holds the only copy of user state (predictions, trades, goals, cash) — SQLite does.
2. **Predictions are never overwritten.** Every prediction, snapshot, recommendation record, lifecycle event, and outcome is append-only. SQLite triggers raise an error on `UPDATE` or `DELETE`. Lifecycle changes are new rows in event tables. Corrections are new superseding rows. A periodic verifier recomputes content hashes.
3. **Money is exact.** Money and quantities are stored as canonical decimal `TEXT` (for example `"1250.50"`), never `REAL`. Currency is always stored next to the amount. Signed amounts: positive = money in, negative = money out.
4. **Time is UTC.** All timestamps are ISO-8601 UTC text (`2026-12-17T09:15:00Z`). Market dates are plain dates (`YYYY-MM-DD`) in the market's local calendar.
5. **Ids are stable and prefixed.** `prof_`, `goal_`, `cash_`, `inv_`, `ins_`, `can_`, `pred_`, `rec_`, `mod_`, `ord_`, `fil_`, `bt_`, etc. UUIDv7 text where ordering by time helps, otherwise prefixed UUIDv4.
6. **Point-in-time honesty.** Market data rows carry `known_at` where a value became knowable (filing date, news publish time, bar close). Engines read through `DataView(as_of)` which filters on these columns.
7. **Replaceable storage.** Repository ports in the backend use these tables. SQLite-specific features used here are WAL, triggers, partial indexes, and JSON functions; none are visible to domain rules.

---

## 2. Storage topology

```
<data_dir>/
  finance.db                 SQLite database (WAL): all user state, decisions, metadata
  finance.db-wal / -shm      SQLite runtime files
  parquet/                   Immutable Parquet datasets (large history)
    candles/market=IN_STOCK/timeframe=1d/year=2026/part-<uuid>.parquet
    candles_i/market=CRYPTO/timeframe=1h/year=2026/month=12/part-<uuid>.parquet
    indicators/...
    features/...
    news/year=2026/month=12/part-<uuid>.parquet
    backtests/backtest_id=<id>/trades.parquet, equity.parquet, decisions.parquet
    portfolio/scope=<scope>/year=2026/part-<uuid>.parquet
  models/                    Model weights and artifacts (referenced by model_registry)
  backups/                   Backup archives (DB snapshot + Parquet manifest + files)
  logs/                      Rotating local logs
  cache/                     Temporary exports, import staging
```

Split rule (what lives where):

| Data | SQLite | Parquet | Why |
|---|---|---|---|
| Predictions, snapshots, outcomes, recommendations | Yes (only copy) | Optional read-only export | Never overwritten; must stay transactional |
| User profile, goals, cash, existing investments, paper trades, cash ledgers, journal | Yes (only copy) | No | User state must be exact and transactional |
| Market metadata (instruments, calendar, actions, model registry, jobs, settings) | Yes | No | Small, queried often |
| Historical candles | Hot window only (default latest 500 bars per instrument/timeframe) | Full history | Large volume; immutable append-only series |
| Intraday candles | Recent window (default 30 days) | Archive | Very large |
| Technical indicators | On-demand cache + latest values | Full computed history (optional) | Derived data can be recomputed |
| ML feature rows | No | Yes, partitioned | Large training sets |
| News items older than 90 days | Summary only (link kept in matches) | Full body metadata archive | Large text volume |
| Backtest trades/equity/decisions | Run header, metrics, summary | Full series per run | Can be large, immutable after completion |
| Portfolio valuations older than 1 year | Latest + current year | Archive | Time series grows daily |

Rules for split data:
- SQLite holds a hot mirror so normal analysis and the UI do not need Parquet for recent dates.
- The repository merges hot (SQLite) and archived (Parquet) rows transparently.
- `parquet_files` is the manifest. A Parquet file is readable only after its manifest row exists (written after fsync and atomic rename). Readers never scan unregistered files.
- Parquet files are write-once. Compaction writes new files and retires old ones in the manifest; retired files are deleted after a grace period (default 14 days) and after the next verified backup.
- Archiving is a background job with checkpoints; duplicates are impossible by unique keys on read (dedupe by `(instrument_id, timeframe, open_time, source)` and prefer the row with the newer `ingested_at`).

---

## 3. Conventions

- **Primary keys:** `id TEXT PRIMARY KEY`. Foreign keys are enabled (`PRAGMA foreign_keys=ON`).
- **Timestamps:** `TEXT NOT NULL` ISO-8601 UTC; defaults use `strftime('%Y-%m-%dT%H:%M:%fZ','now')`.
- **Booleans:** `INTEGER NOT NULL DEFAULT 0 CHECK (col IN (0,1))`.
- **Enums:** `TEXT` with `CHECK (col IN (...))`; values listed in each table.
- **Money:** `amount TEXT NOT NULL` holding a decimal string; paired with `currency TEXT NOT NULL CHECK(length(currency)=3)` (INR, USDT, USD).
- **JSON:** `TEXT` with `CHECK (json_valid(col))` where SQLite JSON1 is available (default in 3.38+).
- **Snapshot tables:** immutable JSON payload plus `payload_sha256`; hash covers canonical JSON (sorted keys, UTF-8, no whitespace).
- **Deletion:** user-editable entities use status columns (`ARCHIVED`, `CANCELLED`) rather than row deletion. Append-only tables have no delete path at all.
- **Schema version:** `PRAGMA user_version` mirrors the latest migration number; `schema_migrations` records applied files with checksums.

---

## 4. Entity relationship overview

```
user_profile 1---* risk_profile_versions
user_profile 1---* financial_goals
financial_goals 1---* financial_goal_events
user_profile 1---* cash_accounts 1---* cash_entries
financial_goals 0---* cash_accounts (protected savings linked to a goal)

instruments 1---* instrument_aliases
instruments 1---* instrument_sources
instruments 1---* candles (hot) / parquet candles (archive)
instruments 1---* corporate_actions
instruments 1---* fundamentals_snapshots 1---* fundamental_metrics
instruments 1---* investment_transactions (existing real holdings)
instruments 1---* existing_positions (derived cache)
instruments 1---* paper_positions / paper_orders
instruments 1---* news_matches *---1 news_items
instruments 1---* scoreboard rows via predictions

model_versions 1---* training_runs (candidates)
model_versions 1---* predictions (kind = MODEL_FORECAST)
predictions 1---1 prediction_snapshots
predictions 1---* prediction_events (lifecycle, append-only)
predictions 1---1 recommendations (kind = RECOMMENDATION)
predictions 1---* outcomes (evaluation, append-only)
predictions 1---0..1 forecast_details

recommendations 1---* paper_orders (linked practice trades)
paper_accounts 1---* paper_orders 1---* paper_fills
paper_accounts 1---* paper_cash_ledger / paper_positions / journal_entries

backtest_runs 1---* backtest_trades / backtest_metrics (detail in Parquet)

portfolio_valuations (per scope/date)   paper accounts + existing investments + cash accounts
scoreboard_snapshots / calibration     derived from predictions + outcomes
settings 1---* settings_history
```

Cardinality notes:
- `predictions` is the ledger header for both recommendations and model forecasts. `recommendations` extends it 1:1 with user-facing fields.
- `prediction_snapshots` has exactly one immutable snapshot row per prediction (enforced by unique `prediction_id`). The snapshot cannot change; a corrected view is a new prediction with `supersedes_prediction_id`.
- `outcomes` may have one row per prediction per kind (`FINAL`, `PARTIAL_T1`, `COUNTERFACTUAL`), enforced by unique `(prediction_id, kind)`.
- "Held" context for recommendations reads `v_existing_positions` (real holdings) and `paper_positions` (practice), never mutates predictions.

---

## 5. SQLite schema (DDL)

The SQL below is grouped by domain. All statements are the source of truth for migration `0001_init.sql`; later changes arrive as numbered migrations. `--` comments give the plain meaning where useful.

### 5.1 User profile and risk profile

```sql
CREATE TABLE user_profile (
  id                 TEXT PRIMARY KEY CHECK (id = 'prof_primary'), -- single-user app
  display_name       TEXT,
  base_currency      TEXT NOT NULL DEFAULT 'INR' CHECK (base_currency IN ('INR','USD')),
  timezone           TEXT NOT NULL DEFAULT 'Asia/Kolkata',
  beginner_mode      INTEGER NOT NULL DEFAULT 1 CHECK (beginner_mode IN (0,1)),
  crypto_enabled     INTEGER NOT NULL DEFAULT 1 CHECK (crypto_enabled IN (0,1)),
  experience_level   TEXT NOT NULL DEFAULT 'new' CHECK (experience_level IN ('new','some')),
  onboarding_state   TEXT NOT NULL DEFAULT 'NOT_STARTED'
                     CHECK (onboarding_state IN ('NOT_STARTED','IN_PROGRESS','COMPLETED','SKIPPED')),
  demo_mode          INTEGER NOT NULL DEFAULT 0 CHECK (demo_mode IN (0,1)),
  active_risk_version INTEGER,
  disclaimer_version TEXT,
  disclaimer_accepted_at TEXT,
  created_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Risk profile is versioned and append-only: new settings create a new row.
CREATE TABLE risk_profile_versions (
  version             INTEGER PRIMARY KEY AUTOINCREMENT,
  goal_horizon        TEXT NOT NULL CHECK (goal_horizon IN ('SWING','MEDIUM','LONG')),
  drawdown_reaction   TEXT NOT NULL CHECK (drawdown_reaction IN ('SELL_ALL','HOLD','BUY_MORE')),
  max_acceptable_drawdown_pct TEXT NOT NULL CHECK (CAST(max_acceptable_drawdown_pct AS REAL) BETWEEN 0 AND 100),
  risk_per_trade_pct  TEXT NOT NULL CHECK (CAST(risk_per_trade_pct AS REAL) BETWEEN 0.1 AND 2.0),
  crypto_allowed      INTEGER NOT NULL DEFAULT 1 CHECK (crypto_allowed IN (0,1)),
  practice_capital_inr TEXT NOT NULL DEFAULT '100000',
  practice_capital_usdt TEXT NOT NULL DEFAULT '1000',
  reason              TEXT,
  created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TRIGGER risk_profile_versions_no_update BEFORE UPDATE ON risk_profile_versions
BEGIN SELECT RAISE(ABORT, 'risk profile versions are append-only'); END;
CREATE TRIGGER risk_profile_versions_no_delete BEFORE DELETE ON risk_profile_versions
BEGIN SELECT RAISE(ABORT, 'risk profile versions are append-only'); END;

-- Limits are stored with each version so old recommendations keep their snapshot.
CREATE TABLE risk_profile_limits (
  risk_version INTEGER NOT NULL REFERENCES risk_profile_versions(version),
  limit_code   TEXT NOT NULL,     -- MAX_TOTAL_RISK_PCT, MAX_POSITIONS, MAX_STOCK_PCT, ...
  limit_value  TEXT NOT NULL,
  PRIMARY KEY (risk_version, limit_code)
);

-- Audit of disclaimer acceptance (append-only).
CREATE TABLE disclaimer_acceptances (
  id            TEXT PRIMARY KEY,
  version       TEXT NOT NULL,
  accepted_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  app_version   TEXT NOT NULL
);
```

### 5.2 Financial goals

```sql
CREATE TABLE financial_goals (
  id               TEXT PRIMARY KEY,                     -- goal_...
  name             TEXT NOT NULL,
  goal_type        TEXT NOT NULL CHECK (goal_type IN
                    ('EMERGENCY_FUND','RETIREMENT','HOME','EDUCATION','VEHICLE','TRAVEL','OTHER')),
  target_amount    TEXT NOT NULL CHECK (CAST(target_amount AS REAL) > 0),
  currency         TEXT NOT NULL CHECK (length(currency) = 3),
  target_date      TEXT,                                 -- YYYY-MM-DD, optional
  monthly_target   TEXT,                                 -- planned monthly saving, optional
  priority         INTEGER NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),
  status           TEXT NOT NULL DEFAULT 'ACTIVE'
                   CHECK (status IN ('ACTIVE','ACHIEVED','PAUSED','CANCELLED')),
  linked_cash_account_id TEXT REFERENCES cash_accounts(id), -- protected savings for this goal
  notes            TEXT,
  created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Every change to a goal is recorded (append-only history).
CREATE TABLE financial_goal_events (
  id             TEXT PRIMARY KEY,
  goal_id        TEXT NOT NULL REFERENCES financial_goals(id),
  event_type     TEXT NOT NULL CHECK (event_type IN
                  ('CREATED','UPDATED','STATUS_CHANGED','CONTRIBUTION','PAUSED','RESUMED','CANCELLED','ACHIEVED')),
  before_json    TEXT CHECK (before_json IS NULL OR json_valid(before_json)),
  after_json     TEXT CHECK (after_json IS NULL OR json_valid(after_json)),
  amount         TEXT,                 -- for contribution events
  occurred_at    TEXT NOT NULL,
  note           TEXT,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TRIGGER financial_goal_events_no_update BEFORE UPDATE ON financial_goal_events
BEGIN SELECT RAISE(ABORT, 'goal events are append-only'); END;
CREATE TRIGGER financial_goal_events_no_delete BEFORE DELETE ON financial_goal_events
BEGIN SELECT RAISE(ABORT, 'goal events are append-only'); END;
```

### 5.3 Cash, available money, and protected savings

Available cash is the only money the App may count as trading capital. Protected savings (emergency fund, goal money) is always separate and excluded from position sizing and risk limits.

```sql
CREATE TABLE cash_accounts (
  id            TEXT PRIMARY KEY,                       -- cash_...
  name          TEXT NOT NULL,
  kind          TEXT NOT NULL CHECK (kind IN
                 ('AVAILABLE_CASH','PROTECTED_SAVINGS','EMERGENCY_FUND')),
  currency      TEXT NOT NULL CHECK (currency IN ('INR','USDT','USD')),
  institution   TEXT,                                   -- bank/broker/exchange label, optional
  is_tradable   INTEGER NOT NULL DEFAULT 0 CHECK (is_tradable IN (0,1)),
  linked_goal_id TEXT REFERENCES financial_goals(id),   -- protected savings for a goal
  status        TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','ARCHIVED')),
  opened_at     TEXT,
  created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  archived_at   TEXT,
  CHECK (kind <> 'AVAILABLE_CASH' OR is_tradable IN (0,1)),
  CHECK (is_tradable = 0 OR kind = 'AVAILABLE_CASH')      -- protected savings never tradable
);

-- Append-only money movements. Balance is always derived, never stored as editable truth.
CREATE TABLE cash_entries (
  id             TEXT PRIMARY KEY,                      -- cae_...
  account_id     TEXT NOT NULL REFERENCES cash_accounts(id),
  entry_type     TEXT NOT NULL CHECK (entry_type IN
                  ('OPENING','DEPOSIT','WITHDRAWAL','TRANSFER_IN','TRANSFER_OUT',
                   'ADJUSTMENT','GOAL_CONTRIBUTION','INTEREST')),
  amount         TEXT NOT NULL CHECK (CAST(amount AS REAL) <> 0), -- signed: + in, - out
  currency       TEXT NOT NULL CHECK (length(currency) = 3),
  occurred_at    TEXT NOT NULL,
  transfer_group TEXT,                                  -- links the two sides of a transfer
  linked_goal_id TEXT REFERENCES financial_goals(id),
  linked_entry_id TEXT REFERENCES cash_entries(id),
  note           TEXT,
  source         TEXT NOT NULL DEFAULT 'MANUAL' CHECK (source IN ('MANUAL','IMPORT','SYSTEM')),
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  CHECK (length(currency) = 3)
);
CREATE INDEX idx_cash_entries_account_time ON cash_entries(account_id, occurred_at);
CREATE TRIGGER cash_entries_no_update BEFORE UPDATE ON cash_entries
BEGIN SELECT RAISE(ABORT, 'cash entries are append-only'); END;
CREATE TRIGGER cash_entries_no_delete BEFORE DELETE ON cash_entries
BEGIN SELECT RAISE(ABORT, 'cash entries are append-only'); END;

-- Current balances (derived view; repository materializes for speed).
CREATE VIEW v_cash_balances AS
SELECT a.id AS account_id, a.name, a.kind, a.currency, a.is_tradable,
       a.linked_goal_id, a.status,
       COALESCE(SUM(CAST(e.amount AS REAL)), 0) AS balance
FROM cash_accounts a
LEFT JOIN cash_entries e ON e.account_id = a.id
GROUP BY a.id;

-- The ONLY figure the risk engine may use as spending capital per currency:
-- available cash accounts only. Protected savings are excluded by the filter.
CREATE VIEW v_tradable_cash AS
SELECT currency, SUM(balance) AS tradable_cash
FROM v_cash_balances
WHERE kind = 'AVAILABLE_CASH' AND is_tradable = 1 AND status = 'ACTIVE'
GROUP BY currency;
```

Note: the view uses `CAST(... AS REAL)` only for display-level aggregation. The backend computes official balances in Decimal from ledger entries; SQLite views are convenience for UI and checks.

### 5.4 Existing investments (real holdings the user already owns)

These are the user's real positions, entered by hand or imported. They are separate from paper trading. Recommendations use them for "held" context. They do not change the real world by themselves.

```sql
-- Append-only transaction ledger = source of truth.
CREATE TABLE investment_transactions (
  id             TEXT PRIMARY KEY,                     -- invt_...
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  account_label  TEXT,                                 -- "Groww demat", "CoinDCX", optional
  txn_type       TEXT NOT NULL CHECK (txn_type IN
                  ('BUY','SELL','DIVIDEND','SPLIT','BONUS','MERGER','ADJUSTMENT','OPENING_BALANCE')),
  quantity        TEXT NOT NULL DEFAULT '0',           -- signed delta; 0 for cash events like DIVIDEND
  price          TEXT,                                 -- per unit, for BUY/SELL
  amount         TEXT,                                 -- total cash value of the event, signed
  fees           TEXT NOT NULL DEFAULT '0',
  currency       TEXT NOT NULL CHECK (length(currency) = 3),
  traded_at      TEXT NOT NULL,                        -- trade or ex-date (date or datetime UTC)
  source         TEXT NOT NULL DEFAULT 'MANUAL' CHECK (source IN ('MANUAL','IMPORT','BROKER','SYSTEM')),
  note           TEXT,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  CHECK (txn_type <> 'BUY' OR CAST(quantity AS REAL) > 0),
  CHECK (txn_type <> 'SELL' OR CAST(quantity AS REAL) < 0)
);
CREATE INDEX idx_invt_instrument_time ON investment_transactions(instrument_id, traded_at);
CREATE TRIGGER investment_transactions_no_update BEFORE UPDATE ON investment_transactions
BEGIN SELECT RAISE(ABORT, 'investment transactions are append-only'); END;
CREATE TRIGGER investment_transactions_no_delete BEFORE DELETE ON investment_transactions
BEGIN SELECT RAISE(ABORT, 'investment transactions are append-only'); END;

-- Derived cache (rebuildable from transactions + latest prices). Not a source of truth.
CREATE TABLE existing_positions (
  instrument_id   TEXT PRIMARY KEY REFERENCES instruments(id),
  account_label   TEXT,
  quantity        TEXT NOT NULL,
  avg_cost        TEXT NOT NULL,
  invested_cost   TEXT NOT NULL,
  currency        TEXT NOT NULL CHECK (length(currency) = 3),
  first_buy_at    TEXT,
  last_txn_at     TEXT,
  last_price      TEXT,
  last_price_at   TEXT,
  market_value    TEXT,
  unrealized_pl   TEXT,
  is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
  rebuilt_at      TEXT NOT NULL
);

-- Explicit "I own this in real life" flag and notes per instrument (user context, not money).
CREATE TABLE holding_flags (
  instrument_id   TEXT PRIMARY KEY REFERENCES instruments(id),
  owned_in_real   INTEGER NOT NULL DEFAULT 0 CHECK (owned_in_real IN (0,1)),
  note            TEXT,
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
```

Rules:
- `v_existing_positions` = `existing_positions` where `quantity > 0`; the backend rebuilds it from `investment_transactions` after every change and by a daily self-check. Splits/bonuses adjust quantity via `SPLIT`/`BONUS` transactions generated from `corporate_actions` with `source='SYSTEM'`.
- Sell validation: the backend refuses a SELL whose quantity exceeds the current derived quantity.
- Import from a CSV creates transactions with `source='IMPORT'`; re-import of the same file is idempotent via an import hash in the audit log.

### 5.5 Market data: instruments, calendar, actions, quotes, candles, fundamentals

```sql
CREATE TABLE instruments (
  id             TEXT PRIMARY KEY,                     -- ins_...
  market         TEXT NOT NULL CHECK (market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  exchange       TEXT NOT NULL CHECK (exchange IN ('NSE','BSE','COINDCX')),
  symbol         TEXT NOT NULL,
  name           TEXT NOT NULL,
  isin           TEXT,
  base_asset     TEXT,                                 -- crypto base (BTC, ETH); NULL for stocks
  quote_asset    TEXT,                                 -- crypto quote (USDT, INR); NULL for stocks
  pair_code      TEXT,                                 -- CoinDCX pair code (B-BTC_USDT)
  currency       TEXT NOT NULL CHECK (length(currency) = 3),
  timezone       TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','SUSPENDED','DELISTED','UNKNOWN')),
  listing_date   TEXT,
  first_candle_at TEXT,
  sector         TEXT,
  industry       TEXT,
  category       TEXT,                                 -- LARGE_CAP, MID_CAP, SMALL_CAP, INDEX, CRYPTO_MAJOR, ...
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

CREATE TABLE instrument_aliases (
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  alias          TEXT NOT NULL,
  alias_type     TEXT NOT NULL DEFAULT 'NAME' CHECK (alias_type IN ('NAME','SYMBOL','CRYPTO_TICKER','OLD_NAME','COMMON')),
  language       TEXT NOT NULL DEFAULT 'en',
  PRIMARY KEY (instrument_id, alias)
);
CREATE INDEX idx_aliases_alias ON instrument_aliases(alias);

-- Which source supplies which data type for an instrument (source priority order).
CREATE TABLE instrument_sources (
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  data_type      TEXT NOT NULL CHECK (data_type IN ('CANDLES','QUOTE','FUNDAMENTALS','NEWS','CORPORATE_ACTIONS','INSTRUMENT_RULES')),
  source         TEXT NOT NULL,                       -- adapter name: nse_bhavcopy, yahoo, coindcx, groww...
  priority       INTEGER NOT NULL DEFAULT 1,
  source_symbol  TEXT,
  last_success_at TEXT,
  last_error      TEXT,
  PRIMARY KEY (instrument_id, data_type, source)
);

-- Versioned exchange holiday calendars and sessions.
CREATE TABLE calendar_versions (
  id             TEXT PRIMARY KEY,
  market         TEXT NOT NULL CHECK (market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  exchange       TEXT NOT NULL,
  year           INTEGER NOT NULL,
  version        TEXT NOT NULL,
  source         TEXT NOT NULL,
  checksum       TEXT NOT NULL,
  effective_from TEXT NOT NULL,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (exchange, year, version)
);
CREATE TABLE calendar_holidays (
  calendar_id    TEXT NOT NULL REFERENCES calendar_versions(id),
  holiday_date   TEXT NOT NULL,                       -- YYYY-MM-DD
  description    TEXT,
  PRIMARY KEY (calendar_id, holiday_date)
);
CREATE TABLE calendar_sessions (
  calendar_id    TEXT NOT NULL REFERENCES calendar_versions(id),
  session        TEXT NOT NULL CHECK (session IN ('PRE_OPEN','OPEN','CLOSE')),
  start_time     TEXT NOT NULL,                       -- HH:MM local
  end_time       TEXT NOT NULL,
  PRIMARY KEY (calendar_id, session)
);

CREATE TABLE corporate_actions (
  id             TEXT PRIMARY KEY,                     -- ca_...
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  action_type    TEXT NOT NULL CHECK (action_type IN ('SPLIT','BONUS','DIVIDEND','MERGER','OTHER')),
  ex_date        TEXT NOT NULL,                       -- YYYY-MM-DD
  record_date    TEXT,
  ratio_numerator   TEXT,                              -- split/bonus (e.g. 1 -> 2)
  ratio_denominator TEXT,
  dividend_amount   TEXT,
  currency       TEXT CHECK (currency IS NULL OR length(currency) = 3),
  details_json   TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  source         TEXT NOT NULL,
  source_ref     TEXT,
  ingested_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (instrument_id, action_type, ex_date, source)
);

CREATE TABLE quotes (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  ltp            TEXT NOT NULL,
  day_open       TEXT, day_high TEXT, day_low TEXT, prev_close TEXT,
  day_change_pct TEXT,
  bid TEXT, ask TEXT, volume TEXT,
  ts             TEXT NOT NULL,                       -- quote time
  delayed        INTEGER NOT NULL DEFAULT 1 CHECK (delayed IN (0,1)),
  source         TEXT NOT NULL,
  ingested_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (instrument_id, source, ts)
);
CREATE INDEX idx_quotes_instrument_ts ON quotes(instrument_id, ts DESC);

-- Hot candle mirror in SQLite. Full history archives to Parquet (section 7).
CREATE TABLE candles (
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  timeframe      TEXT NOT NULL CHECK (timeframe IN ('1m','5m','15m','60m','4h','1d','1w','1M')),
  open_time      TEXT NOT NULL,                       -- bar start, UTC
  open           TEXT NOT NULL CHECK (CAST(open AS REAL) > 0),
  high           TEXT NOT NULL CHECK (CAST(high AS REAL) > 0),
  low            TEXT NOT NULL CHECK (CAST(low AS REAL) > 0),
  close          TEXT NOT NULL CHECK (CAST(close AS REAL) > 0),
  volume         TEXT NOT NULL CHECK (CAST(volume AS REAL) >= 0),
  amount         TEXT,
  is_final       INTEGER NOT NULL DEFAULT 1 CHECK (is_final IN (0,1)),
  source         TEXT NOT NULL,
  ingested_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  known_at       TEXT NOT NULL,                       -- bar close time (UTC)
  data_version   INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (instrument_id, timeframe, open_time, source),
  CHECK (CAST(high AS REAL) >= CAST(low AS REAL)),
  CHECK (CAST(high AS REAL) >= CAST(open AS REAL) AND CAST(high AS REAL) >= CAST(close AS REAL)),
  CHECK (CAST(low AS REAL) <= CAST(open AS REAL) AND CAST(low AS REAL) <= CAST(close AS REAL)),
  CHECK (is_final = 0 OR known_at > open_time)
);
CREATE INDEX idx_candles_lookup ON candles(instrument_id, timeframe, open_time DESC);

-- Fundamentals filed with exchanges (point-in-time by filing_date/known_at).
CREATE TABLE fundamentals_snapshots (
  id             TEXT PRIMARY KEY,                     -- fs_...
  instrument_id  TEXT NOT NULL REFERENCES instruments(id),
  period_end     TEXT NOT NULL,                       -- quarter/year end date
  period_type    TEXT NOT NULL CHECK (period_type IN ('Q','H','Y')),
  fiscal_year    TEXT,
  basis          TEXT NOT NULL CHECK (basis IN ('CONSOLIDATED','STANDALONE')),
  filing_date    TEXT NOT NULL,                       -- when the exchange received it
  known_at       TEXT NOT NULL,                       -- filing_date + publication time if known
  source         TEXT NOT NULL,                       -- nse_xbrl, bse_xbrl, csv_import
  source_url     TEXT,
  source_ref     TEXT,
  currency       TEXT NOT NULL CHECK (currency IN ('INR','USD')),
  units          TEXT NOT NULL DEFAULT 'INR',         -- reported unit (INR, INR_CRORE, ...)
  sector_rule_set TEXT,                               -- which fundamental rule set applies
  raw_sha256     TEXT,
  ingested_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (instrument_id, period_end, period_type, basis, source)
);
CREATE INDEX idx_fundamentals_instrument ON fundamentals_snapshots(instrument_id, period_end DESC);

CREATE TABLE fundamental_metrics (
  snapshot_id    TEXT NOT NULL REFERENCES fundamentals_snapshots(id),
  metric         TEXT NOT NULL,                       -- revenue, net_profit, eps, roe, debt_equity, ...
  value          TEXT,                                -- decimal string; NULL if not disclosed
  unit           TEXT NOT NULL,
  is_derived     INTEGER NOT NULL DEFAULT 0 CHECK (is_derived IN (0,1)),
  formula        TEXT,
  PRIMARY KEY (snapshot_id, metric)
);
CREATE INDEX idx_fm_metric ON fundamental_metrics(metric);

-- News full items live in SQLite for the recent window; older items archive to Parquet.
CREATE TABLE news_items (
  id             TEXT PRIMARY KEY,                     -- news_...
  title          TEXT NOT NULL,
  source_name    TEXT NOT NULL,
  url            TEXT NOT NULL,
  url_sha256     TEXT NOT NULL UNIQUE,
  published_at   TEXT NOT NULL,
  query          TEXT,
  body_hash      TEXT,
  language       TEXT NOT NULL DEFAULT 'en',
  archived       INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0,1)),
  ingested_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  known_at       TEXT NOT NULL                        -- published_at in UTC (never future at ingest)
);
CREATE INDEX idx_news_published ON news_items(published_at DESC);

-- Region/segment tags used in addition to the full news tables above.
CREATE TABLE glossary_terms (
  term           TEXT PRIMARY KEY,
  plain_definition TEXT NOT NULL,
  example        TEXT,
  updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
```

### 5.6 Technical indicators and derived caches

Indicators are derived data. They can be recomputed and cached; they are not part of the immutable ledger. Full indicator history can archive to Parquet for charts and research.

```sql
CREATE TABLE indicator_definitions (
  indicator_id     TEXT PRIMARY KEY,                  -- technical.rsi
  name             TEXT NOT NULL,                     -- RSI
  category         TEXT NOT NULL CHECK (category IN
                    ('TREND','MOMENTUM','VOLATILITY','VOLUME','STRUCTURE','PATTERN','RELATIVE_STRENGTH')),
  formula_version  TEXT NOT NULL,
  params_schema_json TEXT NOT NULL CHECK (json_valid(params_schema_json)),
  outputs_json     TEXT NOT NULL CHECK (json_valid(outputs_json)),
  plain_definition TEXT NOT NULL,                     -- shown in tooltips/glossary
  is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
  created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Hot/latest computed values per bar. Key includes params hash and version so
-- a formula change never mixes with old rows.
CREATE TABLE indicator_values (
  instrument_id    TEXT NOT NULL REFERENCES instruments(id),
  timeframe        TEXT NOT NULL,
  as_of_bar        TEXT NOT NULL,                     -- bar open_time this value is computed at
  indicator_id     TEXT NOT NULL REFERENCES indicator_definitions(indicator_id),
  params_hash      TEXT NOT NULL,
  formula_version  TEXT NOT NULL,
  value_json       TEXT NOT NULL CHECK (json_valid(value_json)),  -- scalar or vector outputs
  score_component  TEXT,                              -- optional sub-score contribution
  computed_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (instrument_id, timeframe, as_of_bar, indicator_id, params_hash)
);
CREATE INDEX idx_indicator_lookup ON indicator_values(instrument_id, timeframe, indicator_id, as_of_bar DESC);

-- Cache of complete engine results; replaceable derived data.
CREATE TABLE engine_results (
  inputs_hash      TEXT PRIMARY KEY,                  -- hash(engine+versions+data slice hash+params)
  engine           TEXT NOT NULL,
  engine_version   TEXT NOT NULL,
  formula_version  TEXT NOT NULL,
  instrument_id    TEXT NOT NULL REFERENCES instruments(id),
  timeframe        TEXT,
  as_of_bar        TEXT NOT NULL,
  score            TEXT NOT NULL,
  coverage         TEXT NOT NULL,
  confidence       TEXT,
  result_json      TEXT NOT NULL CHECK (json_valid(result_json)),
  computed_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_engine_results_lookup ON engine_results(instrument_id, engine, as_of_bar DESC);
```

### 5.7 Predictions, snapshots, events, forecasts, and outcomes (append-only)

These tables are the heart of the audit trail. **No UPDATE and no DELETE is allowed.** Status changes go to `prediction_events`; a current-status pointer lives in `prediction_status` (rebuildable). A correction is a new prediction row with `supersedes_prediction_id` and a reason.

```sql
CREATE TABLE predictions (
  id                      TEXT PRIMARY KEY,           -- pred_...
  context                 TEXT NOT NULL DEFAULT 'LIVE'
                          CHECK (context IN ('LIVE','BACKTEST','REPLAY','SHADOW')),
  kind                    TEXT NOT NULL CHECK (kind IN ('RECOMMENDATION','MODEL_FORECAST')),
  instrument_id           TEXT NOT NULL REFERENCES instruments(id),
  market                  TEXT NOT NULL CHECK (market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  timeframe               TEXT NOT NULL,              -- 1d, 1h, ...
  horizon_bars            INTEGER NOT NULL CHECK (horizon_bars > 0),
  horizon_label           TEXT NOT NULL,              -- SWING, MEDIUM, SHORT, LONG, 5D, 20D, ...
  as_of                   TEXT NOT NULL,              -- data cut-off used for the decision
  created_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  valid_from              TEXT NOT NULL,
  valid_until             TEXT,                       -- NULL until computed; stored at creation
  eval_due_at             TEXT NOT NULL,
  band_pct                TEXT NOT NULL,              -- deadband stored at creation (never changes later)
  label                   TEXT,                       -- recommendation label for kind=RECOMMENDATION
  direction_bias          TEXT CHECK (direction_bias IS NULL OR direction_bias IN ('BULLISH','NEUTRAL','BEARISH')),
  composite_score         TEXT,
  confidence              TEXT,
  model_id                TEXT REFERENCES model_versions(id), -- for kind=MODEL_FORECAST
  source_run_id           TEXT,                       -- scan_run, backtest_run, replay_session id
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
CREATE INDEX idx_predictions_model ON predictions(model_id, created_at DESC);

-- Immutable full decision snapshot. One per prediction. Hash chained per instrument for tamper evidence.
CREATE TABLE prediction_snapshots (
  prediction_id       TEXT PRIMARY KEY REFERENCES predictions(id),
  snapshot_version    TEXT NOT NULL,
  payload_json        TEXT NOT NULL CHECK (json_valid(payload_json)),
  payload_sha256      TEXT NOT NULL,                  -- sha256 of canonical payload_json
  prev_snapshot_sha256 TEXT,                          -- previous snapshot hash for same instrument
  created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_snapshots_prev ON prediction_snapshots(prev_snapshot_sha256);

-- Lifecycle events (append-only). No prediction row is edited when status changes.
CREATE TABLE prediction_events (
  id             TEXT PRIMARY KEY,
  prediction_id  TEXT NOT NULL REFERENCES predictions(id),
  event_type     TEXT NOT NULL CHECK (event_type IN
                  ('CREATED','ACTIVATED','TRIGGERED','INVALIDATED','SUPERSEDED','EXPIRED',
                   'HORIZON_ENDED','SCORED','VOIDED','CLOSED','CORRECTED')),
  event_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  effective_at   TEXT NOT NULL,                       -- when it happened in market time
  details_json   TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  created_by     TEXT NOT NULL DEFAULT 'SYSTEM'
);
CREATE INDEX idx_pred_events_pred ON prediction_events(prediction_id, event_at);

-- Rebuildable current-status pointer (the only table that changes for lifecycle state).
CREATE TABLE prediction_status (
  prediction_id  TEXT PRIMARY KEY REFERENCES predictions(id),
  status         TEXT NOT NULL CHECK (status IN
                  ('ACTIVE','TRIGGERED','SCORED','SUPERSEDED','INVALIDATED','EXPIRED','VOID','CLOSED')),
  last_event_id  TEXT REFERENCES prediction_events(id),
  updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
-- Unique active recommendation index is created after the denormalized columns are
-- added (see the ALTER TABLE block at the end of this section).

-- Model forecast details (immutable; one per model forecast prediction).
CREATE TABLE forecast_details (
  prediction_id      TEXT PRIMARY KEY REFERENCES predictions(id),
  model_id           TEXT NOT NULL REFERENCES model_versions(id),
  predicted_return   TEXT,                            -- median expected return over horizon
  up_probability     TEXT,
  q10                TEXT, q50 TEXT, q90 TEXT,
  interval_low       TEXT, interval_high TEXT,
  calibration_factor TEXT,
  expected_path_json TEXT CHECK (expected_path_json IS NULL OR json_valid(expected_path_json)),
  paths_hash         TEXT,
  sample_count       INTEGER,
  temperature        TEXT,
  top_p              TEXT,
  lookback_bars      INTEGER,
  seed               INTEGER,
  runtime_ms         INTEGER,
  runtime_device     TEXT,
  created_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Evaluation results (append-only; one row per prediction and kind).
CREATE TABLE outcomes (
  id                   TEXT PRIMARY KEY,              -- out_...
  prediction_id        TEXT NOT NULL REFERENCES predictions(id),
  kind                 TEXT NOT NULL DEFAULT 'FINAL' CHECK (kind IN ('FINAL','PARTIAL_T1','COUNTERFACTUAL')),
  evaluated_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  outcome              TEXT NOT NULL CHECK (outcome IN ('WIN','LOSS','NEUTRAL','VOID')),
  status_code          TEXT NOT NULL CHECK (status_code IN
                        ('STOPPED','T1_HIT','T2_HIT','HORIZON_ENDED','SUPERSEDED','EXPIRED',
                         'INVALIDATED','VOID_DATA','TRIGGERED_ONLY')),
  return_pct           TEXT,
  return_r             TEXT,
  mfe_r                TEXT,                          -- max favorable move in R
  mae_r                TEXT,                          -- max adverse move in R
  first_touch          TEXT CHECK (first_touch IS NULL OR first_touch IN ('STOP','T1','T2','NONE')),
  benchmark_return_pct TEXT,
  horizon_end_at       TEXT,
  data_delay_bars      INTEGER,
  details_json         TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  UNIQUE (prediction_id, kind)
);
CREATE INDEX idx_outcomes_pred ON outcomes(prediction_id);

-- Hard append-only enforcement.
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
CREATE TRIGGER forecast_details_no_update BEFORE UPDATE ON forecast_details
BEGIN SELECT RAISE(ABORT, 'forecast details are immutable'); END;
CREATE TRIGGER forecast_details_no_delete BEFORE DELETE ON forecast_details
BEGIN SELECT RAISE(ABORT, 'forecast details are immutable'); END;
CREATE TRIGGER outcomes_no_update BEFORE UPDATE ON outcomes
BEGIN SELECT RAISE(ABORT, 'outcomes are append-only'); END;
CREATE TRIGGER outcomes_no_delete BEFORE DELETE ON outcomes
BEGIN SELECT RAISE(ABORT, 'outcomes are append-only'); END;
```

Unique active recommendation note: SQLite partial unique indexes cannot reference a column from another table. To enforce "one ACTIVE recommendation per instrument/timeframe/horizon" at the storage level, `prediction_status` carries denormalized `instrument_id`, `timeframe`, `horizon_label`, and `kind`, with:

```sql
ALTER TABLE prediction_status ADD COLUMN instrument_id TEXT;
ALTER TABLE prediction_status ADD COLUMN timeframe TEXT;
ALTER TABLE prediction_status ADD COLUMN horizon_label TEXT;
ALTER TABLE prediction_status ADD COLUMN kind TEXT;
CREATE UNIQUE INDEX uq_prediction_status_active
  ON prediction_status(instrument_id, timeframe, horizon_label, kind)
  WHERE status = 'ACTIVE' AND kind = 'RECOMMENDATION';
```

The service fills these columns in the same transaction that inserts the status row and event. A rebuild job recomputes `prediction_status` from `prediction_events` and verifies the two match.

### 5.8 Model versions, training runs, and calibration

```sql
CREATE TABLE model_versions (
  id                  TEXT PRIMARY KEY,               -- mod_...
  kind                TEXT NOT NULL CHECK (kind IN
                       ('SKLEARN_LR','SKLEARN_GBM','XGBOOST','LIGHTGBM','STATSMODELS','KRONOS_ZERO_SHOT','KRONOS_FINETUNED',
                        'BASELINE_NAIVE','BASELINE_DRIFT','BASELINE_MAJORITY','BASELINE_BUYHOLD','BASELINE_VOL',
                        'SENTIMENT_LEX','SENTIMENT_VADER','SENTIMENT_FINBERT','RULE_ENGINE')),
  name                TEXT NOT NULL,                  -- kronos-small, lgbm-direction-v3, ...
  version             TEXT NOT NULL,
  market              TEXT CHECK (market IS NULL OR market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  timeframe           TEXT,
  horizon_bars        INTEGER,
  status              TEXT NOT NULL DEFAULT 'CANDIDATE'
                      CHECK (status IN ('CANDIDATE','CHAMPION','FALLBACK','RETIRED','REJECTED')),
  artifact_path       TEXT,                           -- relative to data_dir/models
  artifact_sha256     TEXT,
  spec_json           TEXT NOT NULL CHECK (json_valid(spec_json)),   -- params, feature set, runtime
  feature_set_version TEXT,
  dataset_hash        TEXT,
  train_range_json    TEXT CHECK (train_range_json IS NULL OR json_valid(train_range_json)),
  val_range_json      TEXT CHECK (val_range_json IS NULL OR json_valid(val_range_json)),
  test_range_json     TEXT CHECK (test_range_json IS NULL OR json_valid(test_range_json)),
  metrics_json        TEXT CHECK (metrics_json IS NULL OR json_valid(metrics_json)),
  calibration_json    TEXT CHECK (calibration_json IS NULL OR json_valid(calibration_json)),
  parent_model_id     TEXT REFERENCES model_versions(id),
  created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  promoted_at         TEXT,
  retired_at          TEXT,
  created_by          TEXT NOT NULL DEFAULT 'SYSTEM',
  notes               TEXT,
  UNIQUE (kind, name, version)
);
-- One champion per slot.
CREATE UNIQUE INDEX uq_model_champion ON model_versions(kind, COALESCE(market,''), COALESCE(timeframe,''), COALESCE(horizon_bars,0))
  WHERE status = 'CHAMPION';

CREATE TABLE training_runs (
  id              TEXT PRIMARY KEY,                   -- trn_...
  model_id        TEXT REFERENCES model_versions(id),
  trigger         TEXT NOT NULL CHECK (trigger IN ('SCHEDULED','SAMPLE_THRESHOLD','DEGRADATION','DRIFT','MANUAL')),
  status          TEXT NOT NULL DEFAULT 'QUEUED'
                  CHECK (status IN ('QUEUED','RUNNING','DONE','FAILED','CANCELLED')),
  config_json     TEXT NOT NULL CHECK (json_valid(config_json)),
  dataset_hash    TEXT,
  sample_counts_json TEXT CHECK (sample_counts_json IS NULL OR json_valid(sample_counts_json)),
  metrics_json    TEXT CHECK (metrics_json IS NULL OR json_valid(metrics_json)),
  decision        TEXT CHECK (decision IS NULL OR decision IN ('PROMOTE','REJECT','PENDING_USER','ROLLBACK')),
  decision_reason TEXT,
  job_id          TEXT,
  started_at      TEXT,
  finished_at     TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Calibration factors are versioned with timestamp (history kept).
CREATE TABLE calibration_factors (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  model_id        TEXT NOT NULL REFERENCES model_versions(id),
  scope           TEXT NOT NULL,                       -- interval width, confidence, etc.
  nominal_coverage TEXT,
  factor          TEXT NOT NULL,
  method          TEXT NOT NULL,
  sample_count    INTEGER NOT NULL,
  computed_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_calibration_model ON calibration_factors(model_id, scope, computed_at DESC);

CREATE TABLE model_downloads (
  model_name      TEXT PRIMARY KEY,                    -- kronos-mini
  repo_id         TEXT NOT NULL,
  version         TEXT,
  files_json      TEXT NOT NULL CHECK (json_valid(files_json)),
  total_bytes     INTEGER,
  license         TEXT NOT NULL,
  sha256_verified INTEGER NOT NULL DEFAULT 0 CHECK (sha256_verified IN (0,1)),
  status          TEXT NOT NULL CHECK (status IN ('DOWNLOADING','INSTALLED','FAILED','REMOVED')),
  downloaded_at   TEXT,
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
```

### 5.9 Recommendation history, scans, triggers, and watchlist

```sql
CREATE TABLE scan_runs (
  id              TEXT PRIMARY KEY,                   -- scan_...
  scope           TEXT NOT NULL CHECK (scope IN ('BEGINNER','WATCHLIST','PAPER_HOLDINGS','FULL','CUSTOM')),
  market          TEXT CHECK (market IS NULL OR market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  horizon         TEXT NOT NULL,
  status          TEXT NOT NULL DEFAULT 'QUEUED'
                  CHECK (status IN ('QUEUED','RUNNING','DONE','PARTIAL','FAILED','CANCELLED')),
  params_json     TEXT NOT NULL CHECK (json_valid(params_json)),
  data_as_of      TEXT,
  engine_versions_json TEXT CHECK (engine_versions_json IS NULL OR json_valid(engine_versions_json)),
  settings_snapshot_hash TEXT,
  universe_count  INTEGER NOT NULL DEFAULT 0,
  label_counts_json TEXT CHECK (label_counts_json IS NULL OR json_valid(label_counts_json)),
  errors_json     TEXT CHECK (errors_json IS NULL OR json_valid(errors_json)),
  job_id          TEXT,
  started_at      TEXT,
  finished_at     TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- 1:1 extension of predictions for kind = RECOMMENDATION. Append-only.
CREATE TABLE recommendations (
  prediction_id          TEXT PRIMARY KEY REFERENCES predictions(id),
  instrument_id          TEXT NOT NULL REFERENCES instruments(id),
  label                  TEXT NOT NULL CHECK (label IN
                          ('BUY','BUY MORE','HOLD','PARTIAL SELL','SELL','WATCHLIST','IGNORE','NO TRADE',
                           'DATA_STALE','INSUFFICIENT_DATA','DATA_UNAVAILABLE')),  -- labels v2 (PREDICTION spec CN-01)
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

CREATE TRIGGER recommendations_no_update BEFORE UPDATE ON recommendations
BEGIN SELECT RAISE(ABORT, 'recommendations are append-only'); END;
CREATE TRIGGER recommendations_no_delete BEFORE DELETE ON recommendations
BEGIN SELECT RAISE(ABORT, 'recommendations are append-only'); END;

-- Trigger conditions for WATCHLIST entries and invalidation checks. Status here is operational.
CREATE TABLE recommendation_triggers (
  id              TEXT PRIMARY KEY,
  prediction_id   TEXT NOT NULL REFERENCES predictions(id),
  purpose         TEXT NOT NULL CHECK (purpose IN ('ENTRY','INVALIDATION','STOP','TARGET')),
  condition_type  TEXT NOT NULL CHECK (condition_type IN
                   ('PRICE_ABOVE','PRICE_BELOW','CLOSE_ABOVE','CLOSE_BELOW','EVENT','DATE_STOP')),
  threshold       TEXT,
  status          TEXT NOT NULL DEFAULT 'ARMED' CHECK (status IN ('ARMED','HIT','EXPIRED','CANCELLED')),
  hit_at          TEXT,
  hit_price       TEXT,
  note            TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_triggers_armed ON recommendation_triggers(status, prediction_id);

CREATE TABLE watchlist_items (
  instrument_id   TEXT PRIMARY KEY REFERENCES instruments(id),
  added_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  note            TEXT,
  source_prediction_id TEXT REFERENCES predictions(id),
  sort_order      INTEGER
);
```

### 5.10 Paper trading

All paper money moves are append-only. Positions and balances are derived and rebuildable. There is no path from this schema to a real broker.

```sql
CREATE TABLE paper_accounts (
  id              TEXT PRIMARY KEY,                   -- acc_...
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
  id              TEXT PRIMARY KEY,                   -- ord_...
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
  bracket_group   TEXT,                                -- links entry + stop + target orders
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

-- Append-only fills with full cost breakdown.
CREATE TABLE paper_fills (
  id              TEXT PRIMARY KEY,                   -- fil_...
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
  exchange_fee    TEXT NOT NULL DEFAULT '0',          -- crypto trading fee
  other_fees      TEXT NOT NULL DEFAULT '0',
  total_costs     TEXT NOT NULL DEFAULT '0',
  cost_preset     TEXT NOT NULL,
  fill_bar_time   TEXT NOT NULL,                       -- bar used for the fill
  fill_reason     TEXT NOT NULL CHECK (fill_reason IN ('MARKET','LIMIT','STOP','TAKE_PROFIT','GAP','EOD_MARK','MANUAL')),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (order_id, fill_bar_time)                     -- idempotent per order and bar
);
CREATE INDEX idx_paper_fills_account ON paper_fills(account_id, fill_bar_time);

-- Derived cache of current positions; rebuildable from fills + corporate actions.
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
  CHECK (CAST(quantity AS REAL) >= 0)                  -- long-only; no negative positions
);

-- Append-only cash movements per paper account.
CREATE TABLE paper_cash_ledger (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  entry_type      TEXT NOT NULL CHECK (entry_type IN
                   ('OPENING','DEPOSIT','WITHDRAWAL','TRADE_BUY','TRADE_SELL','FEE',
                    'TAX_TDS','DIVIDEND','CORPORATE_ACTION','ADJUSTMENT','REVERSAL')),
  amount          TEXT NOT NULL CHECK (CAST(amount AS REAL) <> 0),   -- signed
  currency        TEXT NOT NULL CHECK (currency IN ('INR','USDT')),
  linked_fill_id  TEXT REFERENCES paper_fills(id),
  linked_order_id TEXT REFERENCES paper_orders(id),
  reverses_entry_id TEXT REFERENCES paper_cash_ledger(id),
  note            TEXT,
  occurred_at     TEXT NOT NULL,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_paper_cash_account_time ON paper_cash_ledger(account_id, occurred_at);

-- Tax-related entries kept separately for the tax summary (crypto TDS etc.).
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

CREATE TABLE journal_entries (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  instrument_id   TEXT REFERENCES instruments(id),
  prediction_id   TEXT REFERENCES predictions(id),
  order_id        TEXT REFERENCES paper_orders(id),
  entry_type      TEXT NOT NULL DEFAULT 'TRADE' CHECK (entry_type IN ('TRADE','REVIEW','NOTE')),
  thesis          TEXT,
  expectation     TEXT,
  exit_plan       TEXT,
  confidence_rating INTEGER CHECK (confidence_rating IS NULL OR confidence_rating BETWEEN 1 AND 5),
  notes           TEXT,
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
BEGIN SELECT RAISE(ABORT, 'tax entries are append-only'); END;
CREATE TRIGGER paper_tax_no_delete BEFORE DELETE ON paper_tax_entries
BEGIN SELECT RAISE(ABORT, 'tax entries are append-only'); END;
```

### 5.11 Portfolio history (paper, real holdings, cash, savings, net worth)

A daily snapshot records how money stood. Snapshots are append-only so history cannot be rewritten. Old snapshots archive to Parquet (section 7).

```sql
CREATE TABLE portfolio_valuations (
  id                  TEXT PRIMARY KEY,               -- pv_...
  scope               TEXT NOT NULL CHECK (scope IN
                       ('PAPER_INR','PAPER_USDT','PAPER_TOTAL','REAL_HOLDINGS','CASH_AVAILABLE',
                        'PROTECTED_SAVINGS','NET_WORTH')),
  snapshot_date       TEXT NOT NULL,                  -- YYYY-MM-DD in reporting timezone
  revision            INTEGER NOT NULL DEFAULT 1,     -- new revision for corrections, never overwrite
  currency            TEXT NOT NULL CHECK (length(currency) = 3),
  cash_value          TEXT NOT NULL DEFAULT '0',
  protected_savings_value TEXT NOT NULL DEFAULT '0', -- included only in NET_WORTH scope
  investments_value   TEXT NOT NULL DEFAULT '0',
  total_value         TEXT NOT NULL DEFAULT '0',
  invested_cost       TEXT NOT NULL DEFAULT '0',
  unrealized_pl       TEXT NOT NULL DEFAULT '0',
  realized_pl         TEXT NOT NULL DEFAULT '0',
  open_risk_value     TEXT NOT NULL DEFAULT '0',
  source              TEXT NOT NULL DEFAULT 'EOD_JOB' CHECK (source IN ('EOD_JOB','MANUAL','BACKFILL','IMPORT')),
  notes               TEXT,
  created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (scope, snapshot_date, currency, revision)
);
CREATE INDEX idx_portfolio_val_date ON portfolio_valuations(scope, snapshot_date DESC);

CREATE TABLE portfolio_position_snapshots (
  id              TEXT PRIMARY KEY,
  valuation_id    TEXT NOT NULL REFERENCES portfolio_valuations(id),
  source_type     TEXT NOT NULL CHECK (source_type IN ('PAPER','EXISTING_INVESTMENT','CASH','PROTECTED_SAVINGS')),
  account_id      TEXT REFERENCES paper_accounts(id),
  instrument_id   TEXT REFERENCES instruments(id),
  label           TEXT,
  quantity        TEXT,
  price           TEXT,
  value           TEXT NOT NULL,
  currency        TEXT NOT NULL,
  weight_pct      TEXT,
  unrealized_pl   TEXT
);
CREATE INDEX idx_portfolio_pos_val ON portfolio_position_snapshots(valuation_id);

CREATE TRIGGER portfolio_valuations_no_update BEFORE UPDATE ON portfolio_valuations
BEGIN SELECT RAISE(ABORT, 'portfolio valuations are append-only'); END;
CREATE TRIGGER portfolio_valuations_no_delete BEFORE DELETE ON portfolio_valuations
BEGIN SELECT RAISE(ABORT, 'portfolio valuations are append-only'); END;
CREATE TRIGGER portfolio_positions_no_update BEFORE UPDATE ON portfolio_position_snapshots
BEGIN SELECT RAISE(ABORT, 'portfolio position snapshots are append-only'); END;
CREATE TRIGGER portfolio_positions_no_delete BEFORE DELETE ON portfolio_position_snapshots
BEGIN SELECT RAISE(ABORT, 'portfolio position snapshots are append-only'); END;
```

Rules:
- `NET_WORTH` includes `PROTECTED_SAVINGS`; trading scopes never do.
- FX conversion (USDT to INR) uses an explicitly stored rate in the snapshot notes/metadata; no hidden rate. If no rate is set, USDT is not converted and the scope stays separate.
- A same-day correction inserts a higher `revision` and a reason in notes; the previous revision stays.

### 5.12 Backtesting results

```sql
CREATE TABLE backtest_runs (
  id              TEXT PRIMARY KEY,                   -- bt_...
  name            TEXT NOT NULL,
  strategy_type   TEXT NOT NULL CHECK (strategy_type IN ('RECOMMENDATION_ENGINE','INDICATOR_RULES','ML_MODEL','KRONOS','CUSTOM')),
  strategy_json   TEXT NOT NULL CHECK (json_valid(strategy_json)),   -- frozen strategy parameters
  universe_json   TEXT NOT NULL CHECK (json_valid(universe_json)),   -- instrument ids and filters
  market          TEXT NOT NULL CHECK (market IN ('IN_STOCK','IN_INDEX','CRYPTO')),
  timeframe       TEXT NOT NULL,
  start_date      TEXT NOT NULL,
  end_date        TEXT NOT NULL,
  initial_capital TEXT NOT NULL,
  currency        TEXT NOT NULL,
  cost_preset     TEXT NOT NULL,
  split_json      TEXT CHECK (split_json IS NULL OR json_valid(split_json)),  -- IS/OOS, walk-forward, embargo
  status          TEXT NOT NULL DEFAULT 'QUEUED'
                  CHECK (status IN ('QUEUED','RUNNING','PAUSED','CANCELLED','DONE','FAILED','INCOMPLETE')),
  progress_pct    INTEGER NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
  warnings_json   TEXT CHECK (warnings_json IS NULL OR json_valid(warnings_json)),
  config_hash     TEXT NOT NULL,                     -- run_hash for exact rerun detection
  data_snapshot_hash TEXT,
  code_version    TEXT,
  formula_version TEXT,
  model_versions_json TEXT CHECK (model_versions_json IS NULL OR json_valid(model_versions_json)),
  settings_snapshot_hash TEXT,
  summary_metrics_json TEXT CHECK (summary_metrics_json IS NULL OR json_valid(summary_metrics_json)),
  trades_parquet_path TEXT,
  equity_parquet_path TEXT,
  decisions_parquet_path TEXT,
  oos_used_flag   INTEGER NOT NULL DEFAULT 0 CHECK (oos_used_flag IN (0,1)),  -- set if OOS reused after tuning
  job_id          TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  started_at      TEXT,
  finished_at     TEXT,
  UNIQUE (config_hash, data_snapshot_hash)
);

-- Trades kept in SQLite for quick views (large runs also export to Parquet).
CREATE TABLE backtest_trades (
  id              TEXT PRIMARY KEY,
  run_id          TEXT NOT NULL REFERENCES backtest_runs(id),
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  entry_time      TEXT NOT NULL,
  entry_price     TEXT NOT NULL,
  exit_time       TEXT NOT NULL,
  exit_price      TEXT NOT NULL,
  quantity        TEXT NOT NULL,
  side            TEXT NOT NULL DEFAULT 'LONG' CHECK (side IN ('LONG')),
  costs_total     TEXT NOT NULL DEFAULT '0',
  cost_breakdown_json TEXT CHECK (cost_breakdown_json IS NULL OR json_valid(cost_breakdown_json)),
  gross_pnl       TEXT NOT NULL,
  net_pnl         TEXT NOT NULL,
  return_pct      TEXT,
  r_multiple      TEXT,
  mae_r           TEXT,
  mfe_r           TEXT,
  exit_reason     TEXT NOT NULL CHECK (exit_reason IN ('STOP','T1','T2','HORIZON_END','SIGNAL_SELL','SIGNAL_PARTIAL_SELL','DELISTED','END_OF_TEST')),
  linked_prediction_id TEXT REFERENCES predictions(id),
  entry_bar       TEXT,
  exit_bar        TEXT
);
CREATE INDEX idx_bt_trades_run ON backtest_trades(run_id, entry_time);

CREATE TABLE backtest_metrics (
  run_id          TEXT NOT NULL REFERENCES backtest_runs(id),
  metric_code     TEXT NOT NULL,
  value           TEXT NOT NULL,
  unit            TEXT,
  subset          TEXT NOT NULL DEFAULT 'ALL' CHECK (subset IN ('ALL','IN_SAMPLE','OUT_OF_SAMPLE','BENCHMARK')),
  PRIMARY KEY (run_id, metric_code, subset)
);

CREATE TABLE backtest_events (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          TEXT NOT NULL REFERENCES backtest_runs(id),
  event_at        TEXT NOT NULL,
  event_type      TEXT NOT NULL,                      -- WARNING, RESUME, CANCEL, PARAM_OVERRIDE, OOS_REUSED
  message         TEXT NOT NULL,
  details_json    TEXT CHECK (details_json IS NULL OR json_valid(details_json))
);

-- Backtest-generated predictions live in predictions with context='BACKTEST' and
-- source_run_id = run_id. They are excluded from live scoreboards by context.
```

### 5.13 News and sentiment

`news_items` was defined in 5.5. This block adds matching, lexicon scoring, event flags, and snapshots.

```sql
CREATE TABLE lexicon_versions (
  version         TEXT PRIMARY KEY,                   -- e.g. "2026.12.1"
  description     TEXT,
  checksum        TEXT NOT NULL,
  is_active       INTEGER NOT NULL DEFAULT 0 CHECK (is_active IN (0,1)),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Which instruments a news item is about (rule that matched is kept for audit).
CREATE TABLE news_matches (
  id              TEXT PRIMARY KEY,
  news_id         TEXT NOT NULL REFERENCES news_items(id),
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  match_rule      TEXT NOT NULL,                     -- alias matched, ticker, query, explicit
  relevance       TEXT NOT NULL DEFAULT 'DIRECT' CHECK (relevance IN ('DIRECT','MARKET','SECTOR','WEAK')),
  matched_at      TEXT NOT NULL,
  UNIQUE (news_id, instrument_id)
);
CREATE INDEX idx_news_matches_inst ON news_matches(instrument_id, matched_at DESC);

-- Per-item sentiment per lexicon version (never overwritten for an existing version).
CREATE TABLE sentiment_item_scores (
  news_id         TEXT NOT NULL REFERENCES news_items(id),
  lexicon_version TEXT NOT NULL REFERENCES lexicon_versions(version),
  score           TEXT NOT NULL CHECK (CAST(score AS REAL) BETWEEN -1 AND 1),
  label           TEXT NOT NULL CHECK (label IN ('NEGATIVE','NEUTRAL','POSITIVE')),
  matched_tokens_json TEXT CHECK (matched_tokens_json IS NULL OR json_valid(matched_tokens_json)),
  computed_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (news_id, lexicon_version)
);

-- Classified events (results, dividend, fraud, hack, ...). Can trigger red-flag rules.
CREATE TABLE event_flags (
  id              TEXT PRIMARY KEY,
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  news_id         TEXT REFERENCES news_items(id),
  event_type      TEXT NOT NULL CHECK (event_type IN
                   ('RESULTS','DIVIDEND','BONUS_SPLIT','MANAGEMENT_CHANGE','REGULATORY_ACTION',
                    'FRAUD_INSOLVENCY','UPGRADE_DOWNGRADE','ORDER_WIN','PARTNERSHIP',
                    'HACK_EXPLOIT','REGULATION','LISTING_DELISTING','TOKEN_UNLOCK','OTHER')),
  severity        TEXT NOT NULL DEFAULT 'INFO' CHECK (severity IN ('INFO','WARNING','CRITICAL')),
  occurred_at     TEXT NOT NULL,
  confidence      TEXT,
  details_json    TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_event_flags_inst ON event_flags(instrument_id, occurred_at DESC);

-- Aggregated sentiment at a point in time (append-only snapshot of the engine view).
CREATE TABLE sentiment_aggregates (
  id              TEXT PRIMARY KEY,
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  as_of           TEXT NOT NULL,
  window_hours    INTEGER NOT NULL DEFAULT 336,       -- 14-day window default
  half_life_hours INTEGER NOT NULL,
  score           TEXT NOT NULL,                     -- [-100, 100]
  buzz            TEXT,
  article_count   INTEGER NOT NULL DEFAULT 0,
  positive_count  INTEGER NOT NULL DEFAULT 0,
  neutral_count   INTEGER NOT NULL DEFAULT 0,
  negative_count  INTEGER NOT NULL DEFAULT 0,
  source_diversity INTEGER NOT NULL DEFAULT 0,
  coverage        TEXT NOT NULL,
  events_json     TEXT CHECK (events_json IS NULL OR json_valid(events_json)),
  lexicon_version TEXT NOT NULL,
  formula_version TEXT NOT NULL,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_sentiment_agg_inst ON sentiment_aggregates(instrument_id, as_of DESC);

CREATE TRIGGER sentiment_item_scores_no_update BEFORE UPDATE ON sentiment_item_scores
BEGIN SELECT RAISE(ABORT, 'item sentiment scores are immutable'); END;
CREATE TRIGGER sentiment_item_scores_no_delete BEFORE DELETE ON sentiment_item_scores
BEGIN SELECT RAISE(ABORT, 'item sentiment scores are immutable'); END;
```

Note: a new lexicon version creates new rows in `sentiment_item_scores` and new `sentiment_aggregates`; old rows are kept so past recommendations keep the sentiment they used.

### 5.14 Performance metrics and scoreboards

```sql
CREATE TABLE metric_definitions (
  code            TEXT PRIMARY KEY,                   -- HIT_RATE, WIN_RATE, AVG_R, MAX_DRAWDOWN, BRIER, ...
  name            TEXT NOT NULL,
  description     TEXT NOT NULL,
  unit            TEXT NOT NULL,                      -- pct, ratio, currency, count, r
  formula_version TEXT NOT NULL,
  is_higher_better INTEGER CHECK (is_higher_better IS NULL OR is_higher_better IN (0,1))
);

-- Computed scoreboards are immutable snapshots. New outcomes create new snapshots.
CREATE TABLE scoreboard_snapshots (
  id              TEXT PRIMARY KEY,
  computed_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  scope           TEXT NOT NULL CHECK (scope IN ('OVERALL','LABEL','MODEL','MARKET','HORIZON','CONFIDENCE_BUCKET','BENCHMARK')),
  filter_json     TEXT NOT NULL CHECK (json_valid(filter_json)),
  filter_hash     TEXT NOT NULL,
  ledger_counter  INTEGER NOT NULL,                   -- count of outcomes at computation
  sample_count    INTEGER NOT NULL,
  metrics_json    TEXT NOT NULL CHECK (json_valid(metrics_json)),
  calibration_json TEXT CHECK (calibration_json IS NULL OR json_valid(calibration_json)),
  warnings_json   TEXT CHECK (warnings_json IS NULL OR json_valid(warnings_json)),
  small_sample    INTEGER NOT NULL DEFAULT 0 CHECK (small_sample IN (0,1))
);
CREATE INDEX idx_scoreboard_hash ON scoreboard_snapshots(filter_hash, computed_at DESC);

-- Skill gate checks for ML/Kronos models (history kept).
CREATE TABLE model_skill_checks (
  id              TEXT PRIMARY KEY,
  model_id        TEXT NOT NULL REFERENCES model_versions(id),
  evaluated_at    TEXT NOT NULL,
  scope           TEXT NOT NULL,
  sample_count    INTEGER NOT NULL,
  model_hit_rate  TEXT,
  baseline_hit_rate TEXT,
  p_value         TEXT,
  passed          INTEGER NOT NULL CHECK (passed IN (0,1)),
  action          TEXT NOT NULL CHECK (action IN ('KEEP_WEIGHT','REDUCE','ZERO_WEIGHT','RESTORE_WEIGHT','NO_CHANGE')),
  reason          TEXT
);

-- Paper account performance snapshots (append-only).
CREATE TABLE paper_performance_snapshots (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL REFERENCES paper_accounts(id),
  as_of           TEXT NOT NULL,
  metrics_json    TEXT NOT NULL CHECK (json_valid(metrics_json)),
  benchmark_json  TEXT CHECK (benchmark_json IS NULL OR json_valid(benchmark_json)),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_paper_perf_account ON paper_performance_snapshots(account_id, as_of DESC);

CREATE TRIGGER scoreboard_snapshots_no_update BEFORE UPDATE ON scoreboard_snapshots
BEGIN SELECT RAISE(ABORT, 'scoreboard snapshots are immutable'); END;
CREATE TRIGGER scoreboard_snapshots_no_delete BEFORE DELETE ON scoreboard_snapshots
BEGIN SELECT RAISE(ABORT, 'scoreboard snapshots are immutable'); END;
```

### 5.15 Application settings and operations

```sql
CREATE TABLE settings (
  key             TEXT PRIMARY KEY,
  value_json      TEXT NOT NULL CHECK (json_valid(value_json)),
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_by      TEXT NOT NULL DEFAULT 'USER'
);
CREATE TABLE settings_history (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  key             TEXT NOT NULL,
  old_json        TEXT CHECK (old_json IS NULL OR json_valid(old_json)),
  new_json        TEXT NOT NULL CHECK (json_valid(new_json)),
  changed_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  changed_by      TEXT NOT NULL CHECK (changed_by IN ('USER','SYSTEM','MIGRATION','DEFAULT')),
  reason          TEXT
);
CREATE TRIGGER settings_history_no_update BEFORE UPDATE ON settings_history
BEGIN SELECT RAISE(ABORT, 'settings history is append-only'); END;
CREATE TRIGGER settings_history_no_delete BEFORE DELETE ON settings_history
BEGIN SELECT RAISE(ABORT, 'settings history is append-only'); END;

-- Immutable snapshot payloads referenced by recommendations/backtests.
CREATE TABLE snapshots (
  id              TEXT PRIMARY KEY,                   -- snp_...
  kind            TEXT NOT NULL CHECK (kind IN ('SETTINGS','WEIGHTS','THRESHOLDS','CALENDAR','COST_PRESET','ENGINE_VERSIONS')),
  payload_json    TEXT NOT NULL CHECK (json_valid(payload_json)),
  payload_sha256  TEXT NOT NULL,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TRIGGER snapshots_no_update BEFORE UPDATE ON snapshots
BEGIN SELECT RAISE(ABORT, 'snapshots are immutable'); END;
CREATE TRIGGER snapshots_no_delete BEFORE DELETE ON snapshots
BEGIN SELECT RAISE(ABORT, 'snapshots are immutable'); END;

CREATE TABLE audit_log (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  action          TEXT NOT NULL,                      -- WEIGHT_CHANGED, PROMOTION, ROLLBACK, IMPORT, RESET_ACCOUNT, ...
  entity_type     TEXT,
  entity_id       TEXT,
  actor           TEXT NOT NULL CHECK (actor IN ('USER','SYSTEM','SCHEDULE')),
  details_json    TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  trace_id        TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_audit_time ON audit_log(created_at DESC);
CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

CREATE TABLE jobs (
  id              TEXT PRIMARY KEY,                   -- job_...
  type            TEXT NOT NULL,
  params_json     TEXT NOT NULL CHECK (json_valid(params_json)),
  idempotency_key TEXT UNIQUE,
  state           TEXT NOT NULL DEFAULT 'QUEUED'
                  CHECK (state IN ('QUEUED','RUNNING','PAUSED','CANCELLING','CANCELLED','DONE','FAILED','PARTIAL')),
  progress_pct    INTEGER NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
  message         TEXT,
  checkpoint_json TEXT CHECK (checkpoint_json IS NULL OR json_valid(checkpoint_json)),
  result_ref      TEXT,
  error           TEXT,
  priority        INTEGER NOT NULL DEFAULT 5,
  attempts        INTEGER NOT NULL DEFAULT 0,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  started_at      TEXT,
  finished_at     TEXT
);
CREATE INDEX idx_jobs_state ON jobs(state, priority, created_at);

CREATE TABLE job_log (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id          TEXT NOT NULL REFERENCES jobs(id),
  level           TEXT NOT NULL CHECK (level IN ('INFO','WARN','ERROR')),
  message         TEXT NOT NULL,
  details_json    TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE schedules (
  name            TEXT PRIMARY KEY,                   -- DAILY_STOCK_REFRESH, EVALUATION_DUE, ...
  cron_expr       TEXT NOT NULL,
  timezone        TEXT NOT NULL,
  enabled         INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
  last_run_at     TEXT,
  last_status     TEXT,
  params_json     TEXT CHECK (params_json IS NULL OR json_valid(params_json))
);

CREATE TABLE source_health (
  source          TEXT PRIMARY KEY,
  status          TEXT NOT NULL CHECK (status IN ('UP','DEGRADED','DOWN','NEVER_RUN')),
  last_success_at TEXT,
  last_error_at   TEXT,
  last_error      TEXT,
  latency_ms      INTEGER,
  rows_last_fetch INTEGER,
  request_budget_json TEXT CHECK (request_budget_json IS NULL OR json_valid(request_budget_json)),
  checked_at      TEXT
);

CREATE TABLE data_quality_log (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  instrument_id   TEXT REFERENCES instruments(id),
  source          TEXT,
  data_type       TEXT NOT NULL,
  issue_type      TEXT NOT NULL CHECK (issue_type IN
                   ('INVALID_ROW','DUPLICATE','GAP','OUTLIER','OUT_OF_SESSION','STALE','UNEXPLAINED_ACTION','SCHEMA_MISMATCH')),
  severity        TEXT NOT NULL CHECK (severity IN ('INFO','WARN','ERROR')),
  payload_json    TEXT CHECK (payload_json IS NULL OR json_valid(payload_json)),
  detected_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  resolved_at     TEXT
);
CREATE INDEX idx_quality_inst ON data_quality_log(instrument_id, detected_at DESC);

CREATE TABLE instrument_quality (
  instrument_id   TEXT PRIMARY KEY REFERENCES instruments(id),
  quality_score   INTEGER NOT NULL CHECK (quality_score BETWEEN 0 AND 100),
  reasons_json    TEXT CHECK (reasons_json IS NULL OR json_valid(reasons_json)),
  last_bar_at     TEXT,
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE http_cache (
  cache_key       TEXT PRIMARY KEY,                   -- hash(url + params)
  source          TEXT NOT NULL,
  url             TEXT NOT NULL,
  status_code     INTEGER,
  etag            TEXT,
  last_modified   TEXT,
  body_path       TEXT,                                -- relative file in cache/ or NULL
  body_sha256     TEXT,
  fetched_at      TEXT NOT NULL,
  expires_at      TEXT
);

CREATE TABLE backup_runs (
  id              TEXT PRIMARY KEY,                   -- bkp_...
  kind            TEXT NOT NULL CHECK (kind IN ('EXPORT','IMPORT_VALIDATE','IMPORT_APPLY','SCHEDULED','SAFETY')),
  format_version  TEXT NOT NULL,
  app_version     TEXT NOT NULL,
  schema_version  TEXT NOT NULL,
  archive_path    TEXT,
  manifest_sha256 TEXT,
  size_bytes      INTEGER,
  status          TEXT NOT NULL CHECK (status IN ('RUNNING','DONE','FAILED','REJECTED')),
  counts_json     TEXT CHECK (counts_json IS NULL OR json_valid(counts_json)),
  error           TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  finished_at     TEXT
);

CREATE TABLE alerts (
  id              TEXT PRIMARY KEY,
  alert_type      TEXT NOT NULL,                      -- TRIGGER_HIT, STALE_DATA, LIMIT_BREACH, MODEL_DEGRADED, BACKUP_OLD, ...
  severity        TEXT NOT NULL CHECK (severity IN ('INFO','WARNING','CRITICAL')),
  title           TEXT NOT NULL,
  body            TEXT,
  entity_type     TEXT,
  entity_id       TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  read_at         TEXT,
  dismissed_at    TEXT
);

CREATE TABLE schema_migrations (
  version         INTEGER PRIMARY KEY,
  filename        TEXT NOT NULL,
  checksum        TEXT NOT NULL,
  applied_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Manifest of immutable Parquet files (section 7).
CREATE TABLE parquet_files (
  id              TEXT PRIMARY KEY,                   -- pq_...
  dataset         TEXT NOT NULL CHECK (dataset IN
                   ('CANDLES','CANDLES_INTRADAY','INDICATORS','FEATURES','NEWS','BACKTEST_TRADES',
                    'BACKTEST_EQUITY','BACKTEST_DECISIONS','PORTFOLIO_VALUATIONS')),
  relative_path   TEXT NOT NULL UNIQUE,
  partition_key   TEXT NOT NULL,                      -- market=.../timeframe=.../year=...
  schema_version  TEXT NOT NULL,
  row_count       INTEGER NOT NULL,
  min_ts          TEXT,
  max_ts          TEXT,
  bytes           INTEGER NOT NULL,
  sha256          TEXT NOT NULL,
  status          TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','RETIRED')),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  retired_at      TEXT
);
CREATE INDEX idx_parquet_dataset ON parquet_files(dataset, status, partition_key);
```

---

### 5.16 Replay sessions and assistant history (added by documentation review RV-DB-03)

```sql
-- Mutable replay session state (not part of the ledger). Replay practice trades use paper tables with account_type='REPLAY'.
CREATE TABLE replay_sessions (
  id              TEXT PRIMARY KEY,                   -- rpl_...
  instrument_id   TEXT NOT NULL REFERENCES instruments(id),
  timeframe       TEXT NOT NULL,
  start_time      TEXT NOT NULL,                      -- first bar of the session (UTC)
  end_time        TEXT,                               -- optional end bound
  revealed_index  INTEGER NOT NULL DEFAULT 0 CHECK (revealed_index >= 0),
  total_bars      INTEGER NOT NULL CHECK (total_bars > 0),
  speed           TEXT NOT NULL DEFAULT 'STEP' CHECK (speed IN ('STEP','RUN','INSTANT')),
  account_id      TEXT REFERENCES paper_accounts(id), -- isolated REPLAY practice account
  status          TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','PAUSED','ENDED','DISCARDED')),
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  CHECK (revealed_index <= total_bars)
);
CREATE INDEX idx_replay_sessions_status ON replay_sessions(status, updated_at DESC);

-- Local assistant history. Never uploaded; excluded from backups by default; no credentials stored.
CREATE TABLE assistant_conversations (
  id              TEXT PRIMARY KEY,                   -- con_...
  context         TEXT NOT NULL DEFAULT 'LIVE' CHECK (context IN ('LIVE','REPLAY')),
  title           TEXT NOT NULL,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE assistant_messages (
  id               TEXT PRIMARY KEY,                  -- msg_...
  conversation_id  TEXT NOT NULL REFERENCES assistant_conversations(id) ON DELETE CASCADE,
  role             TEXT NOT NULL CHECK (role IN ('USER','ASSISTANT')),
  text             TEXT NOT NULL,
  citations_json   TEXT CHECK (citations_json IS NULL OR json_valid(citations_json)),
  helpful          INTEGER CHECK (helpful IS NULL OR helpful IN (0,1)),
  comment          TEXT,
  trace_id         TEXT,
  created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_assistant_messages_conv ON assistant_messages(conversation_id, created_at);
-- Answer text and citations never change; only the helpful/comment feedback columns may be set once.
CREATE TRIGGER assistant_messages_text_immutable BEFORE UPDATE OF conversation_id, role, text, citations_json, trace_id, created_at ON assistant_messages
BEGIN SELECT RAISE(ABORT, 'assistant message text and citations are immutable'); END;
CREATE TRIGGER assistant_messages_feedback_once BEFORE UPDATE OF helpful, comment ON assistant_messages
WHEN OLD.helpful IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'assistant feedback can be set only once'); END;
```
- Conversation deletion ("Clear history") deletes the conversation and its messages (including feedback) in one confirmed transaction. This is allowed because assistant history is not ledger data and is excluded from backups by default. Deleting a conversation never touches recommendations, ledger rows, or paper trading records.

## 6. Parquet datasets (large historical data)

### 6.1 Technology and rules
- Writer/reader: `pyarrow` (Apache-2.0) with pandas conversion at the repository boundary. Snappy compression (default) or ZSTD.
- Every file is **immutable**: written to `parquet/.tmp/<uuid>.parquet`, fsynced, checksummed, atomically renamed into its partition folder, then registered in `parquet_files` in one SQLite transaction. A crash before registration leaves an unregistered `.tmp` file that cleanup deletes.
- Partition folders use Hive-style keys: `dataset/market=IN_STOCK/timeframe=1d/year=2026/part-<uuid>.parquet`. Partition columns are repeated inside the file for schema completeness.
- Readers open only files listed as `ACTIVE` in `parquet_files` for the requested dataset and partition, pass filters (`instrument_id`, date range) for row-group pruning, and dedupe by dataset-specific unique keys.
- A scheduled verifier checks file existence, size, and sha256 for active files (sampled daily; full monthly and before backups).
- Compaction: when a partition has many small files (for example > 20), a job merges them into one new file (same schema version, dedupe by unique key), registers it, marks old files `RETIRED`, and deletes retired files after 14 days.
- Schema version is part of the file name metadata and `parquet_files.schema_version`; readers support the current and previous version via column mapping. No in-place schema change.

### 6.2 Dataset catalogue

**CANDLES** — full historical daily/weekly/monthly candles and older daily bars.
- Partition: `market=<market>/timeframe=<tf>/year=<YYYY>` (daily and above); intraday goes to CANDLES_INTRADAY.
- Columns: `instrument_id`, `market`, `exchange`, `symbol`, `timeframe`, `open_time`, `open`, `high`, `low`, `close`, `volume`, `amount`, `is_final`, `source`, `known_at`, `ingested_at`, `data_version`, `adj_prices_flag` (raw stored; adjustments computed on read). Prices, amounts, and crypto quantities stored as `decimal128(28,10)` (scale 10; documented in file metadata; resolves open question 1 in section 14). JSON payloads keep decimal strings.
- Unique key on read: `(instrument_id, timeframe, open_time, source)`; on duplicates keep the row with the newest `ingested_at`.
- Split rule: SQLite keeps the latest 500 final bars per instrument/timeframe (configurable); older bars live only here.

**CANDLES_INTRADAY** — 1m, 5m, 15m, 60m, 4h history older than the hot window.
- Partition: `market=<market>/timeframe=<tf>/year=<YYYY>/month=<MM>`.
- Same columns as CANDLES. Retention: 1m/5m default 90 days in SQLite then archive up to configured keep period; configurable pruning.

**INDICATORS** — computed indicator history for charts/research (optional, derived).
- Partition: `dataset/indicator_id=<id>/timeframe=<tf>/year=<YYYY>`.
- Columns: `instrument_id`, `timeframe`, `as_of_bar`, `indicator_id`, `params_hash`, `formula_version`, `value_json` (or typed columns per indicator), `computed_at`.
- Rebuildable; deleting an old indicator archive is safe (recomputed on demand).

**FEATURES** — ML training feature rows (point-in-time).
- Partition: `market=<market>/horizon=<h>/year=<YYYY>`.
- Columns: `instrument_id`, `as_of_bar`, `feature_set_version`, `feature_json` (or explicit columns for stable features), `label_return`, `label_class`, `label_end_bar`, `known_at_max`, `dataset_hash`, `created_at`.
- Rows are written once per feature-set build; a new build writes new files with a new `dataset_hash`.

**NEWS** — archived news items older than 90 days.
- Partition: `year=<YYYY>/month=<MM>`.
- Columns: `id`, `title`, `source_name`, `url`, `url_sha256`, `published_at`, `query`, `language`, `known_at`, `ingested_at`, `matched_instruments_json`, `sentiment_json` (per lexicon version scores), `event_types_json`.
- SQLite keeps a stub row (id, title, source, url, published_at, archived=1) so joins to matches still work.

**BACKTEST_TRADES**, **BACKTEST_EQUITY**, **BACKTEST_DECISIONS** — per-run detail.
- Layout: `backtests/backtest_id=<id>/trades.parquet`, `equity.parquet`, `decisions.parquet`.
- `BACKTEST_EQUITY`: `bar_time`, `date`, `equity`, `cash`, `invested`, `open_risk`, `drawdown_pct`, `benchmark_equity`.
- `BACKTEST_DECISIONS`: `bar_time`, `instrument_id`, `label`, `score`, `confidence`, `stop`, `target`, `rr`, `action` (only if the run chose to persist decisions; default on for recommendation-engine runs).
- Paths are recorded in `backtest_runs`; `parquet_files` registers them for checksum tracking.

**PORTFOLIO_VALUATIONS** — archived daily portfolio snapshots older than the current year.
- Partition: `scope=<scope>/year=<YYYY>`.
- Columns mirror `portfolio_valuations` plus `snapshot_date`, `revision`, `currency`, values, `source`, `created_at`.
- SQLite keeps the latest row per scope/date plus the current year for fast charts; older rows archive and are read merged.

### 6.3 Read path (hot + archive)
Repositories expose dataset reads (`CandleRepository.get_series(instrument_id, timeframe, from, to)`):
1. Query SQLite hot rows in range.
2. Find active Parquet files for the dataset/partition overlapping the range, read with column projection and filters.
3. Concatenate, dedupe by unique key preferring newer `ingested_at`, sort by time, validate invariants (positive, high ≥ low), and return a `CandleSeries` with a `data_hash`.
4. If a Parquet file is missing or fails checksum, raise a storage error, log it, and mark affected data stale; the App never silently returns partial data as complete.

### 6.4 Archive job
`archive_datasets` (scheduled weekly and after large ingests): computes cut-off windows, reads rows from SQLite that fall outside hot windows, writes partitioned files (one per instrument-year batch, bounded file size ~64–256 MB), registers them, verifies counts, then deletes the moved rows from SQLite inside a transaction and records a checkpoint. Safe to resume after crash: rereads from SQLite and dedupes on write; deletion only happens after registration and verification.

---

## 7. Immutability, corrections, and verification ("never overwritten")

### 7.1 What is immutable
| Table | Rule | How change happens |
|---|---|---|
| `predictions` | No UPDATE/DELETE (triggers) | New prediction row with `supersedes_prediction_id` and reason |
| `prediction_snapshots` | No UPDATE/DELETE; one row per prediction | New prediction + snapshot supersedes the old |
| `prediction_events`, `outcomes` | Append-only | New event/outcome row (uniqueness blocks duplicate FINAL outcome) |
| `recommendations` | No UPDATE/DELETE | Lifecycle in `prediction_events` + `prediction_status` pointer |
| `forecast_details` | No UPDATE/DELETE | New prediction row |
| `risk_profile_versions`, `cash_entries`, `investment_transactions`, `financial_goal_events`, `settings_history`, `audit_log`, `snapshots` | Append-only | New row (superseding/correction entry) |
| `paper_fills`, `paper_cash_ledger`, `paper_tax_entries` | Append-only | Reversing entry referencing the original |
| `portfolio_valuations`, `portfolio_position_snapshots`, `scoreboard_snapshots`, `sentiment_item_scores` | Append-only | New revision / new snapshot / new lexicon version |
| SQLite rows for entities in Parquet (news, candles moved to archive) | Delete from SQLite allowed only after verified Parquet registration; logical content stays immutable | Archive row is authoritative |

Mutable by design (not part of the ledger): instruments metadata, watchlist, jobs, paper_orders status/updated_at, paper_positions cache, existing_positions cache, prediction_status pointer, alerts read/dismissed, data_quality_log resolved_at, source_health, schedules, settings current values, backtest_runs progress, replay sessions.

### 7.2 Correction and supersession patterns
- **Prediction correction** (for example a data bug was found): insert a new prediction with `supersedes_prediction_id` pointing to the old one and `supersede_reason`; insert `CORRECTED` and `SUPERSEDED` events on the old prediction; the new prediction gets its own snapshot and is scored independently. The old one stays in all scoreboards under its original date unless the scoreboard filter excludes superseded rows (a flag is shown in the UI and in exports).
- **Paper fill correction:** reversing `paper_fills` row is not allowed; correction uses a new `paper_cash_ledger` entry with `entry_type='REVERSAL'` and `reverses_entry_id`, plus a new fill with `fill_reason='MANUAL'` and an audit entry.
- **Portfolio value correction:** new row with higher `revision`, notes explain why.
- **Model retirement/replacement:** `model_versions.status` changes are tracked by `promoted_at`/`retired_at`; the row's spec, metrics, and artifacts are not edited after promotion. A model card change requires a new version row.

### 7.3 Snapshot hash chain and verification job
- Each `prediction_snapshots` row stores `payload_sha256 = sha256(canonical_json(payload))` and `prev_snapshot_sha256` = the hash of the previous snapshot for the same instrument (ordered by prediction `created_at`, tie-broken by `id`).
- A verifier job (`verify_ledger`) recomputes every hash in batches, checks the chain link per instrument, checks that trigger-enforced tables had no silent edits, verifies `outcome` uniqueness, checks that `prediction_status` matches replaying events from the start, and reports any mismatch with row ids.
- The verifier runs daily and before every backup. The result is written to `audit_log` and shown in Data Health. A mismatch is a critical alert; the App never auto-repairs ledger data, it reports and points to the latest verified backup.
- Backup archives include the ledger snapshot and a manifest hash; restore verifies checksums before swapping the database in.

---

## 8. Relationships and referential rules

### 8.1 Foreign-key map (main links)
| Child table | Parent | On delete | Rule in service layer |
|---|---|---|---|
| `risk_profile_limits` | `risk_profile_versions` | RESTRICT | Versions never deleted. |
| `financial_goals.linked_cash_account_id` | `cash_accounts` | SET NULL | Unlinking a goal keeps both; UI warns. |
| `financial_goal_events.goal_id` | `financial_goals` | RESTRICT | Goals are cancelled/archived, not deleted if events exist. |
| `cash_accounts.linked_goal_id` | `financial_goals` | SET NULL | A goal can link to one protected savings account; one account can serve several goals via `cash_entries.linked_goal_id` if needed. |
| `cash_entries.account_id` | `cash_accounts` | RESTRICT | Accounts archive, entries never delete. |
| `investment_transactions.instrument_id` | `instruments` | RESTRICT | Instruments stay even if delisted. |
| `existing_positions.instrument_id` | `instruments` | CASCADE (cache only) | Rebuildable. |
| `holding_flags.instrument_id` | `instruments` | CASCADE | Tiny user context flag. |
| `candles.instrument_id` | `instruments` | RESTRICT | Archived before any cleanup. |
| `fundamentals_snapshots.instrument_id` | `instruments` | RESTRICT | Never deleted. |
| `fundamental_metrics.snapshot_id` | `fundamentals_snapshots` | CASCADE | Metrics belong to one snapshot. |
| `news_matches.news_id` / `.instrument_id` | `news_items` / `instruments` | CASCADE / RESTRICT | Match rows are derived and may be rebuilt. |
| `sentiment_item_scores.news_id` | `news_items` | RESTRICT | Archived news keeps a stub; scores stay. |
| `predictions.instrument_id` | `instruments` | RESTRICT | Ledger rows never lose their instrument. |
| `predictions.model_id` | `model_versions` | RESTRICT | Referenced models cannot be deleted. |
| `predictions.supersedes_prediction_id` | `predictions` | RESTRICT | Chain stays intact. |
| `prediction_snapshots.prediction_id` | `predictions` | RESTRICT | 1:1 immutable. |
| `prediction_events.prediction_id` | `predictions` | RESTRICT | Append-only. |
| `prediction_status.prediction_id` | `predictions` | RESTRICT | Pointer only. |
| `forecast_details.prediction_id` | `predictions` | RESTRICT | 1:1 immutable. |
| `outcomes.prediction_id` | `predictions` | RESTRICT | Append-only. |
| `recommendations.prediction_id` | `predictions` | RESTRICT | 1:1 for RECOMMENDATION kind. |
| `recommendation_triggers.prediction_id` | `predictions` | RESTRICT | Operational rows may be cancelled. |
| `watchlist_items.instrument_id` | `instruments` | CASCADE | User list. |
| `paper_accounts` (self `reset_from_account_id`) | `paper_accounts` | SET NULL | Reset chain. |
| `paper_orders.account_id` / `.instrument_id` / `.linked_prediction_id` | accounts / instruments / predictions | RESTRICT | Orders stay for history. |
| `paper_fills.order_id` | `paper_orders` | RESTRICT | Fills never delete. |
| `paper_positions.account_id` / `.instrument_id` | accounts / instruments | CASCADE (cache) | Rebuildable. |
| `paper_cash_ledger.account_id` | `paper_accounts` | RESTRICT | Ledger stays. |
| `paper_performance_snapshots.account_id` | `paper_accounts` | RESTRICT | History stays. |
| `portfolio_position_snapshots.valuation_id` | `portfolio_valuations` | RESTRICT | Snapshot rows stay together. |
| `backtest_trades.run_id` | `backtest_runs` | CASCADE | Trades belong to a run; full detail also in Parquet. |
| `backtest_metrics.run_id` | `backtest_runs` | CASCADE | Same. |
| `model_versions.parent_model_id` | `model_versions` | RESTRICT | Lineage stays. |
| `calibration_factors.model_id` | `model_versions` | RESTRICT | History stays. |
| `model_skill_checks.model_id` | `model_versions` | RESTRICT | History stays. |
| `training_runs.model_id` | `model_versions` | SET NULL | A failed run may have no model. |
| `jobs` references | by `result_ref` text only | — | No FK across job types. |

### 8.2 Cross-table invariants enforced in services + tests
1. A recommendation exists only for a prediction with `kind='RECOMMENDATION'`; a forecast detail only for `kind='MODEL_FORECAST'`.
2. A prediction accepted for BUY or BUY MORE has a risk plan with stop, T2 and primary R:R; this is also a `CHECK` on `recommendations`.
3. `outcomes` counts cannot exceed one FINAL per prediction; scoreboards read only FINAL outcomes for hit rate and PARTIAL_T1 for info.
4. `paper_positions.quantity >= 0` and paper sells cannot exceed holdings (service + check).
5. Paper cash balance can never be spent below zero: a buy is rejected unless `cash_balance >= value + costs` (service uses the ledger, not the cache).
6. Tradable capital = sum of `AVAILABLE_CASH` accounts only. Protected savings (`PROTECTED_SAVINGS`, `EMERGENCY_FUND`) are excluded in every risk and sizing query.
7. A recommendation's "held" context can come from `existing_positions` (real holdings transactions), `holding_flags`, or `paper_positions`; the chosen source is stored in `position_source`.
8. The ledger's stored `band_pct`, `valid_until`, and horizon never change; outcome evaluation always reads them from the prediction row.
9. Backtest and replay predictions (`context='BACKTEST'|'REPLAY'`) are never included in live scoreboards.
10. Settings snapshots used by a recommendation exist in `snapshots` and match `recommendations.settings_snapshot_id` / `weights_used_json`.

### 8.3 Idempotency and uniqueness keys
- Data ingest: `candles` PK; `news_items.url_sha256`; `fundamentals_snapshots` unique key; `corporate_actions` unique key.
- Jobs: `jobs.idempotency_key`; orders: `paper_orders.idempotency_key`; fills: unique `(order_id, fill_bar_time)`; outcomes: unique `(prediction_id, kind)`.
- Backtests: unique `(config_hash, data_snapshot_hash)` lets the UI find an existing run for identical settings.
- Portfolio valuations: unique `(scope, snapshot_date, currency, revision)`.

---

## 9. Views and key queries

These views are convenience and contract examples. Official money math uses Decimal in the backend.

```sql
-- 1. Active recommendation per instrument (latest LIVE active).
CREATE VIEW v_active_recommendations AS
SELECT r.prediction_id, r.instrument_id, r.label, r.composite_score, r.confidence,
       r.entry_price, r.stop_price, r.target_1, r.target_2, r.rr_primary,
       r.suggested_units, r.max_loss, p.created_at, p.valid_until, p.horizon_label,
       ps.status
FROM recommendations r
JOIN predictions p ON p.id = r.prediction_id
JOIN prediction_status ps ON ps.prediction_id = r.prediction_id
WHERE ps.status IN ('ACTIVE','TRIGGERED') AND p.context = 'LIVE';

-- 2. Existing real holdings with current value (cache joined to latest price).
CREATE VIEW v_existing_positions AS
SELECT ep.instrument_id, i.symbol, i.name, ep.quantity, ep.avg_cost, ep.invested_cost,
       ep.currency, ep.last_price, ep.market_value, ep.unrealized_pl, ep.is_active
FROM existing_positions ep
JOIN instruments i ON i.id = ep.instrument_id
WHERE CAST(ep.quantity AS REAL) > 0 AND ep.is_active = 1;

-- 3. Paper account balances from the ledger.
CREATE VIEW v_paper_balances AS
SELECT a.id AS account_id, a.name, a.currency, a.status,
       CAST(a.starting_cash AS REAL) + COALESCE(SUM(CAST(c.amount AS REAL)), 0) AS balance
FROM paper_accounts a
LEFT JOIN paper_cash_ledger c ON c.account_id = a.id
GROUP BY a.id;

-- 4. Money available for trading per currency (excludes protected savings).
SELECT currency, tradable_cash FROM v_tradable_cash;

-- 5. Latest completed outcomes for the live scoreboard (no backtests/replays).
SELECT o.outcome, COUNT(*) AS n
FROM outcomes o
JOIN predictions p ON p.id = o.prediction_id
WHERE o.kind = 'FINAL' AND p.context = 'LIVE'
GROUP BY o.outcome;

-- 6. Predictions due for evaluation.
SELECT p.id, p.instrument_id, p.horizon_label, p.eval_due_at, p.band_pct
FROM predictions p
JOIN prediction_status ps ON ps.prediction_id = p.id
WHERE ps.status IN ('ACTIVE','TRIGGERED') AND p.eval_due_at <= ?
ORDER BY p.eval_due_at;

-- 7. Verify snapshot chain for one instrument (run in the verifier).
SELECT s.prediction_id, s.payload_sha256, s.prev_snapshot_sha256
FROM prediction_snapshots s
JOIN predictions p ON p.id = s.prediction_id
WHERE p.instrument_id = ?
ORDER BY p.created_at, p.id;

-- 8. Active Parquet files for a candle date range (manifest-driven read).
SELECT relative_path, partition_key, schema_version
FROM parquet_files
WHERE dataset = 'CANDLES' AND status = 'ACTIVE'
  AND partition_key LIKE 'market=IN_STOCK/timeframe=1d/year=2026%';
```

Additional views recommended at implementation time: `v_net_worth_latest`, `v_portfolio_history` (from `portfolio_valuations` latest revision per date), `v_paper_positions_value`, `v_active_watchlist` (instruments with WATCHLIST label plus note), and `v_unread_alerts`.

---

## 10. Migrations and schema evolution

- `migrations/0001_init.sql` creates everything above (tables and views; triggers last). Every later change is a new numbered file with a checksum in `schema_migrations`. `PRAGMA user_version` equals the highest applied version.
- Runner steps: open DB → check `user_version` → if pending migrations: take an automatic file-level backup (`sqlite3.Connection.backup`) → begin `BEGIN IMMEDIATE` → apply SQL → run post-migration integrity queries → commit → update `user_version`. Failure: `ROLLBACK`, restore is unnecessary (transaction failed), report plain-language error, keep backup.
- Allowed forward changes: add nullable columns, add tables/indexes/triggers, create new tables for data copy, add CHECKs on new tables. Destructive changes follow the expand-copy-contract pattern: (1) add new structure, (2) backfill in a background job with checkpoints, (3) verify counts and hashes, (4) drop old structure in a later migration. Never change or reinterpret existing ledger rows; if a value format must change, the new data is a new column filled by supersession rows, and the verifier records the conversion.
- SQLite table rebuilds (when a column cannot be added with ALTER) use the documented 12-step procedure: disable FKs inside the migration transaction, create new table, copy rows, drop old, rename, recreate triggers/indexes/views, `PRAGMA foreign_key_check`, commit. Ledger tables are copied row-for-row with identical values.
- After any migration, the ledger verifier and parquet manifest verifier run; failure blocks startup with a restore prompt.
- Downgrade is not supported. The route back is the automatic pre-migration backup, listed in Backup & Restore.

---

## 11. Backup and restore (database aspects)

- **Export:** SQLite online backup API creates `finance.db` snapshot in a temp folder while the app runs; include `manifest.json` (format_version, app_version, schema_version, created_at, sections, per-table counts, date ranges, sha256 per member, `keys_excluded: true`), all active Parquet files needed to satisfy the chosen sections (or their manifest plus files, depending on the "include archived history" option), model registry metadata (not weights by default), and a `README.txt`.
- **Import validation:** check archive paths (no absolute paths, no `..`), manifest version, checksums, schema version compatibility (same or older; never newer than the app), SQLite integrity on the staged DB, ledger verifier on the staged DB, and Parquet manifest consistency (every registered active file exists and matches sha256). Preview shows row counts and date ranges.
- **Apply (replace):** automatic safety backup of current data → pause jobs and close connections → swap staged DB and Parquet folder into place atomically per directory with rollback marker → run pending migrations if older schema (after backing up again) → verify → clear caches → audit entry. On any failure, restore the safety backup.
- **Merge (P1):** attach imported DB, union by primary keys; append-only tables insert only new ids; conflicts are reported and skipped; derived caches (existing_positions, paper_positions, prediction_status, scoreboards) are rebuilt, not merged; Parquet files are copied with hash check and manifest dedupe. Ledger rows are never overwritten; a conflicting id is reported.
- **Parquet in backups:** files are copied verbatim (already immutable, checksummed). The manifest inside the archive doubles as verification. Restoring without archived history leaves the archive absent and marks affected ranges as "history not restored"; hot SQLite data still works.
- **Scheduled backup:** daily after scan; keep 7; never deletes user-named exports; every backup run writes `backup_runs` and runs the verifier first.

---

## 12. Retention, growth, and storage estimates

Default retention (configurable in Settings):

| Data | SQLite retention | Parquet retention | Notes |
|---|---|---|---|
| Daily candles | Latest 500 bars per instrument/timeframe | Indefinite | Daily scan universe ~520 stocks + ~20 crypto pairs. |
| Intraday candles | 30 days hot | 90 days (1m/5m), 2 years (60m/4h) default | Prunable. |
| Indicators | Latest per bar needed for UI; calc cache capped | Optional 2 years | Rebuildable. |
| News | 90 days full; older becomes stub | Indefinite (title/source/sentiment) | Stubs keep joins. |
| Predictions, snapshots, outcomes, recommendations | Indefinite | Not archived (optional read-only export) | Small rows; ledger stays in SQLite. |
| Paper fills/ledger | Indefinite | No | User state. |
| Portfolio valuations | Current year + latest | Indefinite | One row per scope/day. |
| Backtest detail | Run header, metrics, summary; trades capped at 20k rows | Full trades/equity/decisions | Large runs keep detail only in Parquet. |
| Features | No | Current + previous dataset builds; older prunable | Training data can be rebuilt (slow); keep last 3 builds by default. |
| Logs/job_log | 30 days | No | Rotating files. |

Rough size anchors (planning, not promises):
- Daily candles: ~520 stocks × 250 bars/year × ~150 bytes ≈ 20 MB/year plus crypto; Parquet compresses to a small fraction.
- Feature table: 500 instruments × 250 rows/year × 200 features ≈ tens of MB per build in Parquet.
- One recommendation prediction + snapshot: 4–12 KB of JSON (evidence, explanation, risk plan); 500 instruments/day scan ≈ 2–6 MB/day; 10 years ≈ 7–20 GB worst case with full daily scans. Mitigation: scans only the chosen scope, snapshots store compact evidence, and an optional archival export keeps old snapshot JSON out of SQLite after N years (ledger header stays). Default: keep snapshots in SQLite; monitor DB size and warn above 5 GB.
- Portfolio valuations: tiny (< 1 MB/year). News metadata: ~1 KB/item; 1,000 items/day ≈ 365 MB/year uncompressed, far less with stubs + Parquet.

Archiving and pruning jobs report rows/bytes freed and never touch ledger tables.

---

## 13. Integrity checks and self-tests

Run on startup (fast subset) and daily (full), results in `audit_log` and Data Health:

1. `PRAGMA integrity_check` and `PRAGMA foreign_key_check`.
2. Trigger presence check: every table listed in 7.1 has its no-update/no-delete trigger; a missing trigger is a critical alert.
3. Ledger verifier: recompute all snapshot hashes, verify per-instrument chain, verify `prediction_status` matches replaying events, verify unique FINAL outcome, verify no LIVE recommendation references a non-existent snapshot.
4. Paper self-check: rebuild `paper_positions` and balances from `paper_fills` + `paper_cash_ledger` + corporate actions and compare with caches; mismatch is critical and blocks new paper orders until resolved by an explicit rebuild.
5. Existing investments self-check: rebuild from `investment_transactions` and compare with `existing_positions`.
6. Money invariant checks: no `paper_positions.quantity < 0`; no cash account balance used below zero; protected savings never linked as tradable; tradable cash view excludes non-AVAILABLE kinds.
7. Parquet verifier: every active file exists with matching size/sha256; no unregistered files in dataset folders; all SQLite hot+archive unique-key duplicates resolved deterministically.
8. Scoreboard consistency: recomputing a small sample of scoreboards from raw outcomes matches stored snapshot.
9. Calendar check: every stock daily candle falls on a trading day (or is logged as an exception).
10. Backup freshness: last successful backup age; stale > 7 days raises an alert.

Repair policy: the App never edits ledger or ledger-like tables. Fixable caches (positions, status pointer, scoreboards, indicator cache) can be rebuilt by explicit jobs that write audit entries. Data problems are reported with row ids and a restore-from-backup path.

---

## 14. Open design questions and notes

1. **Decimal storage for Parquet (resolved by review RV-DB-04):** use `decimal128(28,10)` (scale 10) for prices, amounts, and crypto quantities, because CoinDCX quantity steps can be as small as 1e-8 and `decimal128(18,6)` cannot store them exactly. JSON payloads use decimal strings. The scale is recorded in each Parquet file's metadata and checked on write.
2. **Snapshot archival (resolved by review RV-DB-05):** snapshots stay in SQLite indefinitely in v1 (sizes are small). Archiving JSON payloads to Parquet after 3 years is deferred (P2) and must keep hashes and headers in SQLite.
3. **Real holdings import formats (resolved by review RV-DB-06):** manual entry is the v1 path. A generic user CSV template (instrument identifier, quantity, average cost, date, currency, note) is P2; broker-specific export parsers are out of scope. Schema already supports `source='IMPORT'` and idempotent import hashes.
4. **Goal contributions linkage (resolved by review RV-DB-07):** a goal contribution is a memo only in v1 and never moves money between AVAILABLE_CASH and PROTECTED_SAVINGS; any transfer between those buckets requires its own explicit `cash_entries` transfer.
5. **Watchlist vs WATCHLIST label:** watchlist is a user list; WATCHLIST is a recommendation label produced by scans. The schema keeps them separate; UI may combine them.
6. **Retention defaults for snapshots** are sized for a typical daily beginner-universe scan; full-universe daily scans for years should be measured and the threshold for archive/export tuned. (Deferred: measure in phase 24 and record the result.)

---

## 15. Traceability to requirements and architecture

| Requirement / architecture area | Schema sections |
|---|---|
| User profile, onboarding, risk profile | 5.1 |
| Financial goals, protected savings protection | 5.2, 5.3, 8.2 (rule 6) |
| Available cash vs protected savings | 5.3, views in 9 |
| Existing investments (real holdings) | 5.4, 8.2 (rule 7), 9 (view 2) |
| Market data, instruments, calendar, actions, quotes | 5.5 |
| Historical candles (hot SQLite + Parquet archive) | 5.5, 6.2, 6.3, 6.4 |
| Technical indicators (definitions, values, cache) | 5.6 |
| Predictions and snapshots (never overwritten) | 5.7, 7 |
| Model versions, training runs, calibration | 5.8 |
| Recommendation history and lifecycle | 5.7, 5.9 |
| Paper trades and practice accounts | 5.10 |
| Portfolio history (paper, real, cash, savings, net worth) | 5.11 |
| Backtesting results | 5.12, 6.2 (Parquet per-run detail) |
| News and sentiment | 5.5 (news_items), 5.13, 6.2 (NEWS archive) |
| Performance metrics and scoreboards | 5.14, 5.8 (calibration/skill) |
| Application settings and operations | 5.15 |
| Backup, restore, portability | 11 |
| Migrations | 10 |
| Integrity and append-only enforcement | 7, 13 |
| Data volumes and Parquet split | 2, 6, 12 |

**End of DATABASE_SCHEMA.md**

