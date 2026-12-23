# SECURITY_AND_LOCAL_STORAGE_SPECIFICATION — Local Data, Backups, Credential Protection, Integrity, and Recovery

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `DATABASE_SCHEMA.md`, `TECHNICAL_ARCHITECTURE.md` (sections 8, 23, 24), `MASTER_REQUIREMENTS.md` (sections 13, 16), `API_INTEGRATION_SPECIFICATION.md` (sections 4, 6), `PAPER_TRADING_SPECIFICATION.md`, `UI_UX_SPECIFICATION.md`

---

## 1. Purpose, principles, and threat model

This document specifies how the App stores all user data on the user's own computer, how it protects API credentials, how it backs up, exports, imports, restores, and verifies data, how it moves between devices, and how it recovers from errors. All of the user's state is local: no cloud account, no external database, no telemetry.

### 1.1 Security invariants (must always hold)
1. **Local by default.** One data folder holds the SQLite database, Parquet history, models, backups, logs, and cache. The App binds only to `127.0.0.1`. No telemetry, analytics, crash upload, ads, or third-party tracking.
2. **Credentials never leak.** API keys, tokens, secrets, signatures, and passphrases never appear in source code, configuration files, SQLite, Parquet, logs, error messages, diagnostics, the browser UI or console, CSV/JSON exports, backup archives, or audit entries. They live only in the OS secure store (or the encrypted vault fallback) and are shown masked.
3. **Append-only money and prediction records.** Ledger tables (predictions, snapshots, events, outcomes, paper fills, cash ledger, tax entries, valuations, audit log) cannot be updated or deleted; SQLite triggers enforce it. Corrections are new rows. Backups preserve this.
4. **Verify before trust.** Every backup member, Parquet file, and staged database is checksummed and validated before use. Corruption is detected and reported; the App never silently returns partial or damaged data as complete.
5. **Import never destroys without a safety copy.** Restoring or importing validates everything first, takes an automatic safety backup of current data, applies in a staged, rollback-protected way, verifies, and only then commits.
6. **Encrypt what matters most.** Credentials use the OS secure store or an encrypted vault. Backups can be encrypted with a passphrase. Data files rely on the OS user account and disk encryption, with an optional encrypted data folder planned (P2). All network traffic uses TLS.
7. **Honest recovery.** On corruption or failure the App explains what happened in plain words, keeps the damaged copy for inspection, and offers restore from the latest verified backup. It never hides a failure or auto-repairs ledger data.
8. **Portable by design.** Backups are plain `.zip` archives with relative paths, UTF-8 JSON, UTC timestamps, and cross-platform safe names. They restore on Windows, macOS, and Linux. Secrets are never part of portability; keys are re-entered on a new device.

### 1.2 Threat model (what we defend against)
| Threat | Examples | Main controls |
|---|---|---|
| Another person using the same computer | Sibling opens the App or the data folder | OS user account permissions; optional app lock/PIN (P2); keys in OS keychain; data folder not world-readable |
| Stolen or lost laptop / disk | Device theft, discarded drive | OS disk encryption recommended and checked (warning if off); encrypted backups for off-device copies; no keys in backups |
| Local malware or a malicious process | Reads files or logs, scans source | No secrets in source/config/logs/DB; OS keychain protection; least data retention; redaction |
| A web page attacking the local server | CSRF, DNS rebinding, XSS against localhost | 127.0.0.1 bind, per-launch token, Host/Origin checks, no CORS, CSP `self`, no cookies, no external assets, input validation, output escaping |
| A malicious or broken backup/import file | Path traversal, zip bomb, symlink, tampered DB, bad checksum | Strict validation, size/ratio limits, checksum and integrity checks on staging, safety backup, rollback |
| Credential leakage through output | Key in a log line, error trace, diagnostic bundle, CSV export, backup | Central redaction, secret scanner gate before saving logs/exports/backups, test suite scanning every output path |
| Data corruption | Power loss, crash mid-write, disk error, cloud-sync conflict on the data folder | WAL transactions, atomic file writes, checksums, startup and daily integrity checks, quarantine and restore; warning when the data folder is cloud-synced |
| Accidental user action | Import replace, reset, delete data | Plain confirmation with consequences, automatic safety backup, archive instead of delete for ledger data |
| Supply chain | Tampered dependency | Pinned dependencies with hashes, `pip-audit` at release, bundled frontend assets, no CDN |

### 1.3 Out of scope for v1
Real-money trading and broker order credentials (no such code path exists), multi-user sharing, server hosting, app-level full-disk encryption of the live data folder (planned P2), malware defence beyond normal OS protections, and protection from an attacker who already controls the user's OS account (documented honestly; OS login and disk encryption are the boundary).

---

## 2. Data classification and handling matrix

| Class | Examples | At rest | In backups (default) | In logs | In exports/diagnostics |
|---|---|---|---|---|---|
| **C0 — Code and bundled assets** | Source code, static UI, config defaults, model manifests | App folder; no secrets ever | Not applicable | No | No |
| **C1 — Public market data** | Candles, fundamentals, news headlines, calendars, instruments | SQLite + Parquet; no app encryption | Optional (default ON for SQLite data; Parquet history optional) | Counts/status only | CSV/HTML report export on request; labelled personal use only |
| **C2 — Personal financial data** | Profile, goals, available cash, protected savings, risk profile, watchlist, journal notes, practice accounts/orders/fills, holdings, valuations | SQLite; OS permissions; disk encryption recommended | Default ON (portable personal backup) | Never values; IDs/counts only | Only on explicit user export; never in diagnostics |
| **C3 — Prediction ledger and audit** | Predictions, snapshots, outcomes, recommendations, audit log, backtest results | SQLite (+ Parquet for run detail); append-only triggers | Default ON | IDs/status only | Ledger export on request; personal use only |
| **C4 — Assistant history and derived caches** | Assistant conversations, calc caches, indicator caches, replay sessions | SQLite/cache; rebuildable | Assistant history default OFF; replay sessions ON; caches never | No content | Never unless exported by user |
| **C5 — Credentials** | API keys, API secrets, tokens, refresh tokens, vault passphrase (in memory) | **OS secure store or encrypted vault only** | **NEVER** | **NEVER** | **NEVER** (masked last 4 in Settings only) |
| **C6 — Operating files** | Logs, temp files, staging, import temp, backups, diagnostics | Logs 30-day retention, temp deleted after use | Logs excluded by default | — | Redacted diagnostics only on user action |

Rules:
- C5 data is never written to any SQLite table, Parquet file, JSON config, log file, or zip member. A test scans every file in the data folder and every backup/export archive for known and pattern-matching credential values (section 8.4).
- C2 data is never sent to any network host. Content limits in logs: job logs may include instrument ids, record ids, counts, timings, and error codes; they never include goals, cash amounts, protected savings, notes, or journal text.
- Backups are personal; the archive and README state that they may contain licensed market data and personal financial information and must not be shared.

---

## 3. Local storage layout and filesystem rules

### 3.1 Folder layout
```
<data_dir>/
  finance.db                 SQLite database in WAL mode: all user state and metadata
  finance.db-wal / -shm      SQLite runtime files (kept with the DB; never copied alone)
  parquet/                   Immutable Parquet history (candles, features, backtest detail, archived valuations, news archive)
    .tmp/                    In-progress Parquet files (deleted if unregistered after crash)
  models/                    Model weights and artifacts (Kronos, ML), referenced by model_registry
  backups/                   Local backup archives (default daily job, keep last 7)
  exports/                   User-requested exports (CSV, JSON, HTML reports)
  logs/                      Rotating local logs (30 days default)
  cache/                     Temporary exports, import staging, HTTP cache spill, deleted after use
  recovery/                  Quarantined damaged files with timestamp and reason
```
- **Default data directory:** OS-specific user data folder (for example `%LOCALAPPDATA%\Financer` on Windows, `~/Library/Application Support/Financer` on macOS, `~/.local/share/financer` on Linux). The user can change it in Settings → Backups and data folder. A small `data_dir.json` pointer file inside the app folder records the chosen path (relative-safe, UTF-8); if it points to a missing or invalid folder, the App offers to locate it or open the last valid one.
- **App folder vs data folder:** deleting the app folder never deletes user data; uninstalling is deleting the app folder after optionally exporting a backup. The "Open data folder" action opens the folder in the OS file manager.

### 3.2 Filesystem permissions and safety
- The data folder is created with user-only permissions where the OS supports it (Windows inherits the user profile ACL on `%LOCALAPPDATA%`; macOS/Linux `0700` folder, `0600` files). The App warns in Data Health if the data folder is readable by other local users.
- File names are generated by the App (UUID/prefix patterns); user-supplied names (account names, backup labels) are sanitized for path use, and path traversal is rejected (`..`, absolute paths, separators, reserved Windows names, control characters, trailing dots/spaces).
- Writes use a temporary file in the same folder, `fsync`, and atomic rename where the platform allows. On Windows, rename-over-existing uses an atomic replace API where available; a locked file produces a plain retry message.
- **Disk space:** before any large write (download, archive job, backup, import staging, model download, Parquet write), free space is checked against the estimated need plus a safety margin (default 500 MB). If space is short, the job stops before writing with a plain message and no partial output.
- **Cloud-synced folders:** if the data folder sits inside a known sync folder (OneDrive, Dropbox, Google Drive, iCloud) the App detects it and shows a warning: "Your data folder is in a synced folder. Sync tools can conflict with a live database and copy your personal data to the cloud. The App recommends a local folder; backups can be stored in a synced folder if you encrypt them." The database continues to work in WAL mode; the warning is informational and repeated in Data Health. The App never enables cloud sync itself.
- **Antivirus/file locks:** transient lock errors are retried with short backoff; a persistent lock shows which file is locked and what to do (close the other program or retry).
- **Logs, temp and staging directories** are excluded from backup archives by default and never contain credentials.

