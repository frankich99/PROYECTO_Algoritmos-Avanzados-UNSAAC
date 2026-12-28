"""Credenciales locales de proveedores; nunca se envían al cliente."""

from __future__ import annotations

import os
from pathlib import Path
import threading
from typing import Literal


Provider = Literal["openweathermap", "tomtom"]
_NAMES = {"openweathermap": "OPENWEATHERMAP_API_KEY", "tomtom": "TOMTOM_API_KEY"}
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
_CACHE_LOCK = threading.Lock()
_ENV_CACHE: dict[tuple[str, int, int], dict[str, str]] = {}
_MAX_CACHE_ENTRIES = 16


def _strip_unquoted_comment(raw: str) -> str:
    return raw.split("#", 1)[0].strip()


def _parse_env_value(raw: str) -> str:
    value = raw.strip()
    if not value:
        return ""
    quote = value[0]
    if quote in ('"', "'"):
        chars: list[str] = []
        escaped = False
        for ch in value[1:]:
            if quote == '"' and escaped:
                chars.append(ch)
                escaped = False
                continue
            if quote == '"' and ch == "\\":
                escaped = True
                continue
            if ch == quote:
                return "".join(chars)
            chars.append(ch)
        if escaped:
            chars.append("\\")
        return "".join(chars).strip()
    return _strip_unquoted_comment(value)


def _parse_env_file(path: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    with path.open(encoding="utf-8") as source:
        for line in source:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("export") and len(stripped) > 6 and stripped[6].isspace():
                stripped = stripped[6:].lstrip()
            key, sep, raw_value = stripped.partition("=")
            if not sep:
                continue
            env_name = key.strip()
            if env_name:
                parsed[env_name] = _parse_env_value(raw_value)
    return parsed


def _load_cached_env(path: Path) -> dict[str, str]:
    try:
        resolved = path.resolve()
        stat = resolved.stat()
    except OSError:
        return {}
    resolved_str = str(resolved)
    cache_key = (resolved_str, stat.st_mtime_ns, stat.st_size)
    with _CACHE_LOCK:
        cached = _ENV_CACHE.get(cache_key)
        if cached is not None:
            return cached
        try:
            parsed = _parse_env_file(resolved)
        except (OSError, UnicodeError):
            return {}
        for existing in [k for k in _ENV_CACHE if k[0] == resolved_str]:
            del _ENV_CACHE[existing]
        while len(_ENV_CACHE) >= _MAX_CACHE_ENTRIES:
            _ENV_CACHE.pop(next(iter(_ENV_CACHE)))
        _ENV_CACHE[cache_key] = parsed
        return parsed


def provider_key(provider: Provider) -> str:
    name = _NAMES[provider]
    if name in os.environ:
        return os.environ[name].strip()
    return _load_cached_env(_ENV_FILE).get(name, "")
