"""Central Tool Registry with OpenAI/Ollama schema generation, security
policy gating, execution timing, and SQLite audit logging.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from backend.memory.store import MemoryStore
from backend.security.confirmation import ConfirmationManager
from backend.security.policy import PermissionLevel, SecurityError, SecurityPolicy


ToolHandler = Callable[..., Dict[str, Any]]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, Any]
    handler: ToolHandler
    risk_level: str = "low"
    category: str = "general"


class ToolRegistry:
    def __init__(
        self,
        policy: SecurityPolicy,
        memory: MemoryStore,
        confirmations: ConfirmationManager,
    ) -> None:
        self.policy = policy
        self.memory = memory
        self.confirmations = confirmations
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    def list_tools(self) -> List[Dict[str, Any]]:
        out = []
        for spec in self._tools.values():
            perm = self.policy.tool_permission_level(spec.name)
            out.append(
                {
                    "name": spec.name,
                    "description": spec.description,
                    "category": spec.category,
                    "risk_level": spec.risk_level,
                    "permission": perm.value,
                    "parameters": spec.parameters,
                }
            )
        return out

    def to_llm_schemas(self) -> List[Dict[str, Any]]:
        """Return OpenAI / Ollama compatible tool-calling JSON schemas."""
        return [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.parameters,
                },
            }
            for spec in self._tools.values()
            if self.policy.tool_permission_level(spec.name) != PermissionLevel.DENY
        ]

    def execute(
        self,
        name: str,
        arguments: Dict[str, Any],
        *,
        conversation_id: str,
        bypass_confirmation: bool = False,
    ) -> Dict[str, Any]:
        spec = self._tools.get(name)
        if not spec:
            self.memory.log_task(
                conversation_id=conversation_id,
                tool_name=name,
                arguments=arguments,
                permission_level=PermissionLevel.DENY.value,
                status="blocked",
                result_summary=f"Unknown tool '{name}' rejected.",
            )
            return {"status": "error", "error": f"Unknown tool: {name}"}

        perm = self.policy.tool_permission_level(name, arguments)
        if perm == PermissionLevel.DENY:
            self.memory.log_task(
                conversation_id=conversation_id,
                tool_name=name,
                arguments=arguments,
                permission_level=perm.value,
                status="blocked",
                result_summary="Blocked by security policy.",
            )
            return {"status": "blocked", "error": f"Tool '{name}' is blocked by security policy."}

        if perm == PermissionLevel.CONFIRM and not bypass_confirmation:
            summary = self._summarize_action(name, arguments)
            conf = self.confirmations.create(
                conversation_id=conversation_id,
                tool_name=name,
                arguments=arguments,
                summary=summary,
                risk_level=spec.risk_level,
            )
            self.memory.log_task(
                conversation_id=conversation_id,
                tool_name=name,
                arguments=arguments,
                permission_level=perm.value,
                status="awaiting_confirmation",
                result_summary=summary,
            )
            return {
                "status": "awaiting_confirmation",
                "confirmation": conf,
                "message": f"Approval required: {summary}",
            }

        start = time.perf_counter()
        try:
            result = spec.handler(**(arguments or {}))
            duration_ms = int((time.perf_counter() - start) * 1000)
            status = result.get("status", "ok") if isinstance(result, dict) else "ok"
            summary = str(result.get("message") or result.get("summary") or status)[:250] if isinstance(result, dict) else str(result)[:250]
            self.memory.log_task(
                conversation_id=conversation_id,
                tool_name=name,
                arguments=arguments,
                permission_level=perm.value,
                status=status,
                result_summary=summary,
                duration_ms=duration_ms,
            )
            return result if isinstance(result, dict) else {"status": "ok", "data": result}
        except SecurityError as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            self.memory.log_task(
                conversation_id=conversation_id,
                tool_name=name,
                arguments=arguments,
                permission_level=perm.value,
                status="blocked",
                result_summary=str(exc),
                duration_ms=duration_ms,
            )
            return {"status": "blocked", "error": str(exc)}
        except Exception as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            self.memory.log_task(
                conversation_id=conversation_id,
                tool_name=name,
                arguments=arguments,
                permission_level=perm.value,
                status="error",
                result_summary=str(exc),
                duration_ms=duration_ms,
            )
            return {"status": "error", "error": str(exc)}

    @staticmethod
    def _summarize_action(name: str, args: Dict[str, Any]) -> str:
        if name == "send_email":
            return f"Send email to {args.get('to', '?')} with subject '{args.get('subject', '')}'"
        if name == "delete_file":
            return f"Delete file '{args.get('path', '?')}'"
        if name == "move_file":
            return f"Move '{args.get('source', '?')}' to '{args.get('destination', '?')}'"
        if name == "rename_file":
            return f"Rename '{args.get('source', '?')}' to '{args.get('new_name', '?')}'"
        if name == "organize_downloads":
            return "Organize files in approved workspace into categorized subfolders"
        if name == "close_app":
            return f"Close application '{args.get('app_name', '?')}'"
        if name == "type_text":
            preview = str(args.get("text", ""))[:60]
            return f"Type text into active window: \"{preview}\""
        if name == "press_hotkey":
            return f"Press keyboard shortcut: {args.get('keys', [])}"
        if name == "mouse_click":
            return f"Click mouse at ({args.get('x', '?')}, {args.get('y', '?')})"
        if name == "fill_web_form":
            return f"Fill web form at '{args.get('url', '?')}'"
        if name == "create_calendar_event":
            return f"Create calendar event '{args.get('title', '?')}' at {args.get('start_time', '?')}"
        return f"Execute {name} with arguments {args}"
