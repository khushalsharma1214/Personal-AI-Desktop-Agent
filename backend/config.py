"""Configuration management for JARVIS.

Loads `.env` values using only the Python standard library so there are
no extra runtime dependencies, and keeps safe defaults for local-first use.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DEFAULT_WORKSPACE_DIR = DATA_DIR / "workspace"


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(ROOT_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _default_approved_apps() -> Dict[str, Dict[str, object]]:
    """Explicit allowlist of approved desktop applications.

    Each entry maps a canonical app key to safe executable candidates and
    friendly aliases. No arbitrary shell commands are ever permitted.
    """
    return {
        "notepad": {
            "display_name": "Notepad",
            "aliases": ["notepad", "notes", "text editor"],
            "executable": ["notepad.exe"],
            "process_names": ["notepad.exe"],
            "allow_close": True,
        },
        "calculator": {
            "display_name": "Calculator",
            "aliases": ["calculator", "calc"],
            "executable": ["calc.exe"],
            "process_names": ["CalculatorApp.exe", "calc.exe"],
            "allow_close": True,
        },
        "vscode": {
            "display_name": "Visual Studio Code",
            "aliases": ["vs code", "vscode", "visual studio code", "code"],
            "executable": ["code.cmd", "code.exe", "code"],
            "process_names": ["Code.exe"],
            "allow_close": True,
        },
        "chrome": {
            "display_name": "Google Chrome",
            "aliases": ["chrome", "google chrome", "browser"],
            "executable": ["chrome.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
            "process_names": ["chrome.exe"],
            "allow_close": True,
        },
        "edge": {
            "display_name": "Microsoft Edge",
            "aliases": ["edge", "microsoft edge", "msedge"],
            "executable": ["msedge.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
            "process_names": ["msedge.exe"],
            "allow_close": True,
        },
        "explorer": {
            "display_name": "File Explorer",
            "aliases": ["explorer", "file explorer", "files", "my computer"],
            "executable": ["explorer.exe"],
            "process_names": ["explorer.exe"],
            "allow_close": False,
        },
        "paint": {
            "display_name": "Paint",
            "aliases": ["paint", "mspaint"],
            "executable": ["mspaint.exe"],
            "process_names": ["mspaint.exe"],
            "allow_close": True,
        },
        "task_manager": {
            "display_name": "Task Manager",
            "aliases": ["task manager", "taskmgr"],
            "executable": ["taskmgr.exe"],
            "process_names": ["Taskmgr.exe"],
            "allow_close": False,
        },
    }


def _parse_approved_dirs() -> List[Path]:
    dirs: List[Path] = [DEFAULT_WORKSPACE_DIR.resolve()]
    raw = os.getenv("JARVIS_APPROVED_DIRS", "").strip()
    if raw:
        for part in raw.split(os.pathsep):
            cleaned = part.strip()
            if cleaned:
                dirs.append(Path(cleaned).expanduser().resolve())
    # Deduplicate while preserving order
    unique: List[Path] = []
    seen = set()
    for d in dirs:
        key = str(d).lower()
        if key not in seen:
            seen.add(key)
            unique.append(d)
    return unique


@dataclass
class Settings:
    app_name: str = "JARVIS"
    version: str = "1.0.0"

    llm_mode: str = field(default_factory=lambda: os.getenv("JARVIS_LLM_MODE", "auto").lower())
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    openai_base_url: str = field(default_factory=lambda: os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"))

    ollama_base_url: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"))
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "llama3.1:8b"))

    db_path: Path = field(default_factory=lambda: Path(os.getenv("JARVIS_DB_PATH", str(DATA_DIR / "jarvis.db"))))
    approved_dirs: List[Path] = field(default_factory=_parse_approved_dirs)
    approved_apps: Dict[str, Dict[str, object]] = field(default_factory=_default_approved_apps)
    restricted_apps: List[str] = field(
        default_factory=lambda: [
            "regedit", "regedit.exe", "diskpart", "diskpart.exe",
            "powershell", "powershell.exe", "cmd", "cmd.exe", "pwsh", "pwsh.exe",
            "format", "bcdedit", "netsh", "sc",
        ]
    )
    confirm_desktop_input: bool = field(default_factory=lambda: _parse_bool(os.getenv("JARVIS_CONFIRM_DESKTOP_INPUT"), True))
    allow_discovered_apps: bool = field(default_factory=lambda: _parse_bool(os.getenv("JARVIS_ALLOW_DISCOVERED_APPS"), True))

    google_credentials_path: Path = field(default_factory=lambda: Path(os.getenv("GOOGLE_CREDENTIALS_PATH", str(ROOT_DIR / "credentials.json"))))
    google_token_path: Path = field(default_factory=lambda: Path(os.getenv("GOOGLE_TOKEN_PATH", str(ROOT_DIR / "token.json"))))
    enable_demo_data: bool = field(default_factory=lambda: _parse_bool(os.getenv("JARVIS_ENABLE_DEMO_DATA"), True))

    stt_engine: str = field(default_factory=lambda: os.getenv("JARVIS_STT_ENGINE", "browser").lower())
    tts_engine: str = field(default_factory=lambda: os.getenv("JARVIS_TTS_ENGINE", "browser").lower())

    host: str = field(default_factory=lambda: os.getenv("JARVIS_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("JARVIS_PORT", "8000")))

    def ensure_directories(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        DEFAULT_WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
