"""SQLite storage adapter: pragmas, forward-only migrations with checksums, safety helpers."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class StorageError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _require(cond: bool, code: str, message: str) -> None:
    if not cond:
        raise StorageError(code, message)


class Database:
    """One SQLite database with a single connection guarded by a re-entrant lock."""

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._apply_pragmas()
        self.migrate()

    def _apply_pragmas(self) -> None:
        cur = self._conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA trusted_schema=OFF")
        cur.execute("PRAGMA secure_delete=ON")
        cur.execute("PRAGMA synchronous=NORMAL")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def migrate(self, migrations_dir: Path | None = None) -> list[str]:
        """Apply pending .sql migrations in name order. Existing checksums must match."""
        directory = migrations_dir or MIGRATIONS_DIR
        applied: list[str] = []
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations ("
                    "name TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
                )
                done = {r["name"]: r["checksum"] for r in self._conn.execute("SELECT name, checksum FROM schema_migrations")}
                for path in sorted(directory.glob("*.sql")):
                    sql = path.read_text(encoding="utf-8")
                    checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
                    if path.name in done:
                        _require(
                            done[path.name] == checksum,
                            "MIGRATION_CHECKSUM_MISMATCH",
                            f"Migration {path.name} changed after it was applied. Restore the original file.",
                        )
                        continue
                    self._conn.execute("SAVEPOINT migration")
                    try:
                        for statement in _split_statements(sql):
                            self._conn.execute(statement)
                        self._conn.execute(
                            "INSERT INTO schema_migrations (name, checksum) VALUES (?, ?)", (path.name, checksum)
                        )
                        self._conn.execute("RELEASE SAVEPOINT migration")
                    except sqlite3.Error as exc:
                        self._conn.execute("ROLLBACK TO SAVEPOINT migration")
                        self._conn.execute("RELEASE SAVEPOINT migration")
                        raise StorageError("MIGRATION_FAILED", f"{path.name}: {exc}") from exc
                    applied.append(path.name)
                self._conn.execute("COMMIT")
            except Exception:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
        return applied

    # ------------------------------------------------------------ generic access
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, tuple(params))

    def executemany(self, sql: str, seq: Iterable[Iterable[Any]]) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.executemany(sql, [tuple(p) for p in seq])

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, tuple(params)).fetchall()]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def transaction(self) -> "_Txn":
        return _Txn(self)

    def pragma(self, name: str) -> Any:
        with self._lock:
            row = self._conn.execute(f"PRAGMA {name}").fetchone()
            return row[0] if row else None


class _Txn:
    def __init__(self, db: Database):
        self.db = db

    def __enter__(self) -> Database:
        self.db._lock.acquire()
        self.db._conn.execute("BEGIN IMMEDIATE")
        return self.db

    def __exit__(self, exc_type, exc, tb) -> bool:
        try:
            if exc_type is None:
                self.db._conn.execute("COMMIT")
            else:
                self.db._conn.execute("ROLLBACK")
        finally:
            self.db._lock.release()
        return False


def _split_statements(sql: str) -> list[str]:
    """Split SQL text into complete statements, keeping trigger bodies (BEGIN ... END;) intact."""
    statements: list[str] = []
    buf: list[str] = []
    in_trigger = False
    for line in sql.splitlines(keepends=True):
        stripped = line.strip()
        if not buf and (stripped.startswith("--") or not stripped):
            continue
        buf.append(line)
        upper = stripped.upper()
        if upper.startswith("CREATE TRIGGER"):
            in_trigger = True
        if in_trigger:
            if upper.endswith("END;"):
                statements.append("".join(buf).strip())
                buf = []
                in_trigger = False
            continue
        if stripped.endswith(";"):
            statements.append("".join(buf).strip())
            buf = []
    remainder = "".join(buf).strip()
    if remainder and not remainder.startswith("--"):
        statements.append(remainder)
    return [s for s in statements if s]
