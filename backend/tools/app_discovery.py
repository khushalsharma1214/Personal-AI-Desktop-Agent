"""Windows Desktop & Start Menu application discovery.

Discovers normal installed user applications from Desktop and Start Menu
shortcuts (`.lnk`, `.url`) so JARVIS can launch the user's apps safely without
ever executing arbitrary shell commands.

Security guarantees:
- Restricted system/shell/admin tools remain strictly blocked.
- Uninstallers and updaters are filtered out.
- Discovered apps are launched strictly by resolved shortcut/executable path
  (never by arbitrary command string or shell=True).
"""
from __future__ import annotations

import os
import platform
import re
from pathlib import Path
from typing import Any, Dict, List


_SKIP_NAME_PATTERNS = re.compile(
    r"\b(uninstall|uninst|remove|setup|updater|update|repair|modify|readme|manual|help|license|website|release notes)\b",
    re.I,
)

_RESTRICTED_STEMS = {
    "cmd",
    "command prompt",
    "powershell",
    "windows powershell",
    "windows powershell (x86)",
    "windows powershell ise",
    "windows powershell ise (x86)",
    "pwsh",
    "powershell 7",
    "regedit",
    "registry editor",
    "diskpart",
    "bcdedit",
    "format",
    "netsh",
    "sc",
    "wscript",
    "cscript",
    "mshta",
    "rundll32",
    "computer management",
    "local security policy",
    "group policy",
    "services",
    "event viewer",
    "windows terminal",
    "terminal",
    "git bash",
    "git cmd",
}


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return slug or "app"


def _candidate_scan_dirs() -> List[tuple[Path, str]]:
    if platform.system() != "Windows":
        return []
    dirs: List[tuple[Path, str]] = []
    home = Path.home()
    env = os.environ

    for label, path in [
        ("desktop", home / "Desktop"),
        ("desktop", Path(env["OneDrive"]) / "Desktop" if env.get("OneDrive") else None),
        ("desktop", Path(env["PUBLIC"]) / "Desktop" if env.get("PUBLIC") else Path(r"C:\Users\Public\Desktop")),
        ("start_menu", Path(env["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs" if env.get("APPDATA") else None),
        ("start_menu", Path(env["PROGRAMDATA"]) / r"Microsoft\Windows\Start Menu\Programs" if env.get("PROGRAMDATA") else Path(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs")),
    ]:
        if path and path.exists() and path.is_dir():
            dirs.append((path, label))
    return dirs


def is_restricted_app_name(name: str, restricted_list: List[str]) -> bool:
    low = (name or "").strip().lower()
    if not low:
        return True
    if low in _RESTRICTED_STEMS:
        return True
    for r in restricted_list:
        r_low = r.lower().replace(".exe", "")
        if low == r.lower() or low == r_low:
            return True
    # Block obvious shell/admin variants (e.g. "Windows PowerShell 5.1", "Command Prompt (Admin)", "Anaconda Prompt")
    if any(
        tok in low
        for tok in (
            "powershell",
            "command prompt",
            "anaconda prompt",
            "cmd.exe",
            "registry editor",
            "regedit",
            "diskpart",
            "bcdedit",
            "administrative tools",
            "developer command",
            "native tools command",
        )
    ):
        return True
    return False


def discover_windows_apps(restricted_list: List[str], max_apps: int = 300) -> Dict[str, Dict[str, Any]]:
    """Return a dict of `{app_key: metadata}` discovered from Desktop & Start Menu."""
    discovered: Dict[str, Dict[str, Any]] = {}
    seen_names: set[str] = set()

    for root, source in _candidate_scan_dirs():
        try:
            iterator = root.iterdir() if source == "desktop" else root.rglob("*")
            for item in iterator:
                if not item.is_file():
                    continue
                if item.suffix.lower() not in {".lnk", ".url", ".exe"}:
                    continue
                display = item.stem.strip()
                if not display or len(display) < 2:
                    continue
                if _SKIP_NAME_PATTERNS.search(display):
                    continue
                if is_restricted_app_name(display, restricted_list):
                    continue
                norm = display.lower()
                if norm in seen_names:
                    continue
                seen_names.add(norm)
                base_key = _slugify(display)
                key = base_key
                suffix = 2
                while key in discovered:
                    key = f"{base_key}_{suffix}"
                    suffix += 1
                discovered[key] = {
                    "key": key,
                    "display_name": display,
                    "aliases": [norm],
                    "launch_path": str(item.resolve()),
                    "source": source,
                    "installed": True,
                    "allow_close": False,
                    "process_names": [],
                }
                if len(discovered) >= max_apps:
                    return discovered
        except OSError:
            continue

    return discovered