### 3.3 Acceptance criteria
- AC-SS-FS-01: The data folder is created in the OS default location or the user's chosen folder; the pointer file recovers the choice after restart; a missing folder offers locate/restore.
- AC-SS-FS-02: On macOS/Linux, folder and database file permissions are `0700`/`0600`; a fixture verifies; on Windows the App reports inherited user-only ACL or warns.
- AC-SS-FS-03: Malicious names (`../x`, `C:\x`, `CON`, empty, control characters) are rejected or sanitized in every file-creating endpoint.
- AC-SS-FS-04: A low-disk fixture blocks backup/archive/import/model download before writing and reports needed versus free space.
- AC-SS-FS-05: A data folder inside a simulated OneDrive/Dropbox path raises the sync warning; a normal local folder does not.
- AC-SS-FS-06: An atomic rename fixture where the second step fails leaves no partial file at the target and the temp file is cleaned.

---

## 4. SQLite database layer

### 4.1 Configuration and access pattern
- Single file `<data_dir>/finance.db`. Pragmas on every connection: `journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`, `busy_timeout=5000` (retryable), `temp_store=MEMORY`, bounded `cache_size`; `trusted_schema=OFF`; extension loading disabled; `PRAGMA secure_delete=ON` for ordinary deletes where available.
- **One writer at a time.** Web requests and background workers use short-lived connections from a connection factory; writes are small transactions or batched job transactions. Reads use WAL snapshots so the UI stays responsive while jobs write. No long-running interactive transactions; a job checks for cancellation between batches.
- **Money and prices:** stored as `TEXT` canonical decimal strings (never `REAL`); percentages and quantities likewise; timestamps as `TEXT` ISO-8601 UTC. JSON stored as `TEXT` with `json_valid()` checks where the schema declares it.
- **Append-only tables:** the schema's `BEFORE UPDATE`/`BEFORE DELETE` triggers protect predictions, snapshots, events, outcomes, recommendations, fills, cash ledger, tax entries, valuations, audit log, settings history, journal corrections. The App uses no repository method that updates or deletes them; the triggers are the second line of defence. Trigger presence is checked at startup and daily (section 6).
- **Injection safety:** all SQL uses bound parameters; dynamic identifiers come only from a fixed allow-list (table/column names for filters and exports), never from user text. JSON filter paths are validated against known paths.
- **Online backup API** (`sqlite3.Connection.backup` or file-copy API) is the only way snapshots are taken for backups and migrations; copying a live DB file with the OS file manager while WAL is active is not safe and is warned against in Help.
- **Transient vs persistent:** caches (`http_cache`, `calc_cache`, indicator caches, `paper_positions` caches, scoreboard snapshots) are rebuildable and may be pruned; ledger and user state are not.

### 4.2 Schema version and migrations
- `schema_migrations` records applied migration files with checksums; `PRAGMA user_version` mirrors the highest applied number. Forward-only; no downgrade.
- Before a migration, an automatic database backup is created using the online backup API and registered in `backup_runs` (type `PRE_MIGRATION`). The migration runs inside a transaction, then `PRAGMA integrity_check` and `PRAGMA foreign_key_check`, then the ledger verifier and Parquet manifest verifier. On any failure the transaction rolls back, the pre-migration backup stays, and startup stops with a plain message and restore options.
- Destructive schema changes use the expand-copy-contract pattern (DATABASE_SCHEMA.md section 10); ledger rows are copied value-for-value.
- A backup from a newer schema than the installed app is rejected at import (section 12), never forced open.

