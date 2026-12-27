"""Core JARVIS Agent Orchestrator.

Coordinates:
1. Security screening (never executes arbitrary terminal commands)
2. Context loading from SQLite memory (history + user preferences)
3. Hybrid LLM routing (Ollama -> OpenAI -> Offline Planner)
4. Multi-step tool execution with permission gating & confirmation cards
5. Clean natural-language synthesis of execution results
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from backend.config import Settings
from backend.llm.router import LLMRouter
from backend.memory.store import MemoryStore
from backend.security.confirmation import ConfirmationManager
from backend.security.policy import SecurityPolicy
from backend.tools.browser import BrowserTools
from backend.tools.calendar_service import CalendarService
from backend.tools.desktop import DesktopTools
from backend.tools.email_service import EmailService
from backend.tools.files import FileTools
from backend.tools.registry import ToolRegistry, ToolSpec
from backend.tools.system_info import get_system_status
from backend.voice.service import VoiceService


SYSTEM_PROMPT = (
    "You are JARVIS, an intelligent, security-conscious personal desktop assistant for Windows. "
    "Use the provided tools to accomplish desktop, file, email, calendar, browser, and memory tasks. "
    "Never invent arbitrary terminal commands. Be concise, structured, and helpful. "
    "If a tool indicates awaiting_confirmation, clearly inform the user to review and approve the action card."
)


class JarvisOrchestrator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.memory = MemoryStore(settings.db_path)
        self.policy = SecurityPolicy(settings)

        # Load persisted extra approved directories
        saved_dirs = self.memory.get_preference("approved_dirs", [])
        if isinstance(saved_dirs, list):
            self.policy.set_extra_approved_dirs(saved_dirs)

        saved_mode = self.memory.get_preference("llm_mode")
        if saved_mode in {"auto", "openai", "ollama", "offline"}:
            settings.llm_mode = saved_mode

        saved_discovered = self.memory.get_preference("allow_discovered_apps")
        if isinstance(saved_discovered, bool):
            settings.allow_discovered_apps = saved_discovered

        self.confirmations = ConfirmationManager(self.memory)
        self.router = LLMRouter(settings)
        self.desktop = DesktopTools(self.policy, self.memory)
        self.files = FileTools(self.policy)
        self.browser = BrowserTools(self.policy)
        self.email = EmailService(settings)
        self.calendar = CalendarService(settings)
        self.voice = VoiceService(settings)

        self.registry = ToolRegistry(self.policy, self.memory, self.confirmations)
        self._register_all_tools()

    def _register_all_tools(self) -> None:
        # ── System & Memory ───────────────────────────────────────
        self.registry.register(ToolSpec(
            name="get_system_status",
            description="Get current local time, date, OS version, and workspace status.",
            category="system",
            parameters={"type": "object", "properties": {}},
            handler=lambda: get_system_status(self.policy),
        ))
        self.registry.register(ToolSpec(
            name="save_preference",
            description="Save a persistent user preference in SQLite memory.",
            category="memory",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                },
                "required": ["key", "value"],
            },
            handler=self._save_preference_tool,
        ))
        self.registry.register(ToolSpec(
            name="get_memory",
            description="Retrieve remembered user preferences and frequently used applications.",
            category="memory",
            parameters={"type": "object", "properties": {}},
            handler=self._get_memory_tool,
        ))

        # ── Desktop Automation ────────────────────────────────────
        self.registry.register(ToolSpec(
            name="list_approved_apps",
            description="List desktop applications allowed by the security allowlist.",
            category="desktop",
            parameters={"type": "object", "properties": {}},
            handler=self.desktop.list_approved_apps,
        ))
        self.registry.register(ToolSpec(
            name="open_app",
            description="Launch an approved Windows application (e.g. notepad, calculator, vscode, chrome, edge, explorer, paint).",
            category="desktop",
            parameters={
                "type": "object",
                "properties": {"app_name": {"type": "string", "description": "Approved app name or alias"}},
                "required": ["app_name"],
            },
            handler=self.desktop.open_app,
        ))
        self.registry.register(ToolSpec(
            name="close_app",
            description="Gracefully close an approved running Windows application. Requires confirmation.",
            category="desktop",
            risk_level="medium",
            parameters={
                "type": "object",
                "properties": {"app_name": {"type": "string"}},
                "required": ["app_name"],
            },
            handler=self.desktop.close_app,
        ))
        self.registry.register(ToolSpec(
            name="list_open_windows",
            description="List currently visible Windows desktop window titles.",
            category="desktop",
            parameters={"type": "object", "properties": {}},
            handler=self.desktop.list_open_windows,
        ))
        self.registry.register(ToolSpec(
            name="focus_window",
            description="Bring a visible Windows application window to the foreground.",
            category="desktop",
            parameters={
                "type": "object",
                "properties": {"title_contains": {"type": "string"}},
                "required": ["title_contains"],
            },
            handler=self.desktop.focus_window,
        ))
        self.registry.register(ToolSpec(
            name="type_text",
            description="Type text into the currently active window (requires pyautogui & confirmation).",
            category="desktop",
            risk_level="high",
            parameters={
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
            handler=self.desktop.type_text,
        ))
        self.registry.register(ToolSpec(
            name="press_hotkey",
            description="Press a keyboard shortcut in the active window (requires pyautogui & confirmation).",
            category="desktop",
            risk_level="high",
            parameters={
                "type": "object",
                "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
                "required": ["keys"],
            },
            handler=self.desktop.press_hotkey,
        ))
        self.registry.register(ToolSpec(
            name="mouse_click",
            description="Perform a mouse click at coordinates (requires pyautogui & confirmation).",
            category="desktop",
            risk_level="high",
            parameters={
                "type": "object",
                "properties": {
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "button": {"type": "string"},
                },
                "required": ["x", "y"],
            },
            handler=self.desktop.mouse_click,
        ))

        # ── File Management (Sandboxed) ───────────────────────────
        self.registry.register(ToolSpec(
            name="list_files",
            description="List files and folders inside an approved directory.",
            category="files",
            parameters={
                "type": "object",
                "properties": {"directory": {"type": "string"}},
            },
            handler=self.files.list_files,
        ))
        self.registry.register(ToolSpec(
            name="search_files",
            description="Search for files by name across all approved directories.",
            category="files",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
            handler=self.files.search_files,
        ))
        self.registry.register(ToolSpec(
            name="read_file_summary",
            description="Read and summarize a text or PDF file inside an approved directory.",
            category="files",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
            handler=self.files.read_file_summary,
        ))
        self.registry.register(ToolSpec(
            name="create_folder",
            description="Create a new folder inside an approved directory.",
            category="files",
            parameters={
                "type": "object",
                "properties": {"folder_path": {"type": "string"}},
                "required": ["folder_path"],
            },
            handler=self.files.create_folder,
        ))
        self.registry.register(ToolSpec(
            name="create_document",
            description="Create a text/code/markdown document inside an approved directory.",
            category="files",
            parameters={
                "type": "object",
                "properties": {
                    "filename": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["filename"],
            },
            handler=self.files.create_document,
        ))
        self.registry.register(ToolSpec(
            name="rename_file",
            description="Rename a file inside an approved directory. Requires confirmation.",
            category="files",
            risk_level="medium",
            parameters={
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "new_name": {"type": "string"},
                },
                "required": ["source", "new_name"],
            },
            handler=self.files.rename_file,
        ))
        self.registry.register(ToolSpec(
            name="move_file",
            description="Move a file between approved directories. Requires confirmation.",
            category="files",
            risk_level="medium",
            parameters={
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "destination": {"type": "string"},
                },
                "required": ["source", "destination"],
            },
            handler=self.files.move_file,
        ))
        self.registry.register(ToolSpec(
            name="delete_file",
            description="Delete a file or folder inside an approved directory. Requires confirmation.",
            category="files",
            risk_level="high",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
            handler=self.files.delete_file,
        ))
        self.registry.register(ToolSpec(
            name="organize_downloads",
            description="Organize loose files inside an approved directory into category subfolders. Requires confirmation.",
            category="files",
            risk_level="medium",
            parameters={
                "type": "object",
                "properties": {
                    "directory": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                },
            },
            handler=self.files.organize_downloads,
        ))

        # ── Browser Automation ────────────────────────────────────
        self.registry.register(ToolSpec(
            name="open_url",
            description="Open a safe http/https URL in the default browser.",
            category="browser",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
            handler=self.browser.open_url,
        ))
        self.registry.register(ToolSpec(
            name="web_search",
            description="Search Google in the user's default browser.",
            category="browser",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
            handler=self.browser.web_search,
        ))
        self.registry.register(ToolSpec(
            name="extract_webpage",
            description="Extract readable text from a webpage using Playwright.",
            category="browser",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
            handler=self.browser.extract_webpage,
        ))
        self.registry.register(ToolSpec(
            name="fill_web_form",
            description="Fill out a web form using Playwright. Requires confirmation.",
            category="browser",
            risk_level="high",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "fields": {"type": "object"},
                    "submit_selector": {"type": "string"},
                },
                "required": ["url", "fields"],
            },
            handler=self.browser.fill_web_form,
        ))

        # ── Email & Calendar ──────────────────────────────────────
        self.registry.register(ToolSpec(
            name="summarize_emails",
            description="Retrieve, prioritize, and summarize recent emails with deadlines and action items.",
            category="email",
            parameters={
                "type": "object",
                "properties": {"limit": {"type": "integer"}},
            },
            handler=self.email.list_and_analyze_emails,
        ))
        self.registry.register(ToolSpec(
            name="create_email_draft",
            description="Create an email reply draft without sending.",
            category="email",
            parameters={
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
            handler=self.email.create_draft,
        ))
        self.registry.register(ToolSpec(
            name="send_email",
            description="Send an email via Gmail API. Always requires explicit user confirmation.",
            category="email",
            risk_level="high",
            parameters={
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
            handler=self.email.send_email,
        ))
        self.registry.register(ToolSpec(
            name="list_calendar_events",
            description="List upcoming Google Calendar events for the next N days.",
            category="calendar",
            parameters={
                "type": "object",
                "properties": {"days": {"type": "integer"}},
            },
            handler=self.calendar.list_events,
        ))
        self.registry.register(ToolSpec(
            name="create_calendar_event",
            description="Create a calendar event. Requires confirmation.",
            category="calendar",
            risk_level="medium",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "start_time": {"type": "string"},
                    "duration_minutes": {"type": "integer"},
                    "location": {"type": "string"},
                },
                "required": ["title", "start_time"],
            },
            handler=self.calendar.create_event,
        ))

    def _save_preference_tool(self, key: str, value: str) -> Dict[str, Any]:
        self.memory.set_preference(key, value)
        return {"status": "ok", "key": key, "value": value, "message": f"Remembered '{key}' = '{value}'."}

    def _get_memory_tool(self) -> Dict[str, Any]:
        prefs = self.memory.get_all_preferences()
        apps = self.memory.get_frequent_apps(5)
        return {
            "status": "ok",
            "preferences": prefs,
            "frequent_apps": apps,
            "message": f"Loaded {len(prefs)} preference(s) and {len(apps)} frequently used app(s).",
        }

    # ─── Public Agent Interface ───────────────────────────────────
    async def handle_message(self, user_text: str, conversation_id: str | None = None) -> Dict[str, Any]:
        cid = self.memory.ensure_conversation(conversation_id, title=user_text[:48] or "New Session")
        existing = self.memory.get_messages(cid, limit=12)
        if not existing:
            self.memory.update_conversation_title(cid, user_text[:48])

        self.memory.add_message(cid, "user", user_text)

        # Security guardrail: reject explicit arbitrary shell execution attempts
        unsafe_reason = self.policy.check_unsafe_command_intent(user_text)
        if unsafe_reason:
            assistant_msg = self.memory.add_message(
                cid,
                "assistant",
                f"**Blocked by Security Policy:** {unsafe_reason}",
                metadata={"provider": "security_gate", "steps": [], "confirmations": []},
            )
            self.memory.log_task(
                conversation_id=cid,
                tool_name="security_gate",
                arguments={"input": user_text[:120]},
                permission_level="deny",
                status="blocked",
                result_summary=unsafe_reason,
            )
            return {
                "conversation_id": cid,
                "message": assistant_msg,
                "steps": [],
                "confirmations": [],
                "provider": "security_gate",
                "model": "policy",
            }

        # Build LLM context including preferences
        prefs = self.memory.get_all_preferences()
        pref_text = json.dumps(prefs, indent=0) if prefs else "None saved yet."
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": f"{SYSTEM_PROMPT}\n\nUser preferences: {pref_text}"},
        ]
        for m in existing[-8:]:
            if m["role"] in {"user", "assistant"}:
                messages.append({"role": m["role"], "content": m["content"]})
        messages.append({"role": "user", "content": user_text})

        plan_resp = await self.router.route_and_chat(
            user_text=user_text,
            messages=messages,
            tools=self.registry.to_llm_schemas(),
        )

        steps: List[Dict[str, Any]] = []
        pending_confirmations: List[Dict[str, Any]] = []

        for tc in plan_resp.tool_calls:
            result = self.registry.execute(tc.name, tc.arguments, conversation_id=cid)
            steps.append(
                {
                    "tool": tc.name,
                    "arguments": tc.arguments,
                    "status": result.get("status", "ok"),
                    "result": result,
                }
            )
            if result.get("status") == "awaiting_confirmation" and result.get("confirmation"):
                pending_confirmations.append(result["confirmation"])

        # Synthesize crisp final answer
        if not steps:
            final_text = plan_resp.content
        elif plan_resp.provider in {"openai", "ollama"} and not pending_confirmations:
            # Feed tool results back to the LLM for a natural summary
            synth_messages = list(messages)
            synth_messages.append(
                {
                    "role": "assistant",
                    "content": plan_resp.content or "Executing planned tools.",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                        }
                        for tc in plan_resp.tool_calls
                    ],
                }
            )
            for tc, step in zip(plan_resp.tool_calls, steps):
                synth_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": json.dumps(step["result"])[:2500],
                    }
                )
            synth = await self.router.route_and_chat(
                user_text=user_text,
                messages=synth_messages,
                tools=[],
                is_final_synthesis=True,
            )
            final_text = synth.content if synth.provider in {"openai", "ollama"} and synth.content else self._format_steps_summary(plan_resp.content, steps)
        else:
            final_text = self._format_steps_summary(plan_resp.content, steps)

        assistant_msg = self.memory.add_message(
            cid,
            "assistant",
            final_text,
            metadata={
                "provider": plan_resp.provider,
                "model": plan_resp.model,
                "reasoning": plan_resp.reasoning,
                "steps": steps,
                "confirmations": pending_confirmations,
            },
        )
        return {
            "conversation_id": cid,
            "message": assistant_msg,
            "steps": steps,
            "confirmations": pending_confirmations,
            "provider": plan_resp.provider,
            "model": plan_resp.model,
        }

    def execute_workflow(self, workflow_id: str, conversation_id: str | None = None) -> Dict[str, Any]:
        wf = self.memory.get_workflow(workflow_id)
        if not wf:
            return {"status": "error", "error": "Workflow not found."}
        cid = self.memory.ensure_conversation(conversation_id, title=f"Workflow: {wf['name']}")
        steps = []
        pending = []
        for s in wf.get("steps", []):
            res = self.registry.execute(s["tool"], s.get("args", {}), conversation_id=cid)
            steps.append({"tool": s["tool"], "arguments": s.get("args", {}), "status": res.get("status", "ok"), "result": res})
            if res.get("status") == "awaiting_confirmation" and res.get("confirmation"):
                pending.append(res["confirmation"])
        summary = self._format_steps_summary(f"Executed workflow **{wf['name']}**:", steps)
        msg = self.memory.add_message(
            cid,
            "assistant",
            summary,
            metadata={"provider": "workflow", "steps": steps, "confirmations": pending},
        )
        return {"conversation_id": cid, "workflow": wf, "steps": steps, "confirmations": pending, "message": msg}

    def decide_confirmation(self, confirmation_id: str, approved: bool) -> Dict[str, Any]:
        rec = self.confirmations.get(confirmation_id)
        if not rec:
            return {"status": "error", "error": "Confirmation not found."}
        if rec["status"] != "pending":
            return {"status": "error", "error": f"Confirmation is already '{rec['status']}'."}

        if not approved:
            self.confirmations.mark_decided(confirmation_id, "rejected", {"message": "Rejected by user."})
            self.memory.log_task(
                conversation_id=rec["conversation_id"],
                tool_name=rec["tool_name"],
                arguments=rec["arguments"],
                permission_level="confirm",
                status="rejected",
                result_summary="Rejected by user.",
            )
            self.memory.add_message(
                rec["conversation_id"],
                "assistant",
                f"Action cancelled: **{rec['summary']}**.",
                metadata={"provider": "security_gate"},
            )
            return {"status": "rejected", "confirmation_id": confirmation_id}

        result = self.registry.execute(
            rec["tool_name"],
            rec["arguments"],
            conversation_id=rec["conversation_id"],
            bypass_confirmation=True,
        )
        new_status = "approved" if result.get("status") not in {"error", "blocked"} else "failed"
        self.confirmations.mark_decided(confirmation_id, new_status, result)
        note = result.get("message") or result.get("error") or json.dumps(result)
        self.memory.add_message(
            rec["conversation_id"],
            "assistant",
            f"Approved action result (**{rec['tool_name']}**): {note}",
            metadata={"provider": "security_gate", "steps": [{"tool": rec["tool_name"], "status": result.get("status"), "result": result}]},
        )
        return {"status": new_status, "confirmation_id": confirmation_id, "result": result}

    @staticmethod
    def _format_steps_summary(intro: str, steps: List[Dict[str, Any]]) -> str:
        lines: List[str] = []
        if intro:
            lines.append(intro)
        for step in steps:
            tool = step["tool"]
            res = step["result"]
            st = step["status"]
            if st == "awaiting_confirmation":
                lines.append(f"- **Approval needed:** {res.get('message', tool)}")
            elif st in {"error", "blocked"}:
                lines.append(f"- **{tool} ({st}):** {res.get('error', 'Action could not complete.')}")
            elif st == "not_configured":
                lines.append(f"- **{tool} (setup needed):** {res.get('error') or res.get('message')}")
            elif tool == "summarize_emails":
                lines.append(f"\n**Email Briefing** ({res.get('source', 'demo')}):")
                for mail in res.get("emails", [])[:6]:
                    badge = mail["priority"].upper()
                    dl = f" | Deadlines: {', '.join(mail['deadlines'])}" if mail.get("deadlines") else ""
                    lines.append(f"- `[{badge}]` **{mail['subject']}** — {mail['summary']}{dl}")
            elif tool == "list_calendar_events":
                lines.append(f"\n**Schedule** ({res.get('source', 'demo')}):")
                events = res.get("events", [])
                if not events:
                    lines.append("- No upcoming events found.")
                for ev in events[:6]:
                    lines.append(f"- **{ev['title']}** — {ev.get('start', '')} ({ev.get('location', '')})")
            elif tool == "search_files":
                matches = res.get("matches", [])
                if matches:
                    lines.append(f"\n**Matching Files ({len(matches)}):**")
                    for m in matches[:8]:
                        lines.append(f"- `{m['name']}` ({m['path']})")
                else:
                    lines.append(f"- {res.get('message')}")
            elif tool == "list_files":
                items = res.get("items", [])
                lines.append(f"\n**Workspace Files ({len(items)}):**")
                for item in items[:10]:
                    icon = "[DIR]" if item["is_dir"] else "[FILE]"
                    lines.append(f"- {icon} `{item['name']}`")
            elif tool == "get_memory":
                prefs = res.get("preferences", {})
                if prefs:
                    lines.append("\n**Remembered Preferences:**")
                    for k, v in prefs.items():
                        lines.append(f"- `{k}`: {v}")
                else:
                    lines.append("- No user preferences saved yet.")
            else:
                lines.append(f"- **{tool}:** {res.get('message', 'Done.')}")
        return "\n".join(lines).strip()
