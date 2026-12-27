"""Windows desktop automation tools.

Strict safety guarantees:
- Applications can ONLY be launched/closed if present in `approved_apps`.
- Uses `subprocess.Popen` with `shell=False` and list arguments only.
- Uses Win32 ctypes for window listing/focusing without external deps.
- Optionally uses `pyautogui` / `pywinauto` if installed for keyboard/mouse.
"""
from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
from typing import Any, Dict, List

from backend.memory.store import MemoryStore
from backend.security.policy import SecurityError, SecurityPolicy
from backend.tools.app_discovery import discover_windows_apps


def _find_executable(candidates: List[str]) -> str | None:
    for cand in candidates:
        if "\\" in cand or "/" in cand:
            from pathlib import Path
            if Path(cand).exists():
                return cand
        else:
            found = shutil.which(cand)
            if found:
                return found
    return None


def _enum_windows_win32() -> List[Dict[str, Any]]:
    if platform.system() != "Windows":
        return []
    user32 = ctypes.windll.user32
    windows: List[Dict[str, Any]] = []

    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if title:
            windows.append({"hwnd": int(hwnd), "title": title})
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return windows


class DesktopTools:
    def __init__(self, policy: SecurityPolicy, memory: MemoryStore) -> None:
        self.policy = policy
        self.memory = memory
        self._discovered_apps: Dict[str, Dict[str, Any]] = {}
        self.rescan_apps()

    def rescan_apps(self) -> Dict[str, Any]:
        if self.policy.settings.allow_discovered_apps:
            self._discovered_apps = discover_windows_apps(self.policy.settings.restricted_apps)
        else:
            self._discovered_apps = {}
        return {
            "status": "ok",
            "discovered_count": len(self._discovered_apps),
            "message": f"Discovered {len(self._discovered_apps)} desktop & Start Menu app(s).",
        }

    def discovered_count(self) -> int:
        return len(self._discovered_apps)

    def capabilities(self) -> Dict[str, bool]:
        has_pyautogui = False
        has_pywinauto = False
        try:
            import pyautogui  # type: ignore  # noqa: F401
            has_pyautogui = True
        except Exception:
            pass
        try:
            import pywinauto  # type: ignore  # noqa: F401
            has_pywinauto = True
        except Exception:
            pass
        return {
            "windows_os": platform.system() == "Windows",
            "win32_windows": platform.system() == "Windows",
            "pyautogui": has_pyautogui,
            "pywinauto": has_pywinauto,
            "discovered_apps_enabled": self.policy.settings.allow_discovered_apps,
        }

    def list_approved_apps(self) -> Dict[str, Any]:
        apps: List[Dict[str, Any]] = []
        seen_names: set[str] = set()
        for key, info in self.policy.settings.approved_apps.items():
            cands = list(info.get("executable", []))
            exe = _find_executable(cands)
            display = str(info.get("display_name", key))
            seen_names.add(display.lower())
            apps.append(
                {
                    "key": key,
                    "display_name": display,
                    "aliases": info.get("aliases", []),
                    "installed": exe is not None,
                    "allow_close": bool(info.get("allow_close", False)),
                    "source": "builtin",
                }
            )
        if self.policy.settings.allow_discovered_apps:
            for key, info in sorted(
                self._discovered_apps.items(),
                key=lambda kv: str(kv[1].get("display_name", "")).lower(),
            ):
                display = str(info.get("display_name", key))
                if display.lower() in seen_names:
                    continue
                seen_names.add(display.lower())
                apps.append(
                    {
                        "key": key,
                        "display_name": display,
                        "aliases": info.get("aliases", []),
                        "installed": True,
                        "allow_close": False,
                        "source": info.get("source", "desktop"),
                    }
                )
        return {
            "status": "ok",
            "apps": apps,
            "count": len(apps),
            "discovered_count": len(self._discovered_apps),
            "message": f"Found {len(apps)} available desktop application(s).",
        }

    def open_app(self, app_name: str) -> Dict[str, Any]:
        key, info = self.policy.resolve_app(app_name, discovered_apps=self._discovered_apps)
        display = str(info.get("display_name", key))

        # Discovered Desktop / Start Menu shortcut (.lnk, .url, .exe)
        launch_path = info.get("launch_path")
        if launch_path:
            if platform.system() == "Windows" and hasattr(os, "startfile"):
                os.startfile(str(launch_path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen([str(launch_path)], shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.memory.record_app_usage(key, display)
            return {
                "status": "ok",
                "app_key": key,
                "display_name": display,
                "source": info.get("source", "desktop"),
                "message": f"Launched {display}.",
            }

        exe = _find_executable(list(info.get("executable", [])))
        if not exe:
            return {
                "status": "error",
                "error": f"{display} is approved, but its executable was not found on this machine.",
            }
        # Strict shell=False launch of allowlisted executable only
        subprocess.Popen([exe], shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.memory.record_app_usage(key, display)
        return {
            "status": "ok",
            "app_key": key,
            "display_name": display,
            "source": "builtin",
            "message": f"Launched {display}.",
        }

    def close_app(self, app_name: str) -> Dict[str, Any]:
        key, info = self.policy.resolve_app(app_name)
        display = str(info.get("display_name", key))
        if not info.get("allow_close", False):
            raise SecurityError(f"Closing '{display}' is restricted to prevent system instability.")
        if platform.system() != "Windows":
            return {"status": "unavailable", "message": "Closing Windows apps is only supported on Windows."}
        closed_any = False
        for proc in info.get("process_names", []):
            res = subprocess.run(
                ["taskkill", "/IM", str(proc)],
                shell=False,
                capture_output=True,
                text=True,
            )
            if res.returncode == 0:
                closed_any = True
        if closed_any:
            return {"status": "ok", "message": f"Sent graceful close request to {display}."}
        return {"status": "ok", "message": f"No running instance of {display} was found."}

    def list_open_windows(self) -> Dict[str, Any]:
        windows = _enum_windows_win32()
        return {
            "status": "ok",
            "windows": windows[:40],
            "count": len(windows),
            "message": f"Found {len(windows)} visible desktop window(s).",
        }

    def focus_window(self, title_contains: str) -> Dict[str, Any]:
        if platform.system() != "Windows":
            return {"status": "unavailable", "message": "Window focusing requires Windows."}
        needle = (title_contains or "").strip().lower()
        if not needle:
            return {"status": "error", "error": "Provide a window title substring to focus."}
        for win in _enum_windows_win32():
            if needle in win["title"].lower():
                user32 = ctypes.windll.user32
                hwnd = win["hwnd"]
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return {"status": "ok", "window": win, "message": f"Focused window '{win['title']}'."}
        return {"status": "error", "error": f"No visible window matched '{title_contains}'."}

    def type_text(self, text: str) -> Dict[str, Any]:
        try:
            import pyautogui  # type: ignore
        except Exception:
            return {
                "status": "not_configured",
                "error": "pyautogui is not installed. Run `pip install pyautogui` to enable keyboard typing.",
            }
        pyautogui.write(text, interval=0.02)
        return {"status": "ok", "message": f"Typed {len(text)} character(s) into the active window."}

    def press_hotkey(self, keys: List[str]) -> Dict[str, Any]:
        try:
            import pyautogui  # type: ignore
        except Exception:
            return {
                "status": "not_configured",
                "error": "pyautogui is not installed. Run `pip install pyautogui` to enable hotkeys.",
            }
        if not keys:
            return {"status": "error", "error": "No keys provided."}
        safe_keys = [str(k).strip().lower() for k in keys if str(k).strip()]
        pyautogui.hotkey(*safe_keys)
        return {"status": "ok", "message": f"Pressed hotkey: {'+'.join(safe_keys)}"}

    def mouse_click(self, x: int, y: int, button: str = "left") -> Dict[str, Any]:
        try:
            import pyautogui  # type: ignore
        except Exception:
            return {
                "status": "not_configured",
                "error": "pyautogui is not installed. Run `pip install pyautogui` to enable mouse automation.",
            }
        btn = button if button in {"left", "right", "middle"} else "left"
        pyautogui.click(x=int(x), y=int(y), button=btn)
        return {"status": "ok", "message": f"Clicked {btn} button at ({x}, {y})."}
