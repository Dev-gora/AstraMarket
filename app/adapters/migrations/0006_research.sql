-- 0006_research.sql: research and discovery data. Reference caches, not recommendation history.
CREATE TABLE fundamentals (
  instrument_id  TEXT PRIMARY KEY REFERENCES instruments(id),
  source         TEXT NOT NULL,
  fetched_at     TEXT NOT NULL,
  currency       TEXT,
  annual_json    TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(annual_json)),
  quarterly_json TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(quarterly_json)),
  trailing_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(trailing_json)),
  coverage_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(coverage_json))
);

CREATE TABLE mutual_funds (
  code          TEXT PRIMARY KEY,
  amc           TEXT,
  category      TEXT,
  scheme_type   TEXT,
  name          TEXT NOT NULL,
  plan          TEXT,
  option        TEXT,
  nav           TEXT NOT NULL,
  nav_date      TEXT,
  isin          TEXT,
  fetched_at    TEXT NOT NULL
);
CREATE INDEX idx_mutual_funds_category ON mutual_funds(category);
CREATE INDEX idx_mutual_funds_amc ON mutual_funds(amc);

CREATE TABLE mutual_fund_meta (
  id          TEXT PRIMARY KEY CHECK (id = 'main'),
  source      TEXT,
  nav_date    TEXT,
  schemes     INTEGER NOT NULL DEFAULT 0,
  fetched_at  TEXT
);

CREATE TABLE ipo_issues (
  id            TEXT PRIMARY KEY,
  symbol        TEXT,
  company_name  TEXT NOT NULL,
  status        TEXT,
  issue_price   TEXT,
  issue_size    TEXT,
  issue_type    TEXT,
  segment       TEXT,
  start_date    TEXT,
  end_date      TEXT,
  raw_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(raw_json)),
  fetched_at    TEXT NOT NULL
);
CREATE INDEX idx_ipo_status ON ipo_issues(status);
