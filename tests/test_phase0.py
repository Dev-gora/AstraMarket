"""Phase 0 tooling tests: imports, import rules, fixtures, dev_check, CI config."""

from __future__ import annotations

import ast
import hashlib
import importlib
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"


def test_every_app_module_imports() -> None:
    modules = []
    for path in sorted((ROOT / "app").rglob("*.py")):
        rel = path.relative_to(ROOT).with_suffix("")
        parts = list(rel.parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        modules.append(".".join(parts))
    assert "app.main" in modules and "app.core.risk" in modules
    for name in modules:
        importlib.import_module(name)


def test_core_imports_are_pure() -> None:
    forbidden = ("app.adapters", "app.services", "app.main", "app.api", "fastapi", "sqlite3", "httpx", "requests")
    for path in sorted((ROOT / "app" / "core").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = "." * node.level + (node.module or "")
                names = [base]
            for name in names:
                assert not name.startswith(forbidden), f"{path.name} imports forbidden module {name}"


def test_dev_check_static_passes() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/dev_check.py", "--static-only"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _copy_project(target: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", "*.db", "*.db-wal", "*.db-shm")
    shutil.copy2(ROOT / "pyproject.toml", target / "pyproject.toml")
    for name in ("app", "scripts", "tests", "config"):
        shutil.copytree(ROOT / name, target / name, ignore=ignore)


def test_planted_lint_and_import_errors_fail_the_checks() -> None:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="financer_planted_") as tmp:
        copy = Path(tmp)
        _copy_project(copy)
        planted = copy / "app" / "core" / "_planted_bad.py"
        planted.write_text("import os\nfrom app.services import risk_service\n", encoding="utf-8")

        ruff = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "app", "scripts", "tests"],
            cwd=copy,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert ruff.returncode != 0, "ruff must fail on a planted lint error"

        sys_path_added = str(ROOT)
        if sys_path_added not in sys.path:
            sys.path.insert(0, sys_path_added)
        from scripts.dev_check import _find_tool  # type: ignore[import-not-found]

        imports = subprocess.run(
            _find_tool("lint-imports"),
            cwd=copy,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert imports.returncode != 0, "import-linter must fail on a planted core import"

        check = subprocess.run(
            [sys.executable, "scripts/dev_check.py", "--static-only"],
            cwd=copy,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert check.returncode != 0, "dev_check must fail on a planted error"


def test_fixture_manifest_matches_and_checks_hash() -> None:
    manifest = json.loads((FIXTURES / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["format"] == "financer-fixture-manifest-v1"
    data_file = FIXTURES / "base" / "base300.csv"
    actual = hashlib.sha256(data_file.read_bytes()).hexdigest()
    assert manifest["files"]["base/base300.csv"]["sha256"] == actual
    lines = data_file.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "date,open,high,low,close,volume"
    assert len(lines) == 301
    result = subprocess.run(
        [sys.executable, "scripts/fixture_manifest.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Fixture manifest OK" in result.stdout


def test_fixture_manifest_rejects_unlisted_changed_and_missing_files() -> None:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="financer_fixtures_") as tmp:
        copy = Path(tmp) / "fixtures"
        shutil.copytree(FIXTURES, copy)

        def code() -> int:
            result = subprocess.run(
                [sys.executable, "scripts/fixture_manifest.py", "--dir", str(copy)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            return result.returncode

        assert code() == 0

        extra = copy / "base" / "unlisted.csv"
        extra.write_text("a,b\n1,2\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "scripts/fixture_manifest.py", "--dir", str(copy)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert result.returncode == 1 and "Unlisted fixture: base/unlisted.csv" in result.stdout
        extra.unlink()

        data_file = copy / "base" / "base300.csv"
        original = data_file.read_text(encoding="utf-8")
        data_file.write_text(original + "\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "scripts/fixture_manifest.py", "--dir", str(copy)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert result.returncode == 1 and "Changed fixture: base/base300.csv" in result.stdout
        data_file.write_text(original, encoding="utf-8")

        data_file.unlink()
        result = subprocess.run(
            [sys.executable, "scripts/fixture_manifest.py", "--dir", str(copy)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert result.returncode == 1 and "Missing fixture: base/base300.csv" in result.stdout


def test_ci_workflow_has_required_gates() -> None:
    path = ROOT / ".github" / "workflows" / "ci.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    triggers = workflow.get("on", workflow.get(True))
    assert "pull_request" in triggers
    jobs = workflow["jobs"]
    assert "pr-fast" in jobs and "nightly" in jobs
    matrix = jobs["pr-fast"]["strategy"]["matrix"]
    assert "ubuntu-latest" in matrix["os"] and "windows-latest" in matrix["os"]
    assert "3.11" in matrix["python-version"] and "3.12" in matrix["python-version"]
    text = path.read_text(encoding="utf-8")
    for needle in ("ruff check", "lint-imports", "fixture_manifest.py", "dev_check.py", "detect_secrets"):
        assert needle in text, f"CI workflow is missing: {needle}"
    assert jobs["nightly"]["if"] == "github.event_name == 'schedule'"


def test_registry_rejects_duplicates_and_unknown_names() -> None:
    from app.registry import Component, Registry, RegistryError

    reg = Registry()
    item = Component(name="technical", kind="engine", version="0.1.0", factory=dict)
    reg.register(item)
    assert reg.names("engine") == ["technical"]
    assert reg.get("engine", "technical") is item
    try:
        reg.register(item)
        raise AssertionError("duplicate must fail")
    except RegistryError as exc:
        assert exc.code == "DUPLICATE_COMPONENT"
    try:
        reg.get("engine", "missing")
        raise AssertionError("unknown must fail")
    except RegistryError as exc:
        assert exc.code == "UNKNOWN_COMPONENT"
    try:
        reg.register(Component(name="x", kind="not_a_kind", version="1", factory=dict))
        raise AssertionError("bad kind must fail")
    except RegistryError as exc:
        assert exc.code == "UNKNOWN_KIND"


def test_logging_setup_writes_local_log_only(tmp_path: Path) -> None:
    from app.logging_setup import setup_logging

    root = logging.getLogger("financer")
    before = list(root.handlers)
    try:
        first = setup_logging(tmp_path)
        second = setup_logging(tmp_path)
        assert first == second
        assert first.parent == tmp_path / "logs"
        logging.getLogger("financer.test").info("logging works")
        for handler in root.handlers:
            handler.flush()
        assert first.exists()
        assert "logging works" in first.read_text(encoding="utf-8")
        assert len([h for h in root.handlers if h not in before]) == 1
    finally:
        for handler in list(root.handlers):
            if handler not in before:
                root.removeHandler(handler)
                handler.close()


def test_python_m_app_version_prints_version_and_data_folder(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["FINANCER_DATA_DIR"] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "-m", "app", "--version"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stderr
    assert "AstraMarket 0.1.0" in result.stdout
    assert str(tmp_path) in result.stdout


def test_readme_states_python_requirement() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Python 3.11+" in text
