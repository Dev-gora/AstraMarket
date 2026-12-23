"""Settings and data-folder configuration."""

from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = APP_ROOT / "config"
DEFAULT_SETTINGS_PATH = CONFIG_DIR / "default_settings.json"


class SettingsError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


REQUIRED_KEYS = ("app", "horizons", "risk", "costs", "data", "validation")


def validate_settings(settings: dict[str, Any]) -> None:
    if not isinstance(settings, dict):
        raise SettingsError("BAD_SETTINGS", "Settings must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in settings:
            raise SettingsError("MISSING_SETTING_GROUP", f"A required settings group is missing: {key}")
    if settings["app"].get("paper_only") is not True:
        raise SettingsError("PAPER_ONLY_REQUIRED", "This build only supports paper trading. app.paper_only must be true.")
    risk = settings["risk"]
    try:
        risk_pct = float(risk["risk_per_trade_pct"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SettingsError("BAD_RISK_PCT", "risk.risk_per_trade_pct must be a number") from exc
    if not 0 < risk_pct <= 2:
        raise SettingsError("RISK_PCT_RANGE", "Risk per trade must be above 0 and at most 2 percent")
    if float(risk.get("heat_cap_pct", 6)) > 6:
        raise SettingsError("HEAT_CAP_RANGE", "Heat cap must not be above 6 percent")
    horizons = settings["horizons"]
    for market_key, names in (("stock", ("swing_days", "medium_days")), ("crypto", ("short_days", "medium_days", "long_days"))):
        for name in names:
            value = horizons.get(market_key, {}).get(name)
            if not isinstance(value, int) or value <= 0:
                raise SettingsError("BAD_HORIZON", f"horizons.{market_key}.{name} must be a positive whole number of days")


def load_settings(user_path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    base = json.loads(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8"))
    if user_path is not None:
        override = json.loads(Path(user_path).read_text(encoding="utf-8"))
        base = _deep_merge(base, override)
    validate_settings(base)
    return base


def default_data_dir() -> Path:
    env = os.environ.get("FINANCER_DATA_DIR")
    if env:
        return Path(env)
    if sys.platform == "win32":
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(root) / "Financer"
    return Path.home() / ".local" / "share" / "financer"


def cost_presets() -> dict[str, Any]:
    return json.loads((CONFIG_DIR / "cost_presets.json").read_text(encoding="utf-8"))