### 4.3 Corruption detection and quarantine
- On startup a **fast check** runs: open the file, read `user_version`, `PRAGMA quick_check` (limited), verify the schema migrations table, verify trigger presence on append-only tables, verify WAL recovery completed. Failure moves the App to **Recovery Mode** (section 14.4).
- The **full check** runs daily and before every backup: `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, ledger hash chain, paper invariants, Parquet manifest, as detailed in section 6.
- A damaged database is never overwritten or deleted. It is moved (same volume rename) to `recovery/finance_corrupt_<UTC timestamp>.db` together with its `-wal`/`-shm` files, and listed in Recovery Mode with the reason and size for possible expert recovery.

### 4.4 Acceptance criteria
- AC-SS-SQL-01: WAL mode, foreign keys, busy timeout, and trusted-schema-off are set on every connection; a test inspects pragmas on web and worker connections.
- AC-SS-SQL-02: Direct UPDATE/DELETE on each protected table fails with the trigger error; tests enumerate all protected tables from the schema list.
- AC-SS-SQL-03: Money survives a round trip exactly (no float drift) with 20-digit decimals in ledger fixtures.
- AC-SS-SQL-04: A simulated concurrent writer hits `busy_timeout` and retries without corrupting data; a permanent lock returns a plain message.
- AC-SS-SQL-05: Killing the process mid-transaction leaves the database passing `integrity_check` after restart with no half-written ledger row.
- AC-SS-SQL-06: A failed migration rolls back, keeps the pre-migration backup, and the next launch offers restore; a successful migration runs all verifiers.
- AC-SS-SQL-07: A corrupt database file moves to `recovery/` with its WAL/SHM siblings and opens Recovery Mode listing it.
- AC-SS-SQL-08: Injection fixtures in query parameters, filters, and export options do not alter SQL structure (parameterization and allow-list tests).
- AC-SS-SQL-09: Secret scan of the SQLite file finds no credential values after keys are configured (keys live in the secure store only).

---

## 5. Parquet layer

### 5.1 Write protocol (immutable files)
1. Estimate size; check disk space.
2. Write to `parquet/.tmp/<uuid>.parquet` with `pyarrow`, Snappy or ZSTD compression, documented schema version, decimal128 or decimal strings as defined by the dataset schema.
3. Close and `fsync`; compute SHA-256 and row count.
4. Atomically rename into the partition folder.
5. In one SQLite transaction insert the `parquet_files` manifest row (dataset, partition, path relative to data_dir, schema version, rows, bytes, sha256, status `ACTIVE`, data_version).
- A file is readable **only** if its `ACTIVE` manifest row exists. A crash before registration leaves an unreferenced file or `.tmp`; the cleanup job deletes unregistered files older than 24 hours and logs it. A crash after rename but before commit is handled by the same cleanup.
- Files are write-once. There is no in-place append or edit. Changes (compaction, corrections) write new files, register them, mark old files `RETIRED`, and delete retired files only after a 14-day grace period and a verified backup. `NORMAL`/`REPLACE` copies during backup and restore copy files verbatim and verify SHA-256.

### 5.2 Read and verification
- Readers use the manifest only: select `ACTIVE` files for the dataset/partition overlapping the requested range, verify path is inside `<data_dir>/parquet/` (no traversal), open with projections and filters, validate schema mapping (current and previous schema version), check required columns, and merge with SQLite hot rows with deterministic dedupe.
- On open, read failures, or checksum mismatch: raise `StorageError`, log with file id and expected/actual hash, mark affected data stale, and show a Data Health alert. The App never treats an unreadable archive as an empty range.
- **Verifier:** sampled weekly, full monthly, and before every backup: every ACTIVE file exists inside the data folder, size and SHA-256 match the manifest, no unregistered files exist in dataset folders (outside `.tmp`), row counts match, and partition keys are consistent. Results go to `audit_log` and Data Health. A missing/corrupt file is reported with its id; affected instruments are marked stale; restore from backup is offered.
- **No code execution through data:** Parquet and CSV are parsed as data only. Pickle, joblib outside the app's own model folder, and `eval`/`exec` are never used on imported or archived data. Model artifacts are loaded only from `models/` with manifest hash verification.

### 5.3 Retention and cleanup
- Daily candles and ledger/paper records are kept indefinitely. Intraday candles, news archives, indicators, features, backtest detail, and portfolio valuation archives follow the retention table in `DATABASE_SCHEMA.md` section 12 (configurable; pruning never touches ledger tables or SQLite ledger rows).
- Pruning removes `RETIRED` files and expired datasets after verifying the manifest and creates an audit entry with freed bytes. Pruned data that the user still wants must be exported first (Settings shows what pruning will affect).

### 5.4 Acceptance criteria
- AC-SS-PQ-01: A crash injected after write, after rename but before registration leaves no readable unregistered file; cleanup removes it; registered files remain intact.
- AC-SS-PQ-02: Manifest row fields (rows, bytes, sha256, schema_version, relative path) match the written file; readers refuse unregistered files.
- AC-SS-PQ-03: A tampered Parquet file fails checksum verification, raises `StorageError`, marks affected instruments stale, and appears in Data Health and the audit log.
- AC-SS-PQ-04: Compaction writes new files, marks old ones `RETIRED`, keeps both readable through the grace period, and deletes only after backup verification.
- AC-SS-PQ-05: A path in the manifest pointing outside `parquet/` is rejected on read.
- AC-SS-PQ-06: Read fixtures with current and previous schema versions map correctly; unknown future schema version returns a clear storage error.
- AC-SS-PQ-07: A malicious fixture with executable-payload structures is never executed (no pickle/eval in the import path; static check).
- AC-SS-PQ-08: Pruning reports freed bytes and never deletes ACTIVE or ledger-referenced files.

---

## 6. Database integrity and self-checks

### 6.1 Check catalogue
| Check | When | Pass criteria | On failure |
|---|---|---|---|
| Fast startup check | Every launch | File opens; `user_version` matches applied migrations; WAL recovery done; append-only triggers present; fast `quick_check` passes | Recovery Mode with plain message and restore options |
| `PRAGMA integrity_check` | Daily, before every backup, after every migration/restore | Returns `ok` | Quarantine DB, Recovery Mode, critical alert |
| `PRAGMA foreign_key_check` | Daily, before backup, after migration/restore | No rows | Same as above; report offending tables |
| Trigger presence | Startup (fast), daily | Every protected table has no-update/no-delete triggers | Critical alert; startup blocked until expected triggers restored from schema definition or backup |
| Ledger verifier | Daily, before backup, after restore, after migration | Snapshot hashes and per-instrument chain valid; `prediction_status` matches replayed events; unique final outcome per prediction; no live recommendation without snapshot | Critical alert; no auto-repair; restore path offered; row ids listed |
| Paper self-check | Daily, after restore | Rebuilt positions, cash balances, realized P&L from fills/ledger/corporate actions equal caches | Critical; new paper orders blocked until an explicit rebuild (audited) or restore |
| Money invariants | Daily, after restore | No negative quantity; no negative cash; protected savings never tradable; totaling views match | Critical; block new orders; report rows |
| Parquet verifier | Weekly sample, monthly full, before backup, after restore | Section 5.2 criteria | Affected data stale; restore offered; audit entry |
| Scoreboard consistency | Daily sample | Recomputed sample matches stored snapshots | Rebuild cache (audited) if derived; alert |
| Calendar sanity | Daily | Stock daily candles fall on trading days or are logged exceptions | Data-quality alert |
| Backup freshness | Daily | Last verified backup age ≤ 7 days | In-app alert and dashboard banner |
| Settings and profile schema | Startup, on restore | Valid against schema; versions consistent | Alert; fall back to last valid snapshot and report |
| Disk and permissions | Startup, daily | Data folder permissions user-only where supported; free space above floor | Warning with plain remedy |

- Results are written to `audit_log` and shown in Data Health → Integrity with time, scope (fast/full), and any mismatches. The full check runs before every backup, so every backup is made from data that passed the checks; if the check fails, the backup is refused with a plain message and restore guidance.
- **Repair policy:** ledger and ledger-like tables are never edited by repair code. Only rebuildable caches (positions, status pointer, scoreboards, indicator cache, HTTP cache) can be rebuilt by explicit jobs with audit entries. Data problems are reported with ids and point to restore from a verified backup. `PRAGMA secure_delete=ON` is used for pruned cache rows; deleting a row is never used to hide an error.
- **Integrity states shown to the user:** OK, CHECKS_FAILED (paper orders blocked), CORRUPT (Recovery Mode), VERIFYING (progress shown), RESTORED (with source backup and time).

### 6.2 Acceptance criteria
- AC-SS-IN-01: Every check in 6.1 has a fixture: passing data produces OK rows in the audit log; each failure produces the documented state and blocks the documented actions.
- AC-SS-IN-02: Removing a trigger is detected at startup and blocks startup until schema triggers are restored or a backup is restored (fixture).
- AC-SS-IN-03: A tampered snapshot hash or broken chain fails the ledger verifier with row ids and never auto-repairs.
- AC-SS-IN-04: A corrupted paper cache triggers the paper self-check failure, blocks new practice orders, and an audited rebuild restores exact values from the ledger.
- AC-SS-IN-05: A backup request on a database failing the full check is refused with plain guidance; no backup file is created.
- AC-SS-IN-06: Data Health shows integrity state, last fast/full check times, and mismatch details; backup freshness alert appears after 7 days.

---

## 7. Encryption where appropriate

### 7.1 What is encrypted and why
| Item | Protection | Why this choice |
|---|---|---|
| **API keys, secrets, tokens** | OS secure store (Windows Credential Manager, macOS Keychain, Linux Secret Service) or encrypted vault (AES-256-GCM; key derived with Argon2id/scrypt from a user passphrase) | Highest-value secret, small, must never reach disk in plaintext |
| **Encrypted backup archives (P1, opt-in)** | AES-256-GCM (or standard encrypted zip, AEAD) with key from passphrase via Argon2id; per-archive random salt and nonce; authenticated header | Backups travel (USB, cloud folder, another device); encryption protects theft or accidental cloud exposure |
| **Vault passphrase** | Held only in memory while unlocked; optional OS keychain storage of a random unlock token where available; never stored in plaintext on disk | Passphrase must not be recoverable from the data folder |
| **Network traffic** | TLS with certificate verification for all provider and model-download hosts; no HTTP except `127.0.0.1` with token; no proxy by default | Protects credentials and data in transit |
| **Local web session** | Per-launch random token (`X-App-Token`) injected into served HTML; `Host`/`Origin` checks; CSP `default-src 'self'`; no CORS; cookies not used | Stops other web pages and local processes from driving the API |
| **SQLite database and Parquet files** | Not app-encrypted by default; protected by OS user account permissions and recommended OS full-disk encryption | Local-first performance, crash safety, and compatibility; wrapping a live WAL database adds failure modes. Data Health shows whether OS disk encryption is detected (where the OS reports it) and warns if not |
| **Optional encrypted data folder / app lock (P2)** | Planned: per-folder encryption or PIN lock using the vault mechanism; off by default with clear recovery warning | Future option for shared computers; not required for v1 |
| **Logs and temp files** | Not encrypted; contain no secrets or personal amounts (section 9); deleted after retention | Low sensitivity by design |

### 7.2 Rules
- Passphrases are read with no echo, kept in memory only for the operation, and cleared where the language allows. A wrong passphrase gives a plain error with attempt throttling (increasing delay) and no hint about contents.
- Encrypted backups state clearly at creation and in Settings: **"If you lose this passphrase, the backup cannot be opened by anyone, including the App."** The passphrase is never written into the archive, the manifest, logs, keyring, or the data folder.
- Encryption format versions are stored in the backup header; future changes use new versions while keeping old ones readable.
- No custom cryptography: use vetted libraries (for example `cryptography` with AES-GCM and Argon2id/scrypt) with pinned versions and test vectors; keys and nonces are generated from the OS CSPRNG.
- **Honest limit:** if the OS account is compromised or the disk is unlocked and unencrypted, local data can be read. Database and Parquet are plain files by default. The App states this plainly in Settings → Privacy.

### 7.3 Acceptance criteria
- AC-SS-EN-01: With a keyring available, credentials are stored and retrieved only through it; the data folder contains no credential bytes (scan test).
- AC-SS-EN-02: Encrypted vault uses AES-256-GCM with unique nonces; test vectors and round-trip pass; tampering a byte fails authentication with a plain error.
- AC-SS-EN-03: An encrypted backup opens only with the correct passphrase; a wrong passphrase fails cleanly; the passphrase is absent from archive, logs, and data folder (scan test).
- AC-SS-EN-04: Outbound requests reject invalid TLS certificates; non-allow-listed hosts are rejected; plain HTTP is allowed only to `127.0.0.1`.
- AC-SS-EN-05: Local API rejects requests without the per-launch token, with a bad Origin/Host, or from a non-loopback address (fixtures).
- AC-SS-EN-06: Settings states plainly that the database is not app-encrypted and shows OS disk encryption status or a warning when unknown.
- AC-SS-EN-07: No hand-rolled cipher code exists (static check); crypto calls go through the approved library wrapper.

---

## 8. Secure API credential storage

### 8.1 Which credentials can exist
| Source | Credential | Needed? | Used for | Notes |
|---|---|---|---|---|
| Groww Trading API | None | Not integrated in v1 | — | No key fields exist; Groww terms bar local database storage (API spec CN-API-05) |
| Upstox | API key + secret, access token | Optional, user's own free account | Read-only historical candles | Never order endpoints |
| CoinGecko Demo, Alpha Vantage, EODHD, CoinMarketCap, Finnhub, Marketaux, GNews | API key | Optional free keys | Their specific fallback data | Off by default |
| CoinDCX | None | Not needed | Public market data | Private keys are **rejected** by the App |
| Hugging Face (optional model download) | Token only if a user chooses gated access | Optional | Model download only | Not stored unless the user opts in |

- CoinDCX private/trading keys, broker order keys, and any secret not on this list are not accepted; the Settings form explains that CoinDCX public data needs no key and the App never trades.

### 8.2 Storage design (`SecretsPort`)
1. **Primary backend — OS secure store** via `keyring`: Windows Credential Manager, macOS Keychain, Linux Secret Service (libsecret). Each key stored under a service name `financer.<source>` and account label `local-user`; values are JSON blobs (fields encrypted together by the store).
2. **Fallback — encrypted local vault:** if no secure store is available, the App tells the user before saving any key and requires an explicit opt-in. The vault file `<data_dir>/vault/keys.enc` stores AES-256-GCM ciphertext; the key is derived from the user's passphrase using Argon2id (or scrypt) with a random salt and stored parameters; unlock is required once per session (or "remember until lock"). The passphrase itself is never stored on disk.
3. **Explicit plaintext is not offered by default.** If the user insists on plaintext storage (unsupported environments), the App shows a strong warning, requires typing `I UNDERSTAND`, and records an audit entry. This path must be disabled by default in packaged builds.
4. **Session handling:** decrypted credentials exist in process memory only for the duration of the request or session; they are never cached in the frontend store, browser storage, or SSE payloads.
5. **Token refresh:** Upstox tokens refreshed in a worker job only when the source is enabled; refresh failures mark the source DEGRADED with a plain message; tokens are written back only to the secure store. Groww is not integrated in v1, so it has no refresh job.

### 8.3 Handling rules (non-negotiable)
- **Never in source code:** no keys, tokens, or secrets in Python/JS/config files, tests, fixtures, docs, or git history. Test fixtures use obviously fake constants (`sk_test_FAKE_...`) only for parser tests, never real values. CI runs a secret scanner (for example gitleaks or detect-secrets) on the repository and fails on any finding; a pre-commit hook is recommended.
- **Never in logs or diagnostics:** central redaction (section 9) plus a hard rule that request/response bodies from auth or key endpoints are never logged. Diagnostics export runs the credential scanner and refuses to include a file with a match.
- **Never in backups or exports:** the backup builder and export functions call the credential scanner on every member before sealing and refuse on any match. Vault files, keyring exports, and `vault/` are excluded from backup by path allow-list. Manifest and README state `keys_excluded: true` and "Re-enter API keys after restore".
- **Never in the browser:** the API returns only masked values (last 4 characters) and status flags (`configured`, `missing`, `invalid`). Full values are never serialized to any HTTP response, SSE event, error payload, or HTML. Settings forms submit new values; they never display stored values.
- **Never in SQLite/Parquet:** `settings`, `audit_log`, `http_cache`, `source_health`, and logs store source names, statuses, masked hints, and timestamps only. Tests scan the entire data folder and every backup for stored values.
- **Delete my keys:** a single confirmed action deletes all credentials from the keyring and vault, revokes in-memory tokens, and marks sources NOT_CONFIGURED. The action is audited (without values).
- **Least privilege and rotation:** the Settings screen shows which sources have keys, last verified time, and a "Replace key" action. If a key may have leaked, Help explains: delete it in the App, revoke it at the provider, create a new one, enter the new key.

### 8.4 Credential leak tests (release gate)
A dedicated test suite creates fake credentials for every source and then scans: all files in `<data_dir>` (SQLite, Parquet, JSON, logs, caches, temp), backup archives, CSV/JSON/HTML exports, the diagnostics bundle, error responses from every endpoint, SSE streams, browser-visible HTML/JS (static and runtime snapshot), and the `audit_log`. Any exact or normalized match (base64/URL-encoded too) fails the build.

### 8.5 Acceptance criteria
- AC-SS-CR-01: Saving a key stores it only in the keyring/vault; the value does not appear in SQLite, files, or logs (scan of the whole data folder).
- AC-SS-CR-02: Every API/SSE response and HTML page shows at most the masked last 4 characters; a full-value probe of every credential endpoint returns nothing more (tests).
- AC-SS-CR-03: With no secure store available, the App requires the encrypted-vault opt-in with passphrase setup; declining leaves no key stored and the source disabled.
- AC-SS-CR-04: Backup creation and export creation scan all members before sealing and refuse on any credential match (planted-secret test).
- AC-SS-CR-05: Diagnostics bundle and error payloads never include credential values; redaction tests cover headers, query parameters, JSON bodies, and exception reprs.
- AC-SS-CR-06: "Delete my keys" removes every stored credential and is audited; health checks then report NOT_CONFIGURED.
- AC-SS-CR-07: Repo secret scan fails on a planted key and passes on the clean tree; fixtures contain only obviously fake constants.
- AC-SS-CR-08: The Settings form rejects CoinDCX private keys and explains that public data needs no key.

---

## 9. Logging, diagnostics, and redaction

### 9.1 Log content and retention
- Local rotating files in `<data_dir>/logs/` (UTF-8 text or JSON lines), default rotation by size (10 MB) and retention 30 days, configurable in Advanced. No network log shipping.
- Loggable: timestamps (UTC), level, module, event name, job id, source name, host name, status code, duration, counts (rows fetched, instruments scanned), error kind and machine code.
- Never logged: credential values, authorization headers, signatures, API keys (including in URLs such as `apikey=`, `api_token=`), passphrases, full account numbers, PAN, user cash amounts, goals, protected savings, journal/notes text, assistant conversation content, full HTTP request/response bodies for auth endpoints.
- **Redaction filter** applied at the logging call boundary and in the HTTP client: it removes or masks values for header names and parameters such as `Authorization`, `X-AUTH-APIKEY`, `X-AUTH-SIGNATURE`, `X-App-Token`, `apikey`, `api_key`, `api_token`, `token`, `secret`, `password`, `passphrase`, `signature`, `cookie`, `set-cookie`, and bearer patterns; it also masks high-entropy strings that match known key patterns (long hex/base64 with key-like prefixes) inside URLs and exception text. Redaction is conservative: a false positive mask is acceptable; a leak is not.
- Exception logging records the exception type, message (redacted), and code location; provider error bodies are truncated and redacted before logging.
- Audit log (`audit_log`) is separate from app logs: append-only business events (settings changes, key added/replaced/deleted without values, overrides, backups, imports, restores, resets, rebuilds, promotions) with time, actor `local-user`, action, target id, outcome. Retained indefinitely.

### 9.2 Diagnostics and error panels
- "Copy diagnostics" builds a redacted local report in memory or a temp file: app version, schema version, OS and Python version, hardware summary, enabled sources and their health states (no keys), recent error codes, last job ids with statuses, data folder path (user home shortened), disk space, integrity state, and the last 200 redacted log lines. The user sees a preview and confirms before copying; nothing is sent automatically.
- Beginner error panels show no stack traces; Advanced shows details from logs only. Trace ids link an error panel to a log entry.
- The diagnostics builder runs the credential scanner over the final text and refuses to produce output if a match appears.

### 9.3 Acceptance criteria
- AC-SS-LOG-01: A planted credential in headers, query string, JSON body, or exception text never appears in any log file (redaction fixtures).
- AC-SS-LOG-02: Auth requests and responses never log bodies; a test inspects debug-level logs during a fixture key health check.
- AC-SS-LOG-03: Logs contain no cash amounts, goals, protected savings, journal text, or assistant content (fixture with populated data, scan logs).
- AC-SS-LOG-04: Diagnostics preview is redacted and scanner-gated; copying requires user confirmation; nothing is uploaded.
- AC-SS-LOG-05: Audit entries record key add/replace/delete events with source name and time but no value; audit log is append-only.
- AC-SS-LOG-06: Log rotation and 30-day retention work on fixtures; logs are local-only (no network calls in logging code, static check).

---

## 10. Local web and API security

- **Binding:** the local server listens only on `127.0.0.1` and a free local port (default 8810 or next free). It never binds `0.0.0.0` or a LAN address. Requests with a non-loopback remote address, a wrong `Host` header (DNS rebinding protection), or a foreign `Origin` are rejected.
- **Per-launch token:** each launch generates a random token (at least 128 bits) and injects it into the served HTML; every API call and SSE connection must present it in `X-App-Token`. Tokens rotate on restart; they are never written to logs or backups. The token is not a credential for external services and is not a substitute for OS login.
- **No cookies, no CORS:** the API does not use cookies or sessions; CORS headers are not enabled, so other origins cannot read responses. Cross-site state-changing requests fail both the token and the Origin check.
- **Headers:** `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'`; `X-Content-Type-Options: nosniff`; `X-Frame-Options: DENY`; `Referrer-Policy: no-referrer`; `Cache-Control: no-store` on API responses. No external fonts, scripts, images, or analytics; all assets bundled locally.
- **Input validation:** every request body, query parameter, path parameter, and header is validated by typed schemas (Pydantic) with length and range limits. Unknown fields are rejected on sensitive endpoints. Pagination and export filters are allow-listed.
- **Output safety:** all rendered text is inserted as text nodes or escaped; `innerHTML` is never used with untrusted data (static check). Markdown, if ever rendered (for example assistant answers), is sanitized with a strict allow-list or rendered as plain text with line breaks.
- **File endpoints:** downloads and exports are served by id from an allow-listed directory; the requested path is resolved and checked to stay inside `<data_dir>/exports/` or `<data_dir>/backups/`. Uploads/imports go to a staging folder with generated names.
- **Outbound requests:** only hosts in `config/source_allowlist.json` (plus the local server itself); HTTPS with certificate verification; no redirects to non-allow-listed hosts; timeouts and size caps on responses; no proxies unless the user explicitly configures one.
- **Browser storage:** no credentials or tokens in `localStorage`/`sessionStorage` beyond the per-launch app token; no service worker caching of API data; back/forward cache disabled for sensitive pages via headers.
- **Static checks and tests:** CSP and security headers present on every response; a token-less request gets 401; a wrong Origin gets 403; DNS-rebinding Host is rejected; XSS payload fixtures are rendered inert; traversal attempts return 400/404 without touching files outside the folder.

