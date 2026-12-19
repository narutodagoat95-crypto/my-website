"""Tiny JSON persistence for AuroraFX profiles and preferences."""
from __future__ import annotations

import json
import os
from pathlib import Path

APP_NAME = "AuroraFX"

DEFAULT_SETTINGS = {
    "auto_switch": False,
    "restore_on_exit": True,
    "apply_last": False,
}


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_path() -> Path:
    return config_dir() / "profiles.json"


def load() -> dict:
    try:
        raw = json.loads(data_path().read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raw = {}
    except (OSError, ValueError):
        raw = {}
    return {
        "profiles": [p for p in raw.get("profiles", []) if isinstance(p, dict) and p.get("name")],
        "settings": {**DEFAULT_SETTINGS, **raw.get("settings", {})},
        "last": raw.get("last", {}) if isinstance(raw.get("last", {}), dict) else {},
    }


def save(data: dict) -> None:
    path = data_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)
