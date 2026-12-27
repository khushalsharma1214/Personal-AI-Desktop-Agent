"""Human-in-the-loop action confirmation store backed by SQLite memory."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from backend.memory.store import MemoryStore


class ConfirmationManager:
    def __init__(self, memory: MemoryStore, ttl_minutes: int = 15) -> None:
        self.memory = memory
        self.ttl_minutes = ttl_minutes

    def create(
        self,
        *,
        conversation_id: str,
        tool_name: str,
        arguments: Dict[str, Any],
        summary: str,
        risk_level: str = "medium",
    ) -> Dict[str, Any]:
        cid = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        expires = now + timedelta(minutes=self.ttl_minutes)
        record = {
            "id": cid,
            "conversation_id": conversation_id,
            "tool_name": tool_name,
            "arguments": arguments,
            "summary": summary,
            "risk_level": risk_level,
            "status": "pending",
            "created_at": now.isoformat(),
            "expires_at": expires.isoformat(),
        }
        self.memory.save_confirmation(record)
        return record

    def get(self, confirmation_id: str) -> Optional[Dict[str, Any]]:
        rec = self.memory.get_confirmation(confirmation_id)
        if not rec:
            return None
        if rec["status"] == "pending":
            expires = datetime.fromisoformat(rec["expires_at"])
            if datetime.now(timezone.utc) > expires:
                self.memory.update_confirmation_status(confirmation_id, "expired", "Confirmation expired.")
                rec["status"] = "expired"
        return rec

    def list_pending(self, conversation_id: Optional[str] = None) -> List[Dict[str, Any]]:
        rows = self.memory.list_confirmations(status="pending", conversation_id=conversation_id)
        active: List[Dict[str, Any]] = []
        now = datetime.now(timezone.utc)
        for rec in rows:
            expires = datetime.fromisoformat(rec["expires_at"])
            if now > expires:
                self.memory.update_confirmation_status(rec["id"], "expired", "Confirmation expired.")
            else:
                active.append(rec)
        return active

    def mark_decided(self, confirmation_id: str, status: str, result_json: Any = None) -> None:
        encoded = json.dumps(result_json) if not isinstance(result_json, str) else result_json
        self.memory.update_confirmation_status(confirmation_id, status, encoded)
