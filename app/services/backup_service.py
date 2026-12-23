"""Backup export, validation, restore, and erase-all for the local database.

Backups contain the database only. No API keys, tokens, or log files are stored in the app,
so none can leak into an archive. An archive must pass validation before any restore writes.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import __version__
from ..adapters.database import Database

BACKUP_FORMAT = "financer-backup-v1"
ALLOWED_ENTRIES = ("manifest.json", "README.txt", "db.sqlite")
README_TEXT = (
    "AstraMarket backup archive\n"
    "========================\n"
    "This archive holds your local AstraMarket database.\n"
    "Market data in it was downloaded from public sources. It is for your personal use only.\n"
    "Do not redistribute market data.\n"
    "No API keys or passwords are inside this archive.\n"
    "Restore it only into a trusted copy of AstraMarket.\n"
    "This is a learning tool, not investment advice.\n"
)


class BackupError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "000Z"


def _snapshot_db_bytes(db: Database) -> bytes:
    """Consistent copy of the SQLite database into memory using the SQLite backup API."""
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".sqlite")
    os.close(tmp_fd)
    try:
        target = sqlite3.connect(tmp_name)
        try:
            with db._lock:
                db._conn.backup(target)
        finally:
            target.close()
        return Path(tmp_name).read_bytes()
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def _counts(db_bytes: bytes) -> dict[str, int]:
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".sqlite")
    os.close(tmp_fd)
    try:
        Path(tmp_name).write_bytes(db_bytes)
        conn = sqlite3.connect(tmp_name)
        try:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            out: dict[str, int] = {}
            for t in ("instruments", "candles", "predictions", "recommendations", "outcomes", "paper_fills"):
                if t in tables:
                    out[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            return out
        finally:
            conn.close()
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def export_backup(db: Database, destination_dir: str | os.PathLike[str], *, label: str = "") -> dict[str, Any]:
    db_bytes = _snapshot_db_bytes(db)
    created = _now()
    manifest = {
        "format": BACKUP_FORMAT,
        "app_version": __version__,
        "created_at": created,
        "files": {"db.sqlite": {"sha256": _sha256(db_bytes), "size": len(db_bytes)}},
        "counts": _counts(db_bytes),
        "contains_credentials": False,
        "market_data_notice": "Personal use only. Do not redistribute market data.",
    }
    out_dir = Path(destination_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = created.replace(":", "").replace("-", "")
    suffix = f"_{label}" if label else ""
    path = out_dir / f"backup_{stamp}{suffix}.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        info_date = (2026, 1, 1, 0, 0, 0)
        for name, data in (
            ("manifest.json", json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")),
            ("README.txt", README_TEXT.encode("utf-8")),
            ("db.sqlite", db_bytes),
        ):
            zi = zipfile.ZipInfo(name, date_time=info_date)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, data)
    return {"path": str(path), "manifest": manifest}


def validate_backup(zip_path: str | os.PathLike[str]) -> tuple[dict[str, Any], bytes]:
    """Validate an archive fully before restore. Returns (manifest, db_bytes)."""
    path = Path(zip_path)
    if not path.exists():
        raise BackupError("ARCHIVE_NOT_FOUND", "Backup file was not found")
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise BackupError("BAD_ARCHIVE", "The file is not a valid backup archive") from exc
    with zf:
        names = zf.namelist()
        for n in names:
            if n not in ALLOWED_ENTRIES or ".." in n or n.startswith("/") or "\\" in n:
                raise BackupError("UNSAFE_ARCHIVE", f"The archive contains an unexpected entry: {n}")
            info = zf.getinfo(n)
            if info.file_size > 512 * 1024 * 1024:
                raise BackupError("ARCHIVE_TOO_LARGE", "An archive entry is too large")
        if "manifest.json" not in names:
            raise BackupError("MISSING_MANIFEST", "The archive has no manifest")
        try:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise BackupError("BAD_MANIFEST", "The archive manifest cannot be read") from exc
        if manifest.get("format") != BACKUP_FORMAT:
            if str(manifest.get("format", "")).startswith("financer-backup-v") and int(str(manifest["format"]).split("v")[-1]) > 1:
                raise BackupError("NEWER_SCHEMA", "This backup was made by a newer version of the app")
            raise BackupError("UNKNOWN_FORMAT", "The backup format is not supported")
        if manifest.get("contains_credentials"):
            raise BackupError("CREDENTIAL_GATE", "The archive declares that it contains credentials. Restore was blocked.")
        for need in ("README.txt", "db.sqlite"):
            if need not in names:
                raise BackupError("MISSING_FILE", f"The archive is missing {need}")
        db_bytes = zf.read("db.sqlite")
        expected = manifest.get("files", {}).get("db.sqlite", {}).get("sha256")
        if expected != _sha256(db_bytes):
            raise BackupError("CHECKSUM_MISMATCH", "The database checksum does not match the manifest")
        if b"PRIVATE KEY" in db_bytes or b"api_secret" in db_bytes.lower():
            raise BackupError("CREDENTIAL_GATE", "The archive contains credential-like text. Restore was blocked.")
        # Check the database is readable and healthy before any replace.
        tmp_fd, tmp_name = tempfile.mkstemp(suffix=".sqlite")
        os.close(tmp_fd)
        try:
            Path(tmp_name).write_bytes(db_bytes)
            conn = sqlite3.connect(tmp_name)
            try:
                status = conn.execute("PRAGMA integrity_check").fetchone()[0]
                if status != "ok":
                    raise BackupError("CORRUPT_BACKUP", "The backup database failed its integrity check")
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "schema_migrations" not in tables:
                    raise BackupError("CORRUPT_BACKUP", "The backup database has no schema history")
            finally:
                conn.close()
        finally:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    return manifest, db_bytes


def restore_backup(db: Database, zip_path: str | os.PathLike[str], safety_dir: str | os.PathLike[str]) -> dict[str, Any]:
    """Validate, make a safety backup, then replace the live database from the archive."""
    manifest, db_bytes = validate_backup(zip_path)
    safety = export_backup(db, safety_dir, label="pre_restore")
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".sqlite")
    os.close(tmp_fd)
    try:
        Path(tmp_name).write_bytes(db_bytes)
        source = sqlite3.connect(tmp_name)
        try:
            with db._lock:
                source.backup(db._conn)
        finally:
            source.close()
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
    db.migrate()
    db.execute(
        "INSERT INTO audit_log (event_type, actor, details_json) VALUES ('BACKUP_RESTORED','USER',?)",
        (json.dumps({"archive_created_at": manifest.get("created_at")}),),
    )
    return {"restored": True, "manifest": manifest, "safety_backup": safety["path"]}


def erase_all_data(database_path: str | os.PathLike[str]) -> dict[str, Any]:
    """Delete the local database files. The caller must close the Database first."""
    base = Path(database_path)
    removed: list[str] = []
    for suffix in ("", "-wal", "-shm", "-journal"):
        p = Path(str(base) + suffix)
        if p.exists():
            p.unlink()
            removed.append(str(p))
    return {"erased": True, "removed": removed, "note": "All local app data in the database folder was erased."}
