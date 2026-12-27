"""Smart Email Assistant (Gmail API OAuth + priority categorization,
deadline/action-item extraction, summarization, and reply drafts).

When Google OAuth credentials (`credentials.json`) or the Google API client
libraries are not yet configured, it clearly reports `mode="demo"` (if
`enable_demo_data=True`) or `not_configured`, and never claims to have
sent a real email unless Gmail actually sends it.
"""
from __future__ import annotations

import base64
import re
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Dict, List

from backend.config import Settings


URGENT_KEYWORDS = {"urgent", "asap", "deadline", "due", "today", "tomorrow", "interview", "offer", "action required", "exam"}
MEETING_KEYWORDS = {"meeting", "invite", "invitation", "zoom", "google meet", "calendar", "call at", "sync"}
LOW_KEYWORDS = {"newsletter", "digest", "unsubscribe", "promotion", "sale", "offer %"}


def _categorize_email(subject: str, body: str) -> Dict[str, Any]:
    combined = f"{subject} {body}".lower()
    is_meeting = any(k in combined for k in MEETING_KEYWORDS)
    if any(k in combined for k in URGENT_KEYWORDS):
        priority = "high"
    elif is_meeting:
        priority = "medium"
    elif any(k in combined for k in LOW_KEYWORDS):
        priority = "low"
    else:
        priority = "normal"

    # Extract deadline hints
    deadlines = re.findall(
        r"\b(?:due|deadline|submit\s+by|before|by)\s+([A-Za-z0-9 ,:/-]{3,32})",
        f"{subject}. {body}",
        re.I,
    )
    deadlines = [d.strip(" .,;:") for d in deadlines[:3]]

    # Extract action items
    sentences = re.split(r"(?<=[.!?])\s+", body.strip())
    actions = [
        s.strip()
        for s in sentences
        if any(v in s.lower() for v in ["please ", "submit", "review", "confirm", "send ", "prepare", "rsvp"])
    ][:2]

    summary = sentences[0].strip() if sentences else body[:160]
    return {
        "priority": priority,
        "is_meeting": is_meeting,
        "deadlines": deadlines,
        "action_items": actions,
        "summary": summary[:220],
    }


def _demo_emails() -> List[Dict[str, Any]]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        {
            "id": "demo-1",
            "from": "Prof. Sharma <sharma@university.edu>",
            "subject": "Urgent: DBMS Assignment 4 Submission Deadline",
            "snippet": "Please submit your ER diagram and SQL normalization report by tomorrow 5:00 PM.",
            "body": "Hello students, please submit your DBMS Assignment 4 (ER diagram and SQL normalization report) due tomorrow at 5:00 PM via the portal. Late submissions will not be accepted.",
            "unread": True,
            "received_at": now,
        },
        {
            "id": "demo-2",
            "from": "Talent Team <recruiting@acme-ai.com>",
            "subject": "Interview Invitation: ML Intern Technical Round",
            "snippet": "We would like to invite you for a 45-minute technical interview on Google Meet.",
            "body": "Hi! We were impressed by your Personal AI Desktop Agent project. Please confirm your availability for a Google Meet interview tomorrow at 3:00 PM. Prepare to discuss LLM tool-calling and Python architecture.",
            "unread": True,
            "received_at": now,
        },
        {
            "id": "demo-3",
            "from": "Project Team <team@campuslabs.dev>",
            "subject": "Sprint Sync Meeting Notes",
            "snippet": "Summary of today's standup and action items for Friday's demo.",
            "body": "Great meeting today. Please review the updated API docs before Friday's demo and confirm the UI mockups are finalized.",
            "unread": True,
            "received_at": now,
        },
        {
            "id": "demo-4",
            "from": "Weekly AI Digest <digest@ainews.example>",
            "subject": "Newsletter: Top Open-Source Models This Week",
            "snippet": "A curated digest of new local LLM releases and benchmarks. Unsubscribe anytime.",
            "body": "Welcome to this week's newsletter digest featuring quantized local models and agent tooling updates. Unsubscribe anytime.",
            "unread": False,
            "received_at": now,
        },
    ]


