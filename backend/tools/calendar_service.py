"""Google Calendar integration with daily schedule summaries and event creation.

Falls back cleanly to clearly-labeled demo data when Google OAuth is not yet
configured and `enable_demo_data=True`.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from backend.config import Settings


def _demo_events(days: int = 1) -> List[Dict[str, Any]]:
    now = datetime.now().astimezone()
    events = [
        {
            "id": "cal-1",
            "title": "DBMS Lecture & Lab Check-in",
            "start": now.replace(hour=10, minute=0, second=0, microsecond=0).isoformat(),
            "end": now.replace(hour=11, minute=0, second=0, microsecond=0).isoformat(),
            "location": "Room 304",
            "reminder_minutes": 15,
        },
        {
            "id": "cal-2",
            "title": "Project Architecture Review – JARVIS",
            "start": now.replace(hour=14, minute=30, second=0, microsecond=0).isoformat(),
            "end": now.replace(hour=15, minute=15, second=0, microsecond=0).isoformat(),
            "location": "Google Meet",
            "reminder_minutes": 10,
        },
        {
            "id": "cal-3",
            "title": "ML Intern Technical Interview",
            "start": (now + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0).isoformat(),
            "end": (now + timedelta(days=1)).replace(hour=15, minute=45, second=0, microsecond=0).isoformat(),
            "location": "Google Meet",
            "reminder_minutes": 30,
        },
    ]
    cutoff = now + timedelta(days=max(1, days))
    return [e for e in events if datetime.fromisoformat(e["start"]) <= cutoff]


class CalendarService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._local_events: List[Dict[str, Any]] = []

    def integration_status(self) -> Dict[str, Any]:
        has_libs = False
        try:
            import googleapiclient  # type: ignore  # noqa: F401
            has_libs = True
        except Exception:
            pass
        token_exist = self.settings.google_token_path.exists()
        mode = "calendar_live" if (has_libs and token_exist) else ("demo" if self.settings.enable_demo_data else "not_configured")
        return {
            "google_libs_installed": has_libs,
            "oauth_authenticated": has_libs and token_exist,
            "mode": mode,
        }

    def list_events(self, days: int = 1) -> Dict[str, Any]:
        status = self.integration_status()
        if status["mode"] == "calendar_live":
            try:
                from google.oauth2.credentials import Credentials  # type: ignore
                from googleapiclient.discovery import build  # type: ignore

                creds = Credentials.from_authorized_user_file(
                    str(self.settings.google_token_path),
                    ["https://www.googleapis.com/auth/calendar.events"],
                )
                service = build("calendar", "v3", credentials=creds)
                now = datetime.now(timezone.utc)
                end = now + timedelta(days=max(1, days))
                res = service.events().list(
                    calendarId="primary",
                    timeMin=now.isoformat(),
                    timeMax=end.isoformat(),
                    singleEvents=True,
                    orderBy="startTime",
                ).execute()
                events = [
                    {
                        "id": ev.get("id"),
                        "title": ev.get("summary", "(Untitled)"),
                        "start": ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date"),
                        "end": ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date"),
                        "location": ev.get("location", ""),
                    }
                    for ev in res.get("items", [])
                ]
                return {
                    "status": "ok",
                    "source": "calendar_live",
                    "is_demo": False,
                    "events": events,
                    "count": len(events),
                    "message": f"Found {len(events)} upcoming calendar event(s).",
                }
            except Exception as exc:
                return {"status": "error", "error": f"Calendar API error: {exc}", "events": []}

        if self.settings.enable_demo_data:
            events = _demo_events(days) + self._local_events
            return {
                "status": "ok",
                "source": "demo",
                "is_demo": True,
                "events": events,
                "count": len(events),
                "message": f"Retrieved {len(events)} schedule event(s) (DEMO DATA).",
            }

        return {
            "status": "not_configured",
            "source": "not_configured",
            "events": [],
            "message": "Google Calendar OAuth is not configured.",
        }

    def create_event(self, title: str, start_time: str, duration_minutes: int = 30, location: str = "") -> Dict[str, Any]:
        status = self.integration_status()
        if status["mode"] == "calendar_live":
            return {
                "status": "not_configured",
                "error": "Live event creation requires an ISO-8601 datetime and verified OAuth write scope.",
            }
        ev = {
            "id": f"local-{len(self._local_events) + 1}",
            "title": title,
            "start": start_time,
            "duration_minutes": duration_minutes,
            "location": location or "TBD",
            "source": "local_demo",
        }
        self._local_events.append(ev)
        return {"status": "ok", "event": ev, "message": f"Added event '{title}' locally (connect Google Calendar OAuth to sync)."}
