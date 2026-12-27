"""Secret handling helper.

Masks API keys when returning settings to the UI and supports optional
OS keyring integration without making it a hard dependency.
"""
from __future__ import annotations

import os
from typing import Optional


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    stripped = value.strip()
    if len(stripped) <= 8:
        return "*" * len(stripped)
    return f"{stripped[:4]}...{stripped[-4:]}"


def get_secret(key_name: str, fallback: str = "") -> str:
    env_val = os.getenv(key_name)
    if env_val:
        return env_val
    try:
        import keyring  # type: ignore
        stored = keyring.get_password("jarvis-desktop-agent", key_name)
        if stored:
            return stored
    except Exception:
        pass
    return fallback


def set_secret(key_name: str, value: str) -> str:
    """Persist secret to OS keyring if available, else current process env only."""
    os.environ[key_name] = value
    try:
        import keyring  # type: ignore
        keyring.set_password("jarvis-desktop-agent", key_name, value)
        return "keyring"
    except Exception:
        return "session_env"


def is_keyring_available() -> bool:
    try:
        import keyring  # type: ignore  # noqa: F401
        return True
    except Exception:
        return False
