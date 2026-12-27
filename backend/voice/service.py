"""Voice processing status & optional local STT/TTS adapters.

Supports:
- Browser Web Speech API (default zero-setup STT & TTS right inside the React UI)
- Optional local Whisper (STT)
- Optional Edge TTS / pyttsx3 (TTS)
"""
from __future__ import annotations

from typing import Any, Dict

from backend.config import Settings


class VoiceService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def status(self) -> Dict[str, Any]:
        whisper_ok = False
        edge_tts_ok = False
        pyttsx3_ok = False
        try:
            import whisper  # type: ignore  # noqa: F401
            whisper_ok = True
        except Exception:
            pass
        try:
            import edge_tts  # type: ignore  # noqa: F401
            edge_tts_ok = True
        except Exception:
            pass
        try:
            import pyttsx3  # type: ignore  # noqa: F401
            pyttsx3_ok = True
        except Exception:
            pass
        return {
            "stt_engine": self.settings.stt_engine,
            "tts_engine": self.settings.tts_engine,
            "whisper_installed": whisper_ok,
            "edge_tts_installed": edge_tts_ok,
            "pyttsx3_installed": pyttsx3_ok,
            "browser_speech_ready": True,
        }

    def speak_local(self, text: str) -> Dict[str, Any]:
        """Speak text on host speakers via pyttsx3 when available."""
        try:
            import pyttsx3  # type: ignore
            engine = pyttsx3.init()
            engine.say(text[:400])
            engine.runAndWait()
            return {"status": "ok", "engine": "pyttsx3"}
        except Exception as exc:
            return {
                "status": "not_configured",
                "error": f"Local TTS unavailable ({exc}). Using browser speech synthesis instead.",
            }
