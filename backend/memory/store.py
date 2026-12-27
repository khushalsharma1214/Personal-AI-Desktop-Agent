"""Thread-safe SQLite memory store for conversations, preferences, history,
pending confirmations, app usage stats, workflows, and scheduled tasks.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()
        self._seed_default_workflows()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=15)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA foreign_keys=ON;")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS task_history (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT,
                    permission_level TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_summary TEXT,
                    duration_ms INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_usage (
                    app_key TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    launch_count INTEGER DEFAULT 0,
                    last_used_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS confirmations (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workflows (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scheduled_tasks (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    command TEXT NOT NULL,
                    interval_minutes INTEGER NOT NULL,
                    enabled INTEGER DEFAULT 1,
                    last_run_at TEXT,
                    next_run_at TEXT,
                    last_status TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_default_workflows(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM workflows").fetchone()[0]
            if count > 0:
                return
            defaults = [
                (
                    "wf-morning-brief",
                    "Prepare My Day",
                    "Checks important emails, lists today's calendar schedule, and gives a prioritized briefing.",
                    [
                        {"tool": "summarize_emails", "args": {"limit": 10}},
                        {"tool": "list_calendar_events", "args": {"days": 1}},
                        {"tool": "get_system_status", "args": {}},
                    ],
                ),
                (
                    "wf-coding-mode",
                    "Start Coding Session",
                    "Opens VS Code and summarizes files in your JARVIS workspace.",
                    [
                        {"tool": "open_app", "args": {"app_name": "vscode"}},
                        {"tool": "list_files", "args": {}},
                    ],
                ),
                (
                    "wf-workspace-cleanup",
                    "Preview Workspace Cleanup",
                    "Prepares a categorized organization plan for files in your workspace (asks confirmation before moving).",
                    [
                        {"tool": "list_files", "args": {}},
                        {"tool": "organize_downloads", "args": {"dry_run": False}},
                    ],
                ),
            ]
            now = _now_iso()
            for wf_id, name, desc, steps in defaults:
                conn.execute(
                    "INSERT INTO workflows (id, name, description, steps_json, created_at) VALUES (?, ?, ?, ?, ?)",
                    (wf_id, name, desc, json.dumps(steps), now),
                )

    # ─── Conversations & Messages ─────────────────────────────────
    def ensure_conversation(self, conversation_id: Optional[str] = None, title: str = "New Session") -> str:
        with self._connect() as conn:
            if conversation_id:
                row = conn.execute("SELECT id FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
                if row:
                    return conversation_id
            cid = conversation_id or str(uuid.uuid4())
            now = _now_iso()
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (cid, title, now, now),
            )
            return cid

    def list_conversations(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.id, c.title, c.created_at, c.updated_at,
                       (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
                FROM conversations c
                ORDER BY c.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def update_conversation_title(self, conversation_id: str, title: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title[:80], _now_iso(), conversation_id),
            )

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            return cur.rowcount > 0

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.ensure_conversation(conversation_id)
        mid = str(uuid.uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (id, conversation_id, role, content, metadata_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (mid, conversation_id, role, content, json.dumps(metadata or {}), now),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
        return {
            "id": mid,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "metadata": metadata or {},
            "created_at": now,
        }

    def get_messages(self, conversation_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, conversation_id, role, content, metadata_json, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (conversation_id, limit),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
                out.append(item)
            return out

    # ─── Preferences ──────────────────────────────────────────────
    def set_preference(self, key: str, value: Any) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO preferences (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), _now_iso()),
            )

    def get_preference(self, key: str, default: Any = None) -> Any:
        with self._connect() as conn:
            row = conn.execute("SELECT value_json FROM preferences WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            return json.loads(row["value_json"])

    def get_all_preferences(self) -> Dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM preferences ORDER BY key ASC").fetchall()
            return {r["key"]: json.loads(r["value_json"]) for r in rows}

    def delete_preference(self, key: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM preferences WHERE key = ?", (key,))
            return cur.rowcount > 0

    # ─── Task History & App Usage ─────────────────────────────────
    def log_task(
        self,
        *,
        conversation_id: Optional[str],
        tool_name: str,
        arguments: Dict[str, Any],
        permission_level: str,
        status: str,
        result_summary: str,
        duration_ms: int = 0,
    ) -> str:
        tid = str(uuid.uuid4())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO task_history
                (id, conversation_id, tool_name, arguments_json, permission_level, status, result_summary, duration_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    conversation_id,
                    tool_name,
                    json.dumps(arguments),
                    permission_level,
                    status,
                    result_summary[:1000],
                    duration_ms,
                    _now_iso(),
                ),
            )
        return tid

    def get_task_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, conversation_id, tool_name, arguments_json, permission_level, status,
                       result_summary, duration_ms, created_at
                FROM task_history
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["arguments"] = json.loads(item.pop("arguments_json") or "{}")
                out.append(item)
            return out

    def record_app_usage(self, app_key: str, display_name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_usage (app_key, display_name, launch_count, last_used_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(app_key) DO UPDATE SET
                    launch_count = launch_count + 1,
                    display_name = excluded.display_name,
                    last_used_at = excluded.last_used_at
                """,
                (app_key, display_name, _now_iso()),
            )

    def get_frequent_apps(self, limit: int = 10) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT app_key, display_name, launch_count, last_used_at FROM app_usage ORDER BY launch_count DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ─── Confirmations ────────────────────────────────────────────
    def save_confirmation(self, record: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO confirmations
                (id, conversation_id, tool_name, arguments_json, summary, risk_level, status, result_json, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["id"],
                    record["conversation_id"],
                    record["tool_name"],
                    json.dumps(record["arguments"]),
                    record["summary"],
                    record["risk_level"],
                    record["status"],
                    None,
                    record["created_at"],
                    record["expires_at"],
                ),
            )

    def get_confirmation(self, confirmation_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM confirmations WHERE id = ?", (confirmation_id,)).fetchone()
            if not row:
                return None
            return self._row_to_confirmation(row)

    def list_confirmations(
        self,
        status: Optional[str] = None,
        conversation_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if conversation_id:
            clauses.append("conversation_id = ?")
            params.append(conversation_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM confirmations {where} ORDER BY created_at DESC LIMIT ?",
                tuple(params),
            ).fetchall()
            return [self._row_to_confirmation(r) for r in rows]

    def update_confirmation_status(self, confirmation_id: str, status: str, result_json: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE confirmations SET status = ?, result_json = ? WHERE id = ?",
                (status, result_json, confirmation_id),
            )

    @staticmethod
    def _row_to_confirmation(row: sqlite3.Row) -> Dict[str, Any]:
        item = dict(row)
        item["arguments"] = json.loads(item.pop("arguments_json") or "{}")
        raw_res = item.pop("result_json", None)
        if raw_res:
            try:
                item["result"] = json.loads(raw_res)
            except Exception:
                item["result"] = raw_res
        else:
            item["result"] = None
        return item

    # ─── Workflows ────────────────────────────────────────────────
    def list_workflows(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM workflows ORDER BY created_at ASC").fetchall()
            out = []
            for r in rows:
                item = dict(r)
                item["steps"] = json.loads(item.pop("steps_json") or "[]")
                out.append(item)
            return out

    def create_workflow(self, name: str, description: str, steps: List[Dict[str, Any]]) -> Dict[str, Any]:
        wid = str(uuid.uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO workflows (id, name, description, steps_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (wid, name, description, json.dumps(steps), now),
            )
        return {"id": wid, "name": name, "description": description, "steps": steps, "created_at": now}

    def delete_workflow(self, workflow_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM workflows WHERE id = ?", (workflow_id,))
            return cur.rowcount > 0

    def get_workflow(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM workflows WHERE id = ?", (workflow_id,)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["steps"] = json.loads(item.pop("steps_json") or "[]")
            return item

    # ─── Scheduled Tasks ──────────────────────────────────────────
    def list_scheduled_tasks(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM scheduled_tasks ORDER BY created_at DESC").fetchall()
            return [dict(r) | {"enabled": bool(r["enabled"])} for r in rows]

    def create_scheduled_task(self, name: str, command: str, interval_minutes: int, next_run_at: str) -> Dict[str, Any]:
        tid = str(uuid.uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO scheduled_tasks (id, name, command, interval_minutes, enabled, next_run_at, created_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (tid, name, command, max(1, interval_minutes), next_run_at, now),
            )
        return {
            "id": tid,
            "name": name,
            "command": command,
            "interval_minutes": max(1, interval_minutes),
            "enabled": True,
            "last_run_at": None,
            "next_run_at": next_run_at,
            "last_status": None,
            "created_at": now,
        }

    def update_scheduled_task(
        self,
        task_id: str,
        *,
        enabled: Optional[bool] = None,
        last_run_at: Optional[str] = None,
        next_run_at: Optional[str] = None,
        last_status: Optional[str] = None,
    ) -> None:
        sets: List[str] = []
        params: List[Any] = []
        if enabled is not None:
            sets.append("enabled = ?")
            params.append(1 if enabled else 0)
        if last_run_at is not None:
            sets.append("last_run_at = ?")
            params.append(last_run_at)
        if next_run_at is not None:
            sets.append("next_run_at = ?")
            params.append(next_run_at)
        if last_status is not None:
            sets.append("last_status = ?")
            params.append(last_status)
        if not sets:
            return
        params.append(task_id)
        with self._connect() as conn:
            conn.execute(f"UPDATE scheduled_tasks SET {', '.join(sets)} WHERE id = ?", tuple(params))

    def delete_scheduled_task(self, task_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM scheduled_tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0