Acceptance:
- AC-SS-WEB-01: Server socket is bound to 127.0.0.1 only (runtime check); a request with a LAN address or forged Host/Origin is rejected.
- AC-SS-WEB-02: Every API/SSE endpoint requires the per-launch token; missing or wrong token returns 401 with a plain error; token rotates on restart and never appears in logs.
- AC-SS-WEB-03: Security headers and CSP are present on HTML and API responses; no response references an external origin; the no-CDN test passes.
- AC-SS-WEB-04: XSS, SQL injection, and path traversal fixtures are blocked or rendered inert.
- AC-SS-WEB-05: Outbound HTTP rejects non-allow-listed hosts, redirects to them, and invalid TLS; plain HTTP only to loopback.

---

## 11. Portable backups

### 11.1 Archive format
A backup is one standard `.zip` file (deflate, UTF-8 names, forward slashes, no absolute paths, no symlinks) named `financer_backup_YYYYMMDD_HHMMSS[_label].zip`, optionally encrypted (section 7.1). Contents:

| Member | Required | Notes |
|---|---|---|
| `manifest.json` | Yes | `backup_format_version`, `app_version`, `schema_version`, `created_at` (UTC), `created_by` (OS name only, no user full name), `sections` (which sections included), per-section `row_counts` and `date_ranges`, `members` list with `path`, `bytes`, `sha256`, `sqlite_snapshot: true`, `key_excluded: true`, `ledger_verified: true`, `integrity_check_passed: true`, `encrypted: false/true`, `notes` |
| `README.txt` | Yes | Plain words: what is inside, how to restore, that keys are not included and must be re-entered, that data may be personal and licensed, and that the archive was created by a local App version |
| `finance.db` | Yes | Consistent SQLite online-backup snapshot taken after a successful full integrity check and ledger verification. Includes all ledger, profile, goals, risk profile, watchlist, paper trading, settings (non-secret), journal, audit, backtest headers, replay sessions, model registry metadata, and chat history only if chosen |
| `settings.json` | Yes | Non-secret settings and preferences exported in readable form for inspection; mirrors the DB; contains no keys |
| `parquet/...` + `parquet_manifest.json` | Manifest always; files by section toggle (default ON) | Active Parquet files for the chosen sections, copied verbatim with checksums; manifest rows for verification; if files are excluded, affected ranges are marked "history not restored" on restore |
| `models/...` | Optional (default OFF) | Model weights (for example Kronos, ML artifacts) with their manifest and license files; large; excluded by default with the size shown |
| `backtest_exports/` or section flags | Optional | Included within `finance.db` headers; full trade/equity Parquet per run follows the Parquet section toggle |

