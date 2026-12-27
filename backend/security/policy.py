"""Security & permission policy enforcement for JARVIS.

Principles enforced here:
- Zero arbitrary terminal command execution.
- Strict allowlist for desktop application launch/close.
- Strict path sandboxing to approved directories (resolves symlinks and `..`).
- Human-in-the-loop confirmation flags for sensitive operations.
"""
from __future__ import annotations

import re
from enum import Enum
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from backend.config import Settings


class PermissionLevel(str, Enum):
    AUTO = "auto"        # Safe, read-only or explicitly harmless
    CONFIRM = "confirm"  # Requires explicit user approval before running
    DENY = "deny"        # Always blocked


class SecurityError(PermissionError):
    """Raised when a requested action violates JARVIS security policy."""


# Conservative list of URL schemes allowed for browser automation
ALLOWED_URL_SCHEMES = {"http", "https"}

# Patterns indicative of unsafe shell-command injection attempts
_DANGEROUS_COMMAND_PATTERNS = [
    re.compile(r"\b(rm\s+-rf|del\s+/f|rd\s+/s|format\s+[a-z]:|diskpart|regedit|bcdedit)\b", re.I),
    re.compile(r"\b(powershell|pwsh|cmd\.exe|wscript|cscript|mshta|rundll32)\b", re.I),
    re.compile(r"(&&|\|\||;|\|\s*sh|\$\(|`[^`]+`)"),
]


