"""User preferences, independent of document paths and storage credentials."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

LANGUAGES = ("system", "en", "zh-CN")


def preferences_path() -> Path:
    root = Path(os.getenv("XDG_CONFIG_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".config"
    return root / "notepic" / "config.json"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError(f"Invalid JSON in {path}. Repair it before saving settings.") from None
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}.")
    return data


def language_preference() -> str:
    # Broken local settings must not prevent access to help or other commands.
    try:
        language = _read(preferences_path()).get("language")
    except (OSError, ValueError, RuntimeError):
        return "system"
    return language if language in LANGUAGES else "system"


def set_language(language: str) -> None:
    if language not in LANGUAGES:
        raise ValueError("Expected system, en or zh-CN.")
    path = preferences_path()
    data = _read(path)
    data["language"] = language
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False)
    pending = Path(tmp.name)
    try:
        with tmp:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
            tmp.write("\n")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