**Never included:** API keys, tokens, secrets, vault files (`vault/`), keyring data, passphrases, logs, temp files, HTTP cache, raw downloaded provider responses, any file matching the credential scanner, the per-launch app token, or absolute machine paths. `manifest.json` and `README.txt` state `keys_excluded: true` and list excluded items. `README.txt` also states that market data from NSE, BSE, NIFTY Indices, publisher feeds, and CoinDCX is included for the user's own portability only: a backup that contains market data must not be shared, published, or hosted (licensing obligations are personal to the user).

### 11.2 Export procedure
1. User chooses a label, optional folder (default `<data_dir>/backups/`), sections to include or exclude, and optional encryption passphrase.
2. Full integrity check, ledger verifier, Parquet manifest check, and trigger check run. If any fails, the export is refused with a plain message and restore guidance; a backup is never made from failed data.
3. Check disk space for the estimated archive size plus staging.
4. Create the SQLite snapshot with the online backup API into `<data_dir>/cache/_backup_tmp_<id>/finance.db` while the App keeps running; the snapshot is opened read-only and verified (integrity_check, quick row counts vs manifest queries).
5. Copy selected Parquet files verbatim (hash verified) and optional models; collect `settings.json` and `README.txt`; generate `manifest.json` with per-member SHA-256, byte sizes, and row counts.
6. **Credential gate:** scan every staged member and its SQLite content for any stored credential values and credential patterns; refuse and delete staging on any match.
7. Zip members in deterministic order (manifest computed first, then written) to a temporary archive, fsync, optionally encrypt, compute the archive SHA-256, and atomically rename into place. An interrupted export leaves no partial archive in the final folder; staging is cleaned on next launch.
8. Record `backup_runs` (id, kind EXPORT, path, bytes, sha256, sections, created_at, status) and an audit entry. Backups are never edited after creation.
9. UI: completion card with size, location, section summary, SHA-256 (for advanced users), and the reminder "Keep this file safe. It contains your personal financial data. API keys are not included."

### 11.3 Scheduled local backups
- Optional daily job after the post-close scan: runs the verifiers, creates a default-sections backup (no model weights, no assistant history), keeps the last 7 automatic backups, never deletes manually named exports. Runs in the background with progress; skips with a logged reason if the verifiers fail.
- Default target `<data_dir>/backups/`; the user can choose another local folder (including a sync folder, with the encryption recommendation shown). Backup age > 7 days raises an in-app alert and dashboard banner.
- Test restoration from a scheduled backup is offered monthly: restore into a temporary staging folder, verify, report "Your backup can be restored", delete staging. Nothing is replaced.

### 11.4 Acceptance criteria
- AC-SS-BK-01: Archive structure and manifest fields match 11.1; README and manifest state keys excluded; member hashes verify.
- AC-SS-BK-02: Export is refused when any pre-check fails (corrupt data, failed ledger verifier, missing Parquet); no archive is written.
- AC-SS-BK-03: Every member is scanned for credentials before sealing; a planted secret blocks the export and staging is removed.
- AC-SS-BK-04: Export during a running scan/job produces a consistent snapshot (fixture: rows committed during export are either fully in or fully out).
- AC-SS-BK-05: Interrupted export leaves no partial final archive; staging cleanup is verified on next start.
- AC-SS-BK-06: Scheduled job keeps last 7 automatic backups, preserves manual exports, records `backup_runs`, and raises the stale-backup alert after 7 days.
- AC-SS-BK-07: Monthly restore test verifies a scheduled backup in staging without touching live data.
- AC-SS-BK-08: Backup archive contains no absolute paths, no logs, no vault files, and restores on another OS (fixture archive).

---

## 12. Exports, imports, and merge

### 12.1 User data exports (not backups)
- Tables, trade lists, ledgers, recommendations, scorecards, backtest reports, and assistant answers can be exported on request as CSV, JSON, or static HTML from the visible filtered data. Exports are written to `<data_dir>/exports/` with generated names, offered as downloads, and listed for cleanup.
- Exports contain only the requested section; they never include credentials or hidden columns. A header note states the source data timestamps and "Personal use only — data may be licensed by the source and must not be redistributed."
- CSV safety: any cell starting with `=`, `+`, `-`, `@`, tab, or carriage return is prefixed with a single quote (or written as a quoted text cell with a leading apostrophe) so spreadsheets do not execute formulas; embedded newlines and quotes are RFC 4180 escaped; UTF-8 with BOM is optional for Excel.
- JSON exports are UTF-8 with exact decimal strings preserved; HTML reports are static, self-contained, with no external assets, and pass the banned-word and disclaimer checks.
- Export files can be deleted by the user; temp staging is removed after download or after 24 hours.

### 12.2 User imports (data, not backups)
- Supported: news/fundamentals/historical holdings CSV or JSON imports (P1/P2 per API spec), optional replay/backup fixtures. Each import targets a staging area, validates file size (configurable cap, default 50 MB), encoding, header, required columns, row types, date formats, and rejects or quarantines bad rows with line numbers.
- Imports are content-hashed and idempotent (same hash → reported as already imported). Import batches are recorded with provenance (`user_import`), row counts, and errors. Imported rows never overwrite official-source rows; they are kept as a separate source with a visible label.
- Formula-injection payloads are neutralized on re-export; no cell is evaluated. No file is executed, opened by the OS, or interpreted as code.

### 12.3 Backup import validation (stages 1–5)
1. **Safe extraction:** read into a fresh staging folder; reject absolute paths, `..`, symlinks/hardlinks, duplicate names, unexpected member types, member count > limit (default 50,000), single member or total uncompressed size > limit (default 20 GB or 4× estimated from manifest), and compression ratio > 200:1 (zip-bomb guard). Reject if extraction path escapes staging.
2. **Manifest and format:** parse `manifest.json`; require supported `backup_format_version`, `keys_excluded: true`, required fields; verify `app_version` readable; check `schema_version` ≤ installed schema version (a newer backup is rejected with "Update the App first").
3. **Checksums and structure:** verify every member's byte size and SHA-256 against the manifest; reject unknown members not listed; verify `README.txt` present.
4. **Staged database checks:** open the staged `finance.db` read-only; `PRAGMA integrity_check` and `quick_check`; `foreign_key_check`; append-only triggers present; ledger verifier; paper self-check; money invariants; then, if the backup is older than the installed schema, plan forward migrations (run on a copy in staging and verify).
5. **Parquet and credential checks:** verify `parquet_manifest.json` entries against staged files (hash/size); every active file exists; scan all staged members for credential values and patterns (must find none; a match aborts with a critical message and the archive is treated as untrusted).
6. **Preview:** show app/schema version, created date, sections included, row counts, date ranges, what will be replaced, whether Parquet history/models are included or missing, whether migrations will run, and any warnings. Replace is the default mode; Merge (P1) appears only when compatible. Nothing in current data has changed yet.

### 12.4 Applying a restore (Replace)
1. User confirms with an explicit button (not default focus); typed confirmation only for unusual cases; plain summary of what will be lost.
2. **Safety backup:** create an automatic backup of current data (sections: all current non-secret data, marked `SAFETY_PRE_RESTORE`) and verify it; if it fails, the restore stops.
3. **Quiesce:** pause/queue background jobs, stop in-flight writes, close DB connections and model handles (SSE clients receive a "restoring" status).
4. **Swap with rollback marker:** write a `restore_in_progress.json` marker; move the current `finance.db`, `parquet/`, and (if included) `models/` into `recovery/pre_restore_<id>/`; move staged DB and files into place; never merge old and new Parquet directories.
5. **Migrate if needed:** run forward migrations on the restored DB (pre-migration copy kept as in section 4.2); verify with full checks (integrity, ledger, Parquet manifest).
6. **Commit:** clear caches and stale scoreboard/indicator caches, refresh model registry from manifest, reopen connections, remove the rollback marker, write an audit entry (`RESTORE_APPLIED`, backup id, sections, migrations), and show a completion card with what was restored and the "history not restored" flags if Parquet was excluded.
7. **Failure:** any error in steps 4–6 triggers automatic rollback from `recovery/pre_restore_<id>/` using the marker, restores the pre-restore state, reports a plain error with the failing stage, and keeps the safety backup and logs for inspection. The App never ends in a half-restored state.

### 12.5 Merge (P1)
- Merge attaches the staged database, inserts rows from append-only/ledger tables only when the id does not exist (existing rows are never updated or deleted), unions settings by newest timestamp with conflicts listed, unions watchlists/goals by id, and rebuilds derived caches (positions, status pointer, scoreboards, indicator cache) instead of merging them.
- Parquet files are copied only if absent (hash match) and registered with dedupe; conflicting content under the same id is reported and skipped.
- A merge report lists: rows added per table, duplicate ids skipped, conflicting rows, rebuilt caches, Parquet files added/skipped, and warnings. Before merge a safety backup is created (same as Replace). Merge never overwrites a ledger row; conflicts require the user to choose a full Replace or accept the report.