class SecurityPolicy:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # Allow runtime additions from UI/preferences (persisted in SQLite)
        self._extra_approved_dirs: List[Path] = []

    def add_approved_dir(self, path: str | Path) -> Path:
        resolved = Path(path).expanduser().resolve()
        if not resolved.exists():
            resolved.mkdir(parents=True, exist_ok=True)
        if not resolved.is_dir():
            raise SecurityError(f"Approved path is not a directory: {resolved}")
        if resolved not in self.get_approved_dirs():
            self._extra_approved_dirs.append(resolved)
        return resolved

    def remove_approved_dir(self, path: str | Path) -> bool:
        target = Path(path).expanduser().resolve()
        before = len(self._extra_approved_dirs)
        self._extra_approved_dirs = [p for p in self._extra_approved_dirs if p != target]
        return len(self._extra_approved_dirs) < before

    def set_extra_approved_dirs(self, paths: List[str]) -> None:
        valid: List[Path] = []
        for raw in paths:
            try:
                p = Path(raw).expanduser().resolve()
                if p.is_dir():
                    valid.append(p)
            except OSError:
                continue
        self._extra_approved_dirs = valid

    def get_approved_dirs(self) -> List[Path]:
        all_dirs: List[Path] = []
        seen = set()
        for d in [*self.settings.approved_dirs, *self._extra_approved_dirs]:
            resolved = d.expanduser().resolve()
            key = str(resolved).lower()
            if key not in seen:
                seen.add(key)
                all_dirs.append(resolved)
        return all_dirs

    def validate_path(self, raw_path: str | Path, *, must_exist: bool = False) -> Path:
        """Resolve a path and enforce that it resides inside an approved directory."""
        if not raw_path or not str(raw_path).strip():
            raise SecurityError("Empty path is not permitted.")
        candidate = Path(str(raw_path).strip()).expanduser()
        if not candidate.is_absolute():
            # Relative paths resolve against the default JARVIS workspace
            base = self.get_approved_dirs()[0]
            candidate = base / candidate
        resolved = candidate.resolve(strict=False)

        approved = self.get_approved_dirs()
        allowed = False
        for root in approved:
            try:
                resolved.relative_to(root)
                allowed = True
                break
            except ValueError:
                continue

        if not allowed:
            raise SecurityError(
                f"Access denied: '{resolved}' is outside approved directories."
            )
        if must_exist and not resolved.exists():
            raise FileNotFoundError(f"Path not found: {resolved}")
        return resolved

    def resolve_app(self, app_name: str, discovered_apps: dict | None = None) -> Tuple[str, dict]:
        """Resolve a user-provided app name strictly against built-in and (optionally)
        discovered Desktop/Start Menu apps, while always blocking restricted shell/admin tools.
        """
        from backend.tools.app_discovery import is_restricted_app_name

        cleaned = (app_name or "").strip().lower()
        if not cleaned:
            raise SecurityError("Application name cannot be empty.")

        if is_restricted_app_name(cleaned, self.settings.restricted_apps):
            raise SecurityError(
                f"Application '{app_name}' is restricted by security policy."
            )

        # Direct canonical match in built-in approved apps
        if cleaned in self.settings.approved_apps:
            return cleaned, self.settings.approved_apps[cleaned]

        # Friendly alias or display name match in built-in approved apps
        for key, info in self.settings.approved_apps.items():
            aliases = [str(a).lower() for a in info.get("aliases", [])]
            display = str(info.get("display_name", "")).lower()
            if cleaned == display or cleaned in aliases:
                return key, info

        # Optionally match discovered Windows Desktop / Start Menu apps
        if self.settings.allow_discovered_apps and discovered_apps:
            if cleaned in discovered_apps:
                return cleaned, discovered_apps[cleaned]
            # Exact display name match
            for key, info in discovered_apps.items():
                display = str(info.get("display_name", "")).lower()
                if cleaned == display:
                    return key, info
            # Substring / prefix fuzzy match (e.g., "word" -> "Microsoft Word", "spotify" -> "Spotify")
            candidates = []
            for key, info in discovered_apps.items():
                display = str(info.get("display_name", "")).lower()
                if cleaned in display or key == cleaned.replace(" ", "_"):
                    candidates.append((len(display), key, info))
            if candidates:
                candidates.sort(key=lambda item: item[0])
                _, best_key, best_info = candidates[0]
                return best_key, best_info

        raise SecurityError(
            f"Application '{app_name}' was not found among approved or installed desktop apps."
        )

    def validate_url(self, url: str) -> str:
        cleaned = (url or "").strip()
        if not cleaned:
            raise SecurityError("URL cannot be empty.")
        # Reject explicit non-http(s) schemes like javascript:, data:, file:, vbscript:
        scheme_match = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", cleaned)
        if scheme_match:
            scheme = scheme_match.group(1).lower()
            if scheme not in ALLOWED_URL_SCHEMES:
                raise SecurityError(f"Blocked URL scheme '{scheme}'. Only http/https allowed.")
        else:
            cleaned = "https://" + cleaned
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() not in ALLOWED_URL_SCHEMES:
            raise SecurityError(f"Blocked URL scheme '{parsed.scheme}'. Only http/https allowed.")
        if not parsed.netloc:
            raise SecurityError(f"Invalid URL: '{url}'")
        return cleaned

    def check_unsafe_command_intent(self, text: str) -> Optional[str]:
        """Detect explicit attempts to request arbitrary terminal/system commands."""
        lowered = text.lower()
        if any(phrase in lowered for phrase in [
            "run command", "execute command", "shell command", "terminal command",
            "powershell", "cmd.exe", "format drive", "delete system32", "registry",
        ]):
            return "Arbitrary terminal or system-level command execution is disabled by security policy."
        for pattern in _DANGEROUS_COMMAND_PATTERNS:
            if pattern.search(text):
                return "Detected restricted command pattern. JARVIS only executes approved tools."
        return None

    def tool_permission_level(self, tool_name: str, args: dict | None = None) -> PermissionLevel:
        """Central permission table for every tool in the registry."""
        args = args or {}
        if tool_name in {
            "get_system_status",
            "list_approved_apps",
            "list_open_windows",
            "list_files",
            "search_files",
            "read_file_summary",
            "summarize_emails",
            "list_calendar_events",
            "create_email_draft",
            "get_memory",
        }:
            return PermissionLevel.AUTO

        if tool_name in {
            "open_app",
            "focus_window",
            "open_url",
            "web_search",
            "extract_webpage",
            "create_folder",
            "create_document",
            "save_preference",
        }:
            return PermissionLevel.AUTO

        if tool_name in {"type_text", "press_hotkey", "mouse_click"}:
            return PermissionLevel.CONFIRM if self.settings.confirm_desktop_input else PermissionLevel.AUTO

        if tool_name in {
            "close_app",
            "rename_file",
            "move_file",
            "delete_file",
            "organize_downloads",
            "send_email",
            "fill_web_form",
            "create_calendar_event",
        }:
            return PermissionLevel.CONFIRM

        return PermissionLevel.DENY
