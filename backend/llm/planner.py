"""Offline deterministic NLU & multi-step task planner.

Ensures JARVIS is genuinely useful on day 1 with zero API keys or local GPU
required, and serves as a graceful fallback whenever cloud/local LLMs are
unreachable.
"""
from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List

from backend.llm.base import LLMResponse, ToolCall


def _call(name: str, **args: Any) -> ToolCall:
    return ToolCall(id=f"plan_{uuid.uuid4().hex[:8]}", name=name, arguments=args)


class OfflinePlanner:
    """Maps natural language requests to structured single- or multi-step tool plans."""

    APP_SYNONYMS = {
        "vs code": "vscode",
        "vscode": "vscode",
        "visual studio code": "vscode",
        "notepad": "notepad",
        "calculator": "calculator",
        "calc": "calculator",
        "chrome": "chrome",
        "google chrome": "chrome",
        "edge": "edge",
        "microsoft edge": "edge",
        "file explorer": "explorer",
        "explorer": "explorer",
        "paint": "paint",
        "task manager": "task_manager",
    }

    def plan(self, user_text: str) -> LLMResponse:
        text = user_text.strip()
        low = text.lower()
        calls: List[ToolCall] = []

        # ── Multi-step: "Prepare my day" / daily briefing ─────────
        if any(k in low for k in ["prepare my day", "daily briefing", "morning briefing", "plan my day", "what's on my plate"]):
            return LLMResponse(
                content="I'll prepare your daily briefing by checking important emails, reviewing today's calendar, and checking system status.",
                tool_calls=[
                    _call("summarize_emails", limit=10),
                    _call("list_calendar_events", days=1),
                    _call("get_system_status"),
                ],
                provider="offline",
                model="jarvis-rule-planner",
                reasoning="Multi-step daily briefing intent detected.",
            )

        # ── Multi-step: Open Chrome and search ────────────────────
        m_chrome_search = re.search(
            r"(?:open|launch)\s+(?:chrome|edge|browser)\s+(?:and\s+)?(?:search|google|look\s+up)(?:\s+for)?\s+(.+)",
            low,
        )
        if m_chrome_search:
            query = m_chrome_search.group(1).strip(" .?!")
            app_key = "edge" if "edge" in low else "chrome"
            return LLMResponse(
                content=f"Opening {app_key} and searching for '{query}'.",
                tool_calls=[
                    _call("open_app", app_name=app_key),
                    _call("web_search", query=query),
                ],
                provider="offline",
                model="jarvis-rule-planner",
                reasoning="Compound browser launch + web search intent.",
            )

        # ── Multi-step: Open VS Code and create a Python file ─────
        if ("vs code" in low or "vscode" in low) and ("new" in low and "file" in low):
            ext = ".py" if "python" in low else ".txt"
            filename = f"script_{uuid.uuid4().hex[:4]}{ext}"
            m_name = re.search(r"named\s+([a-zA-Z0-9_.-]+)", text, re.I)
            if m_name:
                filename = m_name.group(1)
            starter = '"""Created by JARVIS."""\n\n\ndef main() -> None:\n    print("Hello from JARVIS!")\n\n\nif __name__ == "__main__":\n    main()\n' if ext == ".py" else ""
            return LLMResponse(
                content=f"I'll create '{filename}' in your approved workspace and open VS Code.",
                tool_calls=[
                    _call("create_document", filename=filename, content=starter),
                    _call("open_app", app_name="vscode"),
                ],
                provider="offline",
                model="jarvis-rule-planner",
                reasoning="Compound coding workspace setup intent.",
            )

        # ── Email intents ─────────────────────────────────────────
        if any(k in low for k in ["send email", "send an email", "email to "]) and "draft" not in low:
            m_to = re.search(r"(?:to\s+)([^\s,;]+@[^\s,;]+)", text, re.I)
            recipient = m_to.group(1) if m_to else "recipient@example.com"
            return LLMResponse(
                content="Sending an email requires your explicit approval. Please review the confirmation card.",
                tool_calls=[
                    _call(
                        "send_email",
                        to=recipient,
                        subject="Message from JARVIS",
                        body=text,
                    )
                ],
                provider="offline",
                model="jarvis-rule-planner",
            )

        if any(k in low for k in ["draft email", "draft a reply", "reply draft", "draft reply", "write a draft"]):
            m_to = re.search(r"(?:to|for)\s+([^\s,;]+@[^\s,;]+)", text, re.I)
            recipient = m_to.group(1) if m_to else "recipient@example.com"
            return LLMResponse(
                content=f"I'll prepare a reply draft for {recipient}. Sending requires your confirmation.",
                tool_calls=[
                    _call(
                        "create_email_draft",
                        to=recipient,
                        subject="Re: Follow-up",
                        body=f"Hi,\n\nThank you for your email. Following up on your message regarding: {text}\n\nBest regards,",
                    )
                ],
                provider="offline",
                model="jarvis-rule-planner",
            )

        if any(k in low for k in ["check my email", "check email", "important email", "unread email", "inbox", "email summary", "summarize email", "emails"]):
            return LLMResponse(
                content="Checking your recent emails and organizing them by priority.",
                tool_calls=[_call("summarize_emails", limit=10)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        # ── Calendar intents ──────────────────────────────────────
        if any(k in low for k in ["calendar", "schedule", "meetings", "meeting today", "reminders", "events"]):
            if any(k in low for k in ["add ", "create ", "schedule a "]):
                return LLMResponse(
                    content="Creating a calendar event requires confirmation.",
                    tool_calls=[
                        _call(
                            "create_calendar_event",
                            title=text[:80],
                            start_time="tomorrow 10:00",
                            duration_minutes=30,
                        )
                    ],
                    provider="offline",
                    model="jarvis-rule-planner",
                )
            days = 7 if "week" in low else 1
            return LLMResponse(
                content=f"Retrieving your calendar events for the next {days} day(s).",
                tool_calls=[_call("list_calendar_events", days=days)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        # ── File management intents ───────────────────────────────
        if "organize" in low and ("download" in low or "folder" in low or "workspace" in low or "files" in low):
            return LLMResponse(
                content="Preparing to organize files in your approved directory. Moving files requires your approval.",
                tool_calls=[_call("organize_downloads", dry_run=False)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        m_mkdir = re.search(r"create\s+(?:a\s+)?folder\s+(?:called\s+|named\s+)?[\"']?([a-zA-Z0-9_\- /]+?)[\"']?$", text, re.I)
        if m_mkdir:
            folder_name = m_mkdir.group(1).strip()
            return LLMResponse(
                content=f"Creating folder '{folder_name}' inside your approved workspace.",
                tool_calls=[_call("create_folder", folder_path=folder_name)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        m_find = re.search(r"(?:find|search\s+for|locate)\s+(?:my\s+)?(?:latest\s+)?(?:file|document|assignment|pdf|notes)?\s*(.+)", low)
        if m_find and any(k in low for k in ["file", "document", "assignment", "pdf", "folder", "dbms", "notes", "resume"]):
            query = re.sub(r"\b(my|latest|the|please|files?|documents?)\b", "", m_find.group(1)).strip(" .?!")
            if not query:
                query = m_find.group(1).strip(" .?!")
            return LLMResponse(
                content=f"Searching approved directories for '{query}'.",
                tool_calls=[_call("search_files", query=query)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        if any(k in low for k in ["list files", "show files", "what files", "my documents", "workspace files"]):
            return LLMResponse(
                content="Listing files in your approved JARVIS workspace.",
                tool_calls=[_call("list_files")],
                provider="offline",
                model="jarvis-rule-planner",
            )

        m_del = re.search(r"(?:delete|remove)\s+(?:file\s+)?[\"']?([a-zA-Z0-9_.\-/]+?)[\"']?$", text, re.I)
        if m_del and ("." in m_del.group(1) or "file" in low):
            target = m_del.group(1).strip()
            return LLMResponse(
                content=f"Deleting '{target}' requires your confirmation.",
                tool_calls=[_call("delete_file", path=target)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        m_rename = re.search(r"rename\s+[\"']?([^\"'\s]+)[\"']?\s+to\s+[\"']?([^\"'\s]+)[\"']?", text, re.I)
        if m_rename:
            return LLMResponse(
                content="Renaming files requires your confirmation.",
                tool_calls=[_call("rename_file", source=m_rename.group(1), new_name=m_rename.group(2))],
                provider="offline",
                model="jarvis-rule-planner",
            )

        # ── Memory / preference intent ────────────────────────────
        m_pref = re.search(r"remember\s+(?:that\s+)?(?:my\s+)?(.+?)\s+is\s+(.+)", text, re.I)
        if m_pref:
            key = re.sub(r"[^a-z0-9_]+", "_", m_pref.group(1).strip().lower()).strip("_")
            val = m_pref.group(2).strip(" .")
            return LLMResponse(
                content=f"Got it — I'll remember that {key} is '{val}'.",
                tool_calls=[_call("save_preference", key=key, value=val)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        if any(k in low for k in ["what do you remember", "my preferences", "show memory"]):
            return LLMResponse(
                content="Here is what I currently remember about your preferences.",
                tool_calls=[_call("get_memory")],
                provider="offline",
                model="jarvis-rule-planner",
            )

        # ── Browser intents ───────────────────────────────────────
        m_url = re.search(r"(?:open|go\s+to|visit|navigate\s+to)\s+(https?://\S+|[a-z0-9-]+\.(?:com|org|net|io|dev|edu|in|gov)\S*)", text, re.I)
        if m_url:
            return LLMResponse(
                content=f"Opening {m_url.group(1)} in your browser.",
                tool_calls=[_call("open_url", url=m_url.group(1))],
                provider="offline",
                model="jarvis-rule-planner",
            )

        m_search = re.search(r"(?:search\s+(?:the\s+web\s+)?for|google|look\s+up)\s+(.+)", text, re.I)
        if m_search:
            query = m_search.group(1).strip(" .?!")
            return LLMResponse(
                content=f"Searching the web for '{query}'.",
                tool_calls=[_call("web_search", query=query)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        # ── Desktop automation intents ────────────────────────────
        m_close = re.search(r"close\s+(?:the\s+)?(.+)", low)
        if m_close:
            raw_app = m_close.group(1).strip(" .?!")
            app_key = self.APP_SYNONYMS.get(raw_app, raw_app)
            return LLMResponse(
                content=f"Closing '{app_key}' requires your approval.",
                tool_calls=[_call("close_app", app_name=app_key)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        m_open = re.search(r"(?:open|launch|start)\s+(?:the\s+)?(.+)", low)
        if m_open:
            raw_app = m_open.group(1).strip(" .?!")
            app_key = self.APP_SYNONYMS.get(raw_app, raw_app)
            return LLMResponse(
                content=f"Opening {raw_app}.",
                tool_calls=[_call("open_app", app_name=app_key)],
                provider="offline",
                model="jarvis-rule-planner",
            )

        m_type = re.search(r"type\s+[\"'](.+?)[\"']", text, re.I)
        if m_type:
            return LLMResponse(
                content="Typing into the active desktop window requires your confirmation.",
                tool_calls=[_call("type_text", text=m_type.group(1))],
                provider="offline",
                model="jarvis-rule-planner",
            )

        if any(k in low for k in ["open windows", "running windows", "active windows", "what windows"]):
            return LLMResponse(
                content="Listing currently visible desktop windows.",
                tool_calls=[_call("list_open_windows")],
                provider="offline",
                model="jarvis-rule-planner",
            )

        if any(k in low for k in ["system status", "time", "date", "what time", "what day", "who are you"]):
            return LLMResponse(
                content="Checking system status.",
                tool_calls=[_call("get_system_status")],
                provider="offline",
                model="jarvis-rule-planner",
            )

        if any(k in low for k in ["approved apps", "what apps", "which apps"]):
            return LLMResponse(
                content="Listing approved desktop applications.",
                tool_calls=[_call("list_approved_apps")],
                provider="offline",
                model="jarvis-rule-planner",
            )

        # Helpful conversational default
        return LLMResponse(
            content=(
                "I'm running in **Offline Planner mode** (connect OpenAI or Ollama in Settings for open-ended reasoning). "
                "Try commands like:\n"
                "- **\"Prepare my day\"** (multi-step email + calendar + status briefing)\n"
                "- **\"Open Notepad\"** or **\"Open VS Code and create a new Python file\"**\n"
                "- **\"Check my emails\"** or **\"Show my calendar\"**\n"
                "- **\"Find my DBMS assignment\"** or **\"List files\"**\n"
                "- **\"Open Chrome and search for machine learning internships\"**\n"
                "- **\"Remember that my favorite editor is VS Code\"**"
            ),
            tool_calls=calls,
            provider="offline",
            model="jarvis-rule-planner",
        )