class EmailService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._drafts: List[Dict[str, Any]] = []

    def integration_status(self) -> Dict[str, Any]:
        has_libs = False
        try:
            import googleapiclient  # type: ignore  # noqa: F401
            import google_auth_oauthlib  # type: ignore  # noqa: F401
            has_libs = True
        except Exception:
            pass
        creds_exist = self.settings.google_credentials_path.exists()
        token_exist = self.settings.google_token_path.exists()
        return {
            "google_libs_installed": has_libs,
            "credentials_file_present": creds_exist,
            "oauth_authenticated": token_exist and has_libs,
            "mode": "gmail_live" if (token_exist and has_libs) else ("demo" if self.settings.enable_demo_data else "not_configured"),
        }

    def _get_gmail_service(self):
        from google.oauth2.credentials import Credentials  # type: ignore
        from googleapiclient.discovery import build  # type: ignore

        scopes = [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.compose",
            "https://www.googleapis.com/auth/gmail.send",
        ]
        creds = Credentials.from_authorized_user_file(str(self.settings.google_token_path), scopes)
        return build("gmail", "v1", credentials=creds)

    def list_and_analyze_emails(self, limit: int = 10) -> Dict[str, Any]:
        status = self.integration_status()
        raw_emails: List[Dict[str, Any]] = []
        source = status["mode"]

        if status["mode"] == "gmail_live":
            try:
                service = self._get_gmail_service()
                results = service.users().messages().list(userId="me", maxResults=limit).execute()
                for ref in results.get("messages", []):
                    msg = service.users().messages().get(userId="me", id=ref["id"], format="full").execute()
                    headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
                    snippet = msg.get("snippet", "")
                    labels = msg.get("labelIds", [])
                    raw_emails.append(
                        {
                            "id": ref["id"],
                            "from": headers.get("from", "Unknown"),
                            "subject": headers.get("subject", "(No subject)"),
                            "snippet": snippet,
                            "body": snippet,
                            "unread": "UNREAD" in labels,
                            "received_at": headers.get("date", ""),
                        }
                    )
            except Exception as exc:
                return {
                    "status": "error",
                    "source": "gmail_live",
                    "error": f"Failed to fetch Gmail messages: {exc}",
                    "emails": [],
                }
        elif self.settings.enable_demo_data:
            raw_emails = _demo_emails()[:limit]
            source = "demo"
        else:
            return {
                "status": "not_configured",
                "source": "not_configured",
                "emails": [],
                "message": "Gmail OAuth is not configured. Place credentials.json in the project root and install Google API libraries.",
            }

        enriched = []
        priority_order = {"high": 0, "medium": 1, "normal": 2, "low": 3}
        for mail in raw_emails:
            analysis = _categorize_email(mail["subject"], mail.get("body", mail["snippet"]))
            enriched.append({**mail, **analysis})
        enriched.sort(key=lambda m: (priority_order.get(m["priority"], 2), not m["unread"]))

        high_count = sum(1 for m in enriched if m["priority"] == "high")
        unread_count = sum(1 for m in enriched if m["unread"])
        meetings = [m for m in enriched if m["is_meeting"]]
        deadlines = [d for m in enriched for d in m["deadlines"]]

        return {
            "status": "ok",
            "source": source,
            "is_demo": source == "demo",
            "total": len(enriched),
            "unread_count": unread_count,
            "high_priority_count": high_count,
            "meeting_count": len(meetings),
            "deadlines": deadlines,
            "emails": enriched,
            "message": (
                f"Analyzed {len(enriched)} email(s) ({unread_count} unread, {high_count} high priority"
                f"{', DEMO DATA' if source == 'demo' else ''})."
            ),
        }

    def create_draft(self, to: str, subject: str, body: str) -> Dict[str, Any]:
        status = self.integration_status()
        if status["mode"] == "gmail_live":
            service = self._get_gmail_service()
            msg = EmailMessage()
            msg.set_content(body)
            msg["To"] = to
            msg["Subject"] = subject
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
            draft = service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
            return {"status": "ok", "source": "gmail_live", "draft_id": draft.get("id"), "message": f"Created Gmail draft to {to}."}

        draft_rec = {
            "id": f"draft-{len(self._drafts) + 1}",
            "to": to,
            "subject": subject,
            "body": body,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source": "local_draft",
        }
        self._drafts.append(draft_rec)
        return {
            "status": "ok",
            "source": "local_draft",
            "draft": draft_rec,
            "message": f"Saved local email draft to {to} (connect Gmail OAuth to sync drafts).",
        }

    def list_drafts(self) -> List[Dict[str, Any]]:
        return list(reversed(self._drafts))

    def send_email(self, to: str, subject: str, body: str) -> Dict[str, Any]:
        status = self.integration_status()
        if status["mode"] != "gmail_live":
            return {
                "status": "not_configured",
                "error": "Gmail OAuth is not connected yet, so no real email was sent. Draft saved locally instead.",
                "draft": self.create_draft(to, subject, body).get("draft"),
            }
        service = self._get_gmail_service()
        msg = EmailMessage()
        msg.set_content(body)
        msg["To"] = to
        msg["Subject"] = subject
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
        return {"status": "ok", "source": "gmail_live", "message_id": sent.get("id"), "message": f"Email sent to {to}."}
