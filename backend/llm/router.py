"""Hybrid local/cloud LLM router.

Modes:
- auto:    Prefer local Ollama for privacy & zero cost; fall back to OpenAI if configured; else offline planner.
- ollama:  Always try local Ollama; fall back to offline planner if unreachable.
- openai:  Always try OpenAI API; fall back to offline planner if unconfigured or unreachable.
- offline: Deterministic built-in NLU & multi-step planner.
"""
from __future__ import annotations

from typing import Any, Dict, List

from backend.config import Settings
from backend.llm.base import LLMResponse
from backend.llm.ollama_provider import OllamaProvider
from backend.llm.openai_provider import OpenAIProvider
from backend.llm.planner import OfflinePlanner
from backend.security.secrets import get_secret


class LLMRouter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mode = settings.llm_mode if settings.llm_mode in {"auto", "openai", "ollama", "offline"} else "auto"
        self.planner = OfflinePlanner()

    def _openai(self) -> OpenAIProvider:
        key = get_secret("OPENAI_API_KEY", self.settings.openai_api_key)
        return OpenAIProvider(api_key=key, model=self.settings.openai_model, base_url=self.settings.openai_base_url)

    def _ollama(self) -> OllamaProvider:
        return OllamaProvider(base_url=self.settings.ollama_base_url, model=self.settings.ollama_model)

    async def status(self) -> Dict[str, Any]:
        openai_ok = self._openai().configured
        ollama_ok, ollama_models = await self._ollama().is_available()
        active = "offline"
        if self.mode == "ollama" and ollama_ok:
            active = "ollama"
        elif self.mode == "openai" and openai_ok:
            active = "openai"
        elif self.mode == "auto":
            if ollama_ok:
                active = "ollama"
            elif openai_ok:
                active = "openai"
        return {
            "mode": self.mode,
            "active_provider": active,
            "openai_configured": openai_ok,
            "openai_model": self.settings.openai_model,
            "ollama_available": ollama_ok,
            "ollama_model": self.settings.ollama_model,
            "ollama_models": ollama_models,
        }

    async def route_and_chat(
        self,
        *,
        user_text: str,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        is_final_synthesis: bool = False,
    ) -> LLMResponse:
        if self.mode == "offline":
            return self.planner.plan(user_text)

        if self.mode == "openai":
            provider = self._openai()
            if provider.configured:
                try:
                    return await provider.chat(messages, tools=None if is_final_synthesis else tools)
                except Exception as exc:
                    resp = self.planner.plan(user_text)
                    resp.reasoning = f"OpenAI unavailable ({exc}); fell back to offline planner."
                    return resp
            return self.planner.plan(user_text)

        if self.mode == "ollama":
            ollama = self._ollama()
            available, _ = await ollama.is_available()
            if available:
                try:
                    return await ollama.chat(messages, tools=None if is_final_synthesis else tools)
                except Exception as exc:
                    resp = self.planner.plan(user_text)
                    resp.reasoning = f"Ollama unavailable ({exc}); fell back to offline planner."
                    return resp
            return self.planner.plan(user_text)

        # AUTO mode: prefer local Ollama -> cloud OpenAI -> offline planner
        ollama = self._ollama()
        if await self._quick_ollama_check(ollama):
            try:
                return await ollama.chat(messages, tools=None if is_final_synthesis else tools)
            except Exception:
                pass

        openai = self._openai()
        if openai.configured:
            try:
                return await openai.chat(messages, tools=None if is_final_synthesis else tools)
            except Exception:
                pass

        return self.planner.plan(user_text)

    @staticmethod
    async def _quick_ollama_check(ollama: OllamaProvider) -> bool:
        ok, _ = await ollama.is_available()
        return ok
