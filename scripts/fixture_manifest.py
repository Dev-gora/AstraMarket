"""Create or check tests/fixtures/MANIFEST.json. No network needed.

Usage:
    python scripts/fixture_manifest.py            # check (default)
    python scripts/fixture_manifest.py --update   # rewrite hashes after adding fixtures
    python scripts/fixture_manifest.py --dir path/to/fixtures
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "tests" / "fixtures"
MANIFEST_NAME = "MANIFEST.json"
FORMAT = "financer-fixture-manifest-v1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def discover(fixtures_dir: Path) -> list[str]:
    """List fixture files as POSIX paths, sorted. The manifest itself is excluded."""
    if not fixtures_dir.is_dir():
        return []
    out = []
    for path in fixtures_dir.rglob("*"):
        if not path.is_file() or path.name == MANIFEST_NAME:
            continue
        if "__pycache__" in path.parts:
            continue
        out.append(path.relative_to(fixtures_dir).as_posix())
    return sorted(out)


def build_manifest(fixtures_dir: Path, created_at: str | None = None) -> dict:
    files = {}
    for rel in discover(fixtures_dir):
        path = fixtures_dir / rel
        files[rel] = {"sha256": sha256_file(path), "size": path.stat().st_size}
    return {
        "format": FORMAT,
        "algorithm": "sha256",
        "note": "Synthetic test fixtures only. No licensed or real market data.",
        "created_at": created_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "files": files,
    }


def verify_manifest(fixtures_dir: Path) -> list[str]:
    """Return a list of problems. An empty list means the manifest matches the files."""
    manifest_path = fixtures_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        return [f"Missing {MANIFEST_NAME}. Run: python scripts/fixture_manifest.py --update"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"Cannot read {MANIFEST_NAME}: {exc}"]
    if manifest.get("format") != FORMAT:
        return [f"Unsupported manifest format: {manifest.get('format')!r}"]
    listed = manifest.get("files")
    if not isinstance(listed, dict):
        return ["Manifest has no files object"]
    problems: list[str] = []
    on_disk = set(discover(fixtures_dir))
    for rel in sorted(on_disk - set(listed)):
        problems.append(f"Unlisted fixture: {rel}")
    for rel in sorted(set(listed) - on_disk):
        problems.append(f"Missing fixture: {rel}")
    for rel in sorted(on_disk & set(listed)):
        path = fixtures_dir / rel
        entry = listed[rel]
        actual_hash = sha256_file(path)
        if entry.get("sha256") != actual_hash:
            problems.append(f"Changed fixture: {rel} (sha256 does not match manifest)")
        if entry.get("size") != path.stat().st_size:
            problems.append(f"Changed fixture: {rel} (size does not match manifest)")
    return problems


def update_manifest(fixtures_dir: Path) -> dict:
    manifest = build_manifest(fixtures_dir)
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    (fixtures_dir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check or update the test fixture manifest.")
    parser.add_argument("--update", action="store_true", help="Rewrite MANIFEST.json for the current files")
    parser.add_argument("--dir", default=str(DEFAULT_DIR), help="Fixture folder (default: tests/fixtures)")
    args = parser.parse_args(argv)
    fixtures_dir = Path(args.dir)
    if args.update:
        manifest = update_manifest(fixtures_dir)
        print(f"Manifest updated: {len(manifest['files'])} file(s)")
        return 0
    problems = verify_manifest(fixtures_dir)
    if problems:
        for problem in problems:
            print(f"FIXTURE ERROR: {problem}")
        return 1
    manifest = json.loads((fixtures_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    print(f"Fixture manifest OK: {len(manifest['files'])} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
