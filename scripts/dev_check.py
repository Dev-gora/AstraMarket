"""Local quality check used by developers and CI. No network needed.

Stages:
  1. compile check
  2. fixture manifest check
  3. lint (ruff)
  4. import rules (import-linter)
  5. tests with coverage (pytest-cov)

Use --static-only to skip stage 5. Exit code is non-zero if any stage fails.
"""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _find_tool(name: str) -> list[str]:
    """Return the command that runs a console tool from the current Python environment."""
    scripts = Path(sysconfig.get_path("scripts"))
    candidates = [scripts / name, scripts / f"{name}.exe", scripts / f"{name}.cmd"]
    for path in candidates:
        if path.is_file():
            return [str(path)]
    return [name]


def _run(label: str, cmd: list[str]) -> bool:
    print(f"[dev_check] {label}")
    result = subprocess.run(cmd, cwd=ROOT)
    status = "passed" if result.returncode == 0 else "FAILED"
    print(f"[dev_check] {label}: {status}")
    return result.returncode == 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run AstraMarket local quality checks.")
    parser.add_argument("--static-only", action="store_true", help="Skip the pytest stage")
    args = parser.parse_args(argv)

    needed = ["ruff", "importlinter"]
    if not args.static_only:
        needed += ["pytest", "pytest_cov", "coverage"]
    missing = [name for name in needed if importlib.util.find_spec(name) is None]
    if missing:
        print("Missing dev tools: " + ", ".join(missing))
        print('Install them with: python -m pip install -e ".[dev]"')
        return 2

    stages: list[tuple[str, list[str]]] = [
        ("1/5 compile check", [sys.executable, "-m", "compileall", "-q", "app", "scripts"]),
        ("2/5 fixture manifest check", [sys.executable, "scripts/fixture_manifest.py"]),
        ("3/5 lint (ruff)", [sys.executable, "-m", "ruff", "check", "app", "scripts", "tests"]),
        ("4/5 import rules (import-linter)", _find_tool("lint-imports")),
    ]
    if not args.static_only:
        stages.append(
            (
                "5/5 tests with coverage",
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "--cov=app",
                    "--cov-report=term-missing",
                    "--cov-fail-under=60",
                ],
            )
        )

    ok = True
    for label, cmd in stages:
        if not _run(label, cmd):
            ok = False
            break
    if ok:
        print("dev_check passed")
        return 0
    print("dev_check failed")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