### 12.6 Acceptance criteria
- AC-SS-IM-01: Validation catches corrupt archives, missing members, wrong checksums, manifest mismatch, and newer schema; the error names the failing member and current data is untouched.
- AC-SS-IM-02: Path traversal, absolute paths, symlinks, duplicate members, excessive member count, oversized members, and zip bombs are rejected during extraction without writing outside staging.
- AC-SS-IM-03: An archive containing a credential value or pattern is rejected as untrusted before preview, with a plain critical message.
- AC-SS-IM-04: Replace creates and verifies a safety backup before swapping; a failure injected at the swap or migration step rolls back to the pre-restore state (fixture).
- AC-SS-IM-05: Interrupted restore (process kill between steps) leaves the marker; on restart the App resumes rollback to the pre-restore state or reports a clear recovery choice; no half-restored state serves data.
- AC-SS-IM-06: A backup from an older schema restores, migrates forward in staging, and passes all verifiers; a pre-migration backup is kept.
- AC-SS-IM-07: Merge adds new ids, skips duplicates, reports conflicts, rebuilds caches, never overwrites ledger rows, and produces the merge report.
- AC-SS-IM-08: CSV exports escape formula-leading characters and match visible rows; JSON/HTML exports preserve exact decimals and carry the disclaimers.
- AC-SS-IM-09: A user CSV import with bad rows quarantines them with line numbers, is idempotent by hash, and never overwrites official-source rows.

---

## 13. Backup restoration and recovery workflows

### 13.1 Starting a restore
Entry points: Settings → Backups → Restore from file; Recovery Mode (section 13.4); import preview. The user picks a backup file (from `<data_dir>/backups/`, another folder, or a USB drive). The App runs the validation pipeline in section 12.3 and shows the preview before anything changes. Offline works fully.

### 13.2 Restore checklist shown to the user (plain words)
1. "Your current practice accounts, settings, and downloaded data will be replaced by the backup dated …"
2. "A safety copy of your current data will be made first."
3. "Your API keys are not in the backup. You will need to enter them again if you use optional data sources."
4. "The backup contains data from App version … (schema …). The App will update the data format after restore if needed."
5. "This cannot be undone without the safety copy, which the App keeps in your recovery folder."

### 13.3 What happens after a successful restore
- A completion card lists: backup used (file, date, sections), rows restored vs manifest counts, dates covered, migrations applied, whether archived history and models were restored or flagged "history not restored" / "models need download", and the location of the safety backup.
- Post-restore verification runs (integrity, ledger verifier, Parquet verifier, paper self-check) and results appear in Data Health; the restored ledger becomes the current ledger, and scoreboards are recomputed from it.
- Sources with API keys show NOT_CONFIGURED with "Re-enter key to reconnect"; public sources keep working; the assistant history appears only if that section was included.
- A scheduled backup job resumes on its normal schedule; the restored data's backup age is shown honestly.

### 13.4 Recovery Mode
Recovery Mode is a minimal local screen that opens when the database cannot be used safely. It offers only safe actions and cannot run engines or change data.

| Trigger | What Recovery Mode shows | Offered actions |
|---|---|---|
| Fast startup check fails (corrupt DB, triggers missing, WAL failure) | Plain message ("The App could not open your data safely. Your data file was not changed."), the quarantined file name in `recovery/`, latest verified backups list with dates and sizes | Restore from a listed backup; choose another backup file; open data folder; copy diagnostics; exit |
| Ledger verifier critical failure during normal use | Integrity screen with mismatch summary (row ids, instrument, type) | Restore from backup (replace); export current DB for expert inspection; continue in read-only mode without ledger mutations |
| Paper self-check failure | Paper orders blocked banner | Rebuild positions from ledger (audited); restore backup |
| Parquet file missing/corrupt | Data Health alert and stale instruments | Re-download missing history; restore Parquet from backup; continue with available data |
| Disk full / permission failure at startup | Plain message with free space and path | Free space, change data folder, retry, exit |

- Recovery Mode never auto-repairs ledger data and never deletes the damaged database; it moves it to `recovery/` with its `-wal`/`-shm` siblings and a timestamp.
- If the data folder pointer is broken or the folder was moved, Recovery Mode offers "Locate data folder" before any restore.
- Read-only safe mode (for ledger integrity issues) serves stored pages with a persistent banner ("Read-only: integrity check failed") and blocks all writes, orders, scans, imports, and settings changes until resolved.

### 13.5 Automatic pre-migration and pre-restore backups
- Both are stored in `<data_dir>/recovery/` (pre-migration) or registered in `backup_runs` as `PRE_MIGRATION` / `SAFETY_PRE_RESTORE` with their path and hash. They are listed in Settings → Backups → Safety copies with date, reason, size, and a Restore action. Automatic cleanup keeps the last 3 safety copies of each kind and never deletes one that is the only verified copy.

### 13.6 Acceptance criteria
- AC-SS-RS-01: A corrupted archive or failed member checksum stops the restore before any data change and names the failed member.
- AC-SS-RS-02: A valid restore on a clean machine reproduces row counts matching the manifest for instruments, candles/hot data, watchlist, non-secret settings, recommendations, ledger, paper accounts/trades/journal, and model registry metadata (AC-13-01).
- AC-SS-RS-03: The restore checklist appears in plain words; confirm is not the default button; Cancel changes nothing.
- AC-SS-RS-04: After restore, the completion card accurately lists sections, counts, migrations, and missing optional sections; post-restore verifiers pass.
- AC-SS-RS-05: Recovery Mode triggers on each documented failure fixture, offers restore and diagnostics, and blocks engines and writes.
- AC-SS-RS-06: Damaged DB files are preserved in `recovery/` with WAL/SHM siblings; nothing is deleted.
- AC-SS-RS-07: Safety copies from pre-migration and pre-restore exist, are listed, can be restored, and the retention keeps the last 3 of each kind.
- AC-SS-RS-08: Read-only safe mode serves stored data and blocks every write path (route-level test).

---

## 14. Multi-device portability

### 14.1 Portability design
- **One archive moves everything:** a backup made on one computer restores on another Windows, macOS, or Linux machine with the same or newer App version. The archive has no absolute paths, no OS-specific separators, UTC ISO-8601 timestamps, UTF-8 text, standard zip, and relative paths under `parquet/` and `models/`.
- **Version rule:** restore requires the installed App schema to be equal to or newer than the backup schema (forward migrations run automatically). A backup from a newer App is rejected with: "This backup was made by a newer version of the App. Update the App on this computer first, then restore again." Downgrade is not supported; the backup is the way back.
- **No secrets travel:** API keys, tokens, and the vault stay on the old device; the new device shows NOT_CONFIGURED for keyed sources and re-prompts. Passwords are not stored by the App at all.
- **Data folder location:** on the new device the App uses its default data folder or the user's chosen folder; the old pointer file is irrelevant. The restore screen lets the user pick the data folder before restoring.
- **Conflict rule:** the App does not sync between devices. Only one active copy is expected. Moving = export on device A → copy file (USB, encrypted cloud folder, or local network) → import on device B with Replace. Merge (P1) is for deliberate combining, with the report and rules in section 12.5; ledger conflicts are never overwritten.
- **Device identity in backups:** a non-personal device label (user-chosen, default OS type) and created time are stored in the manifest to help the user pick the right file. No serial numbers, hostnames, usernames, or MAC addresses are stored.
- **Cloud sync caution:** if the user stores the data folder itself in a sync service, the App warns (section 3.2). Recommended pattern: keep the live data folder local; store encrypted backups in a synced folder or external drive; on the second device restore by import, not by syncing the database file.

### 14.2 Step-by-step move checklist (shown in Help and Settings)
1. On the old device: Settings → Backups → Export. Choose sections (include archived history if you want backtests and old charts to work offline; include model weights only if moving offline). Set a passphrase if the file will leave your home or go to a cloud folder. Wait for the "verified" card.
2. Copy the `.zip` file to the new device (USB drive, local network, or the synced folder).
3. On the new device: install the App (same or newer version), finish or skip onboarding, open Settings → Backups → Restore, select the file, enter the passphrase if encrypted, review the preview, confirm. If prompted to update the App, update and retry.
4. Verify: completion card counts, Data Health integrity OK, ledger verifier OK, recent recommendations and practice positions present, archived history ranges present (if included).
5. Re-enter optional API keys for sources you use; public data needs no key.
6. Keep the backup file safe or delete it according to your own data hygiene; the old device can be reset or its data folder removed after confirming the new device works.

### 14.3 Cross-device correctness details
- Time zones: all times are stored in UTC; display converts to the device's display timezone; a restore on a device in another timezone shows the same instants and session dates for Indian markets.
- Currency and decimal formats: stored as canonical decimal strings; display formatting changes per locale without changing data.
- File names: generated names stay portable (no reserved characters, case-collision safe). Path length on Windows is kept under limits by short relative names.
- Parquet compatibility: same pyarrow family version or documented compatibility; schema versions current and previous readable; a newer file schema rejected with a clear error.
- Model weights: optional; a missing model is reported in Models as "not installed" with a Download action; models are never required to read ledger data.
- Offline transfer: export and import work with no internet.

