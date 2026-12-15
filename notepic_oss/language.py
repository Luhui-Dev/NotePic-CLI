"""Resolve the help language once per CLI invocation, without changing the process locale."""

from __future__ import annotations

import locale
import os
import re
import subprocess
import sys
from typing import Optional


def _language(tag: str) -> Optional[str]:
    """Map POSIX locales and BCP 47 tags. None means no language preference."""
    tag = tag.strip().lower().split(".", 1)[0].split("@", 1)[0].replace("_", "-")
    if tag in ("", "c", "posix") or not re.fullmatch(r"[a-z]{2,3}(?:-[a-z0-9]{2,8})*", tag):
        return None
    language, *parts = tag.split("-")
    if language == "zh":
        if parts and parts[0] in ("hans", "chs"):
            return "zh-CN"
        if not parts or parts[0] in ("cn", "sg", "my"):
            return "zh-CN"
    return "en"


def _platform_locale() -> str:
    if sys.platform == "darwin":
        # macOS often reports en_US through Python even for a Chinese UI.
        try:
            result = subprocess.run(
                ["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
                capture_output=True, text=True, timeout=1, check=True,
            )
            match = re.search(r'\(\s*"?([a-zA-Z0-9_-]+)', result.stdout)
            if match:
                return match[1]
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    elif sys.platform == "win32":
        try:
            import ctypes
            identifier = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if identifier in locale.windows_locale:
                return locale.windows_locale[identifier]
        except (AttributeError, OSError):
            pass

    try:
        if hasattr(locale, "LC_MESSAGES"):
            messages = locale.getlocale(locale.LC_MESSAGES)[0]
            if messages:
                return messages
        return locale.getlocale()[0] or ""
    except (ValueError, locale.Error):
        return ""


def resolve_language(preference: str) -> str:
    if preference != "system":
        return preference

    for name in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        value = os.environ.get(name, "")
        for tag in value.split(":") if name == "LANGUAGE" else [value]:
            language = _language(tag)
            if language:
                return language

    return _language(_platform_locale()) or "en"