### 14.4 Acceptance criteria
- AC-SS-MD-01: A backup created on Windows restores on macOS/Linux fixtures with identical row counts, UTC timestamps, and decimal values (and the reverse).
- AC-SS-MD-02: A backup from a newer schema is rejected with the update-first message; an older schema backup restores and migrates.
- AC-SS-MD-03: No key or token exists in the portable archive; after restore keyed sources show NOT_CONFIGURED and public sources work.
- AC-SS-MD-04: Encrypted archive made on device A opens on device B only with the passphrase; wrong passphrase fails cleanly.
- AC-SS-MD-05: Manifest contains only the non-personal device label and timestamps (no hostname/username/serial/MAC).
- AC-SS-MD-06: The move checklist in Help matches the actual UI steps; a fresh device restored from a backup passes all verification checks.
- AC-SS-MD-07: Export and import complete offline on fixtures.

---

## 15. Error recovery and fault tolerance

### 15.1 Crash and power-loss matrix
| Moment of failure | State afterwards | Recovery behaviour |
|---|---|---|
| During a SQLite transaction | Transaction rolled back or fully committed (atomic); WAL may replay on open | Startup fast check; WAL recovery; no half-written ledger row |
| After SQLite commit, before API response | Data committed; client sees timeout | Idempotency keys and UI retry return the original result |
| During Parquet write to `.tmp` | Unregistered temp file | Cleanup deletes unregistered temp files older than 24h |
| After Parquet rename, before manifest commit | Unregistered file in partition folder | Manifest verifier reports; cleanup deletes it; data refetchable |
| During backup export | Temp staging/partial zip only | Staging cleaned on next start; no archive appears in backups list |
| During restore swap | Rollback marker present in data folder | Next start detects marker and resumes rollback from `recovery/pre_restore_<id>/`, reports plainly; if rollback itself fails, Recovery Mode lists safety backup |
| During migration | Transaction rollback; pre-migration backup intact | Startup reports failed migration; offers restore or retry after update/fix |
| During archive/pruning job | Checkpoint written per batch; files are write-once | Job resumes from last checkpoint; already-registered files are skipped by hash |
| During model download | Partial file in `models/.tmp` | Resume or restart clean; manifest hash verified before use |
| During evaluation/scan job | Partial results saved with run marked PARTIAL | Idempotent rerun fills missing items; no duplicate outcomes |
| During CSV/HTML export | Temp file only | Cleaned; no partial file offered for download |

### 15.2 Disk full, permissions, locks, clock, and environment failures
- **Disk full:** pre-checks before big writes; if space runs out mid-operation, the operation aborts cleanly (transaction rollback / temp cleanup), logs the needed vs free space, shows a plain message with steps (free space, change data folder, delete old exports/backups with confirmation), and keeps existing data intact. The App never truncates or overwrites a live file to make space.
- **Permission denied / read-only folder:** plain message naming the folder and the failed action, with "Open data folder" and "Change data folder". Read-only mode allows viewing cached data if the DB can be opened read-only; source refreshes and jobs pause.
- **File locked by another program:** retry with backoff; persistent lock names the file and suggests closing the other program or retrying.
- **Clock changes or wrong system time:** all stored times are UTC from the system clock at write time; staleness checks use the last completed market session and dates, not only the wall clock; a large clock jump (> 24 h between checks) triggers a warning and a re-evaluation of staleness, never silent data changes. Provider timestamps are preserved as given.
- **Network loss:** cached data continues to work offline with the OFFLINE badge; new fetches fail with retryable errors and backoff; scans mark affected instruments stale/unavailable per engine rules; nothing crashes.
- **Provider outage or blocked source:** source marked DEGRADED/DOWN; fallback per API spec; existing data untouched.
- **Model file missing or corrupted:** Models page shows "missing" or "corrupt"; engines run without that module (coverage 0) with a plain note; download/verify action offered. Hash mismatch blocks loading.
- **Temp/cache corruption:** caches are disposable; App clears the affected cache and rebuilds; ledger untouched.
- **Unhandled exception:** global handler returns the standard error envelope with a plain message and trace id; full details only in local redacted logs; Advanced can copy diagnostics; App keeps running.

### 15.3 Job and transaction recovery
- All background jobs are persisted in `jobs` with state, checkpoint, attempts, and idempotency key. After a crash or restart, RUNNING jobs become RESUMABLE or FAILED with a plain reason; the scheduler re-runs idempotent jobs once automatically if safe, otherwise waits for the user.
- Multi-row money movements (fills, cash ledger, tax entries, position cache, order status) are written in one transaction; a crash cannot separate a fill from its cash entry or its cost breakdown.
- Every self-check failure path blocks the actions that could make damage worse: paper orders when paper self-check fails; new scans when data integrity or freshness fails; all writes in read-only safe mode.

### 15.4 Acceptance criteria
- AC-SS-ER-01: Crash-injection fixtures at each row of the 15.1 matrix leave a consistent state or trigger the documented recovery; no partial ledger or cash entry exists.
- AC-SS-ER-02: A killed app during restore rolls back on next start from the marker and reports the outcome; a failed rollback opens Recovery Mode listing the safety backup.
- AC-SS-ER-03: Disk-full fixture aborts backup/import/job cleanly with plain guidance and no corrupted live file.
- AC-SS-ER-04: A read-only data folder shows the plain message and pauses writes; cached viewing works.
- AC-SS-ER-05: A clock jump triggers the warning and staleness re-evaluation without modifying stored timestamps.
- AC-SS-ER-06: Offline mode serves cached analysis, marks stale/unavailable instruments, and recovers when the network returns without duplicate jobs.
- AC-SS-ER-07: A missing or hash-mismatched model is reported and engines continue without it; no data loss.
- AC-SS-ER-08: An unhandled exception returns the error envelope with a trace id; Beginner mode shows no stack trace; the App stays up.
- AC-SS-ER-09: Resumable jobs restart from checkpoints without duplicating fills, outcomes, or Parquet files.

---

## 16. Privacy, data lifecycle, and erase

### 16.1 Privacy commitments
- **No accounts, no passwords, no email, no phone number.** The App runs on the user's computer and needs no sign-up. There is no telemetry, analytics, crash reporting, advertising, or third-party tracking.
- The only outbound connections are to the hosts in the data-source allow-list (API spec) and Hugging Face when the user starts a model download. The assistant makes no outbound calls. Tests confirm zero other traffic.
- Personal financial data (profile, goals, available cash, protected savings, risk profile, holdings, notes) stays local and is never sent to any host. Engines work on market data; personal data is used only locally for sizing, limits, and display.
- Data Health and Settings → Privacy explain in plain words: what is stored, where the data folder is, what is in backups, what is never included, and what the honest limits of local protection are.
- The App does not ask for more than it needs: no bank credentials, no PAN, no Aadhaar, no real broker orders. Optional keys are for read-only data sources only.

### 16.2 Retention and cleanup
| Data | Default retention | Mechanism |
|---|---|---|
| Ledger, predictions, recommendations, paper fills/ledger, audit log | Indefinite | Never pruned; append-only |
| Daily candles in SQLite | Hot window, archive in Parquet | Archive job after registration and verification |
| Intraday candles, news full text fields, indicators, features | Per DATABASE_SCHEMA 12 table (configurable) | Scheduled pruning with report; user warned first |
| Logs | 30 days | Rotation |
| Temp, staging, old exports | Deleted after use or 24 h; exports kept until user deletes | Cleanup job |
| HTTP cache | 7 days (calendar/actions longer) | Cleanup job |
| Automatic backups | Last 7 kept; safety copies last 3 each | Backup job; manual exports never deleted |
| Assistant history | Until user clears | "Clear history" with confirmation |

- Pruning reports rows and bytes freed and never touches ledger tables or protected user state.

### 16.3 Erase all data
- Settings → About/Privacy → "Delete all my data" is a destructive action with a typed confirmation and a plain summary. Before deleting, the App offers (does not force) a final backup export and lists what will be removed.
- Deletion removes the data folder contents: database and WAL/SHM, Parquet, models, backups inside the folder, logs, caches, exports, vault, and the data-dir pointer; credentials are removed from the OS secure store and vault. The action is recorded only in a small local erase receipt (time, app version, folders removed) if the user keeps it; nothing is uploaded.
- **Honest limit:** file deletion does not securely wipe data on SSDs or copy-on-write filesystems, and cloud-synced folders or backups elsewhere may keep copies. Help explains this and recommends OS disk encryption and deleting copies the user made (USB drives, other devices, cloud backups).
- Resetting a practice account is not deletion: it archives the account and keeps the ledger (paper spec section 2).

### 16.4 Acceptance criteria
- AC-SS-PR-01: Network monitor test during full app use (onboarding, scan, backtest, assistant, reports) shows connections only to allow-listed hosts and none from the assistant.
- AC-SS-PR-02: Personal financial data values never appear in any outbound request payload (instrumented HTTP client test).
- AC-SS-PR-03: Settings → Privacy and Data Health display the data folder path, backup contents summary, keys-excluded notice, and local-protection limits.
- AC-SS-PR-04: Retention jobs follow the table; pruning never deletes ledger rows, audit rows, or daily candles needed by ledgers.
- AC-SS-PR-05: "Delete all my data" requires typed confirmation, offers an export first, removes all listed items and secure-store entries on a fixture profile, and writes nothing to the network.
- AC-SS-PR-06: The erase help text states the SSD/copy limitation and mentions external copies; no secure-wipe claim is made.

---

## 17. Testing, incident response, and key rotation

### 17.1 Security and storage test suite (required in CI; no live network)
1. **Credential leak gate:** planted fake credentials scanned across data folder, SQLite, Parquet, logs, error payloads, diagnostics, exports, backups, browser responses, and git tree; any match fails.
2. **Redaction unit tests:** headers, query strings, JSON bodies, exception text, URLs with `apikey=`, bearer tokens, high-entropy strings.
3. **Local server security:** loopback-only binding, token required on every route and SSE, Host/Origin checks, CSP/security headers, no-CORS, XSS/injection/path-traversal fixtures.
4. **Secrets backends:** keyring mock round-trip, vault encryption/decryption/tamper/wrong-passphrase with test vectors, secure-store-unavailable opt-in flow, delete-all flow.
5. **Database integrity:** triggers on all protected tables, WAL crash fixtures, migration success/failure rollback, corrupt-file quarantine, ledger verifier failures, paper self-check rebuild, pragmas per connection.
6. **Parquet:** write protocol crash points, manifest verification, checksum tamper, unregistered file cleanup, schema version mapping, path checks, no-execution checks.
7. **Backup round trip:** export → validate → restore on clean fixture, every section toggle, cross-OS archive fixture, safety backup and rollback on injected failure, interrupted restore marker, older-schema migration, newer-schema rejection.
8. **Archive attacks:** traversal, absolute paths, symlinks, duplicate names, member-count and size limits, zip bomb, encrypted-with-wrong-passphrase, credential-containing archive.
9. **Merge:** duplicates skipped, conflicts reported, caches rebuilt, ledger never overwritten.
10. **Exports:** CSV formula injection, RFC 4180 escaping, exact decimals, timestamps, disclaimers.
11. **Fault injection:** crash/power-loss matrix (15.1), disk full, read-only folder, file locks, clock jump, network loss, missing model, resumable jobs.
12. **Multi-device fixtures:** archive made on one OS fixture restored on another with identical values.
13. **Erase and retention:** erase-all fixture, pruning reports, ledger untouched.

Each acceptance criterion in this document maps to at least one automated test or a documented manual QA step.

### 17.2 Incident response and key rotation (user guidance in Help)
- **Suspected key leak:** open Settings → Data Sources → Replace/Delete key; the App deletes it from the secure store and stops dependent jobs. Then revoke the key at the provider and create a new one, enter it in the App, and run the health check. The App never shows the old key back.
- **Lost device or stolen laptop:** the App has no remote wipe. Guidance: if the OS login and disk encryption are strong, exposure is limited; for extra safety, revoke API keys at providers and change passwords for any accounts; if encrypted backups may be exposed, create new ones with a new passphrase and delete old copies (old encrypted backups stay unreadable without the passphrase).
- **Forgotten backup passphrase:** unrecoverable by design; the App says so at creation and on failure. The user can make a new backup with a new passphrase from the live data.
- **Corrupt data discovered:** stop, read the Data Health integrity message, restore the latest verified backup or a safety copy; do not edit the database file with other tools while the App is running. The damaged copy is kept in `recovery/`.
- **Unexpected network behaviour:** check Data Health and the local logs; the allow-list test suite verifies only approved hosts; report details with the redacted diagnostics.

Acceptance:
- AC-SS-TT-01: All 13 test groups run in CI on fixtures with no live network access and pass.
- AC-SS-TT-02: The credential leak gate fails the build on a planted secret in any scanned location.
- AC-SS-TT-03: Help contains the four incident guides with steps matching the UI; key replace/delete flows work and are audited.
- AC-SS-TT-04: A new backup made after deleting old keys contains no key and the health check confirms NOT_CONFIGURED until re-entry.

---

## 18. Requirements and traceability

### 18.1 Requirements (FR-SS)
- FR-SS-01 (P0) Local data folder layout, OS default locations, pointer recovery, user-only permissions, sanitized names, disk-space pre-checks, cloud-sync detection warning.
- FR-SS-02 (P0) SQLite setup: WAL, foreign keys, pragmas, single-writer pattern, decimal strings, UTC timestamps, parameterized SQL, append-only triggers, online backup API only.
- FR-SS-03 (P0) Schema migrations: checksummed forward-only files, automatic pre-migration backup, transaction, post-migration verifiers, rollback on failure.
- FR-SS-04 (P0) Integrity check catalogue (startup fast, daily full, pre-backup, post-restore): database, triggers, ledger verifier, paper self-check, money invariants, Parquet verifier, scoreboard sample, calendar, backup freshness; results in audit log and Data Health.
- FR-SS-05 (P0) Parquet write protocol, manifest-only reads, checksums, immutable files, compaction/retirement, tamper handling, no-code-execution rule, retention pruning.
- FR-SS-06 (P0) Encryption: OS keyring primary; encrypted vault fallback (AES-256-GCM, Argon2id/scrypt); optional encrypted backups; TLS verification; honest local-protection notes.
- FR-SS-07 (P0) SecretsPort: store/retrieve/replace/delete per source; masked display; CoinDCX private keys rejected; never written to DB, files, logs, exports, backups, diagnostics, or browser.
- FR-SS-08 (P0) Credential scan gate on backups, exports, and diagnostics; CI secret scanning; leak test suite across every output path.
- FR-SS-09 (P0) Logging: local rotating logs, content allow/deny lists, central redaction filter, audit log separate and append-only, redacted scanner-gated diagnostics.
- FR-SS-10 (P0) Local web/API security: 127.0.0.1 bind, per-launch token, Host/Origin checks, CSP and security headers, no cookies/CORS/external assets, input validation, output escaping, safe file endpoints, outbound allow-list and TLS.
- FR-SS-11 (P0) Portable backup archive format with manifest, checksums, row counts, README, section toggles, no keys/logs/vault/absolute paths, atomic creation, backup_runs, scheduled local backups with retention and stale alert, monthly restore test.
- FR-SS-12 (P0) User data exports (CSV/JSON/HTML) with redaction, decimal exactness, CSV formula-injection escaping, disclaimers, cleanup.
- FR-SS-13 (P0) User data imports with staging, validation, quarantine, idempotent hash, provenance, no-overwrite rule.
- FR-SS-14 (P0) Backup import validation pipeline: safe extraction (traversal/symlink/bomb limits), manifest/format, checksums, staged DB and ledger verification, Parquet manifest, credential scan, preview, newer-schema rejection.
- FR-SS-15 (P0) Replace restore: safety backup, quiesce, rollback-marker swap, forward migration, verification, cache rebuild, audit, completion card, automatic rollback on failure.
- FR-SS-16 (P1) Merge import: insert-only ledger union, settings rules, cache rebuild, conflict report, safety backup.
- FR-SS-17 (P0) Recovery Mode and read-only safe mode: startup failure handling, quarantine with WAL/SHM, backup list, locate data folder, diagnostics, no auto-repair of ledger.
- FR-SS-18 (P0) Multi-device portability: OS-neutral archive, version rule, key re-entry, move checklist, cross-OS restore fixtures, no sync.
- FR-SS-19 (P0) Error recovery: crash/power-loss matrix, disk full, permissions, locks, clock jump, network loss, missing model, resumable idempotent jobs, standard error envelope.
- FR-SS-20 (P0) Privacy: no telemetry/accounts, allow-listed network only, assistant offline, plain privacy documentation, retention and pruning rules, erase-all flow with honest limits.
- FR-SS-21 (P0) Security and storage test suite (17.1) in CI with no live network.
- FR-SS-22 (P1) Optional encrypted data folder or app PIN lock (P2) documented as future; not required for v1.

### 18.2 Traceability
| Area | Section | Also |
|---|---|---|
| Invariants and threat model | 1 | MASTER 13.2, 16; TECH 24 |
| Data classification | 2 | MASTER 13.2 |
| Layout, permissions, disk, cloud warning | 3 | TECH 8.8; MASTER 13.1 |
| SQLite configuration, migrations, corruption | 4 | TECH 8.1, 8.5; DATABASE_SCHEMA 10 |
| Parquet layer | 5 | DATABASE_SCHEMA 2, 6 |
| Integrity checks | 6 | DATABASE_SCHEMA 7.3, 13 |
| Encryption | 7 | TECH 24; MASTER 13.2 |
| Credential storage | 8 | API spec 4; TECH 24; MASTER 13.2 |
| Logs and diagnostics | 9 | TECH 24; MASTER 13.2 |
| Local web/API security | 10 | TECH 21.1, 24 |
| Portable backups | 11 | MASTER 13.3; TECH 23.1, 23.3; DATABASE_SCHEMA 11 |
| Exports, imports, merge | 12 | MASTER 13.3, 13.4; TECH 23.2 |
| Restoration and Recovery Mode | 13 | DATABASE_SCHEMA 11; TECH 23.2 |
| Multi-device portability | 14 | MASTER 13.3 |
| Error recovery | 15 | MASTER 15.3; TECH 24 |
| Privacy and erase | 16 | MASTER 13.1, 13.2 |
| Testing and incident response | 17 | MASTER 17; TECH 24 |

### 18.3 Change notes
- **CN-SS-01:** This document consolidates and refines the storage, backup, privacy, and security rules from `MASTER_REQUIREMENTS.md` section 13, `TECHNICAL_ARCHITECTURE.md` sections 8, 23, 24, and `DATABASE_SCHEMA.md` sections 2, 6, 7, 10–13. Where table names differed between earlier drafts, the DDL in `DATABASE_SCHEMA.md` is authoritative (`paper_cash_ledger`, `paper_tax_entries`, `prediction_snapshots`, `parquet_files`, `backup_runs`, `schema_migrations`, `audit_log`).
- **CN-SS-02:** Assistant conversations are stored locally in SQLite (new `assistant_conversations` table per `UI_UX_SPECIFICATION.md` 13.3) and are excluded from backups by default; they contain no credentials and are cleared with confirmation.
- **CN-SS-03:** Plaintext credential storage is not a normal option; the encrypted vault fallback is used when no OS secure store exists, with explicit user opt-in. Any unsupported plaintext path requires typed acknowledgment, is audited, and is disabled in packaged builds.
- **CN-SS-04:** The live SQLite and Parquet files are not app-encrypted by default; protection relies on OS account permissions and full-disk encryption, with the limitation stated in Settings. Optional encrypted data folder or app lock is planned (P2).

**End of SECURITY_AND_LOCAL_STORAGE_SPECIFICATION.md**

