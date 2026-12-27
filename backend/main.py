"""FastAPI server for JARVIS – Intelligent Personal Desktop Assistant."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.agent.orchestrator import JarvisOrchestrator
from backend.automation.scheduler import TaskScheduler
from backend.config import ROOT_DIR, settings
from backend.security.secrets import is_keyring_available, mask_secret, set_secret


orchestrator = JarvisOrchestrator(settings)
scheduler = TaskScheduler(
    orchestrator.memory,
    runner=lambda cmd, cid: orchestrator.handle_message(cmd, conversation_id=cid),
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler.start()
    yield
    await scheduler.stop()


app = FastAPI(
    title="JARVIS – Intelligent Personal Desktop Assistant",
    version=settings.version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Request Models ───────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None


class ConfirmationDecision(BaseModel):
    approved: bool


class PreferenceBody(BaseModel):
    key: str = Field(..., min_length=1, max_length=100)
    value: Any


class ApprovedDirBody(BaseModel):
    path: str = Field(..., min_length=1)


class LLMSettingsBody(BaseModel):
    mode: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    confirm_desktop_input: Optional[bool] = None
    allow_discovered_apps: Optional[bool] = None
    enable_demo_data: Optional[bool] = None


class DraftBody(BaseModel):
    to: str
    subject: str
    body: str


class WorkflowBody(BaseModel):
    name: str
    description: str = ""
    steps: List[Dict[str, Any]]


class ScheduledTaskBody(BaseModel):
    name: str
    command: str
    interval_minutes: int = Field(60, ge=1, le=10080)


class FileCreateBody(BaseModel):
    filename: str
    content: str = ""


class FolderCreateBody(BaseModel):
    folder_path: str


# ─── Health & Status ──────────────────────────────────────────────
@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {"status": "ok", "app": settings.app_name, "version": settings.version}


@app.get("/api/status")
async def system_status() -> Dict[str, Any]:
    return {
        "llm": await orchestrator.router.status(),
        "desktop": orchestrator.desktop.capabilities(),
        "browser": {"playwright_installed": orchestrator.browser.playwright_available()},
        "email": orchestrator.email.integration_status(),
        "calendar": orchestrator.calendar.integration_status(),
        "voice": orchestrator.voice.status(),
        "security": {
            "approved_dirs": [str(p) for p in orchestrator.policy.get_approved_dirs()],
            "approved_app_count": len(settings.approved_apps) + orchestrator.desktop.discovered_count(),
            "discovered_app_count": orchestrator.desktop.discovered_count(),
            "allow_discovered_apps": settings.allow_discovered_apps,
            "restricted_apps": settings.restricted_apps,
            "confirm_desktop_input": settings.confirm_desktop_input,
            "keyring_available": is_keyring_available(),
            "openai_key_masked": mask_secret(settings.openai_api_key),
            "enable_demo_data": settings.enable_demo_data,
        },
        "pending_confirmations": len(orchestrator.confirmations.list_pending()),
    }


# ─── Chat & Conversations ─────────────────────────────────────────
@app.post("/api/chat")
async def chat(body: ChatRequest) -> Dict[str, Any]:
    return await orchestrator.handle_message(body.message, body.conversation_id)


@app.get("/api/conversations")
def list_conversations() -> Dict[str, Any]:
    return {"conversations": orchestrator.memory.list_conversations()}


@app.get("/api/conversations/{conversation_id}/messages")
def get_conversation_messages(conversation_id: str) -> Dict[str, Any]:
    return {
        "conversation_id": conversation_id,
        "messages": orchestrator.memory.get_messages(conversation_id, limit=100),
    }


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: str) -> Dict[str, Any]:
    deleted = orchestrator.memory.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"status": "ok"}


# ─── Confirmations (Human-in-the-Loop) ────────────────────────────
@app.get("/api/confirmations")
def list_confirmations(conversation_id: Optional[str] = None) -> Dict[str, Any]:
    return {"confirmations": orchestrator.confirmations.list_pending(conversation_id)}


@app.post("/api/confirmations/{confirmation_id}/decide")
def decide_confirmation(confirmation_id: str, body: ConfirmationDecision) -> Dict[str, Any]:
    res = orchestrator.decide_confirmation(confirmation_id, body.approved)
    if res.get("status") == "error":
        raise HTTPException(status_code=400, detail=res.get("error", "Failed"))
    return res


# ─── Tools & Desktop ──────────────────────────────────────────────
@app.get("/api/tools")
def list_tools() -> Dict[str, Any]:
    return {"tools": orchestrator.registry.list_tools()}


@app.get("/api/apps")
def list_apps() -> Dict[str, Any]:
    return orchestrator.desktop.list_approved_apps()


@app.post("/api/apps/rescan")
def rescan_apps() -> Dict[str, Any]:
    result = orchestrator.desktop.rescan_apps()
    return {**result, **orchestrator.desktop.list_approved_apps()}


@app.post("/api/apps/{app_key}/open")
def open_app(app_key: str) -> Dict[str, Any]:
    cid = orchestrator.memory.ensure_conversation(title="Quick Actions")
    return orchestrator.registry.execute("open_app", {"app_name": app_key}, conversation_id=cid)


@app.get("/api/windows")
def list_windows() -> Dict[str, Any]:
    return orchestrator.desktop.list_open_windows()


# ─── Email & Calendar ─────────────────────────────────────────────
@app.get("/api/emails")
def get_emails(limit: int = Query(10, ge=1, le=50)) -> Dict[str, Any]:
    return orchestrator.email.list_and_analyze_emails(limit=limit)


@app.get("/api/emails/drafts")
def get_drafts() -> Dict[str, Any]:
    return {"drafts": orchestrator.email.list_drafts()}


@app.post("/api/emails/drafts")
def create_draft(body: DraftBody) -> Dict[str, Any]:
    return orchestrator.email.create_draft(body.to, body.subject, body.body)


@app.post("/api/emails/send")
def request_send_email(body: DraftBody) -> Dict[str, Any]:
    # Always routed through confirmation gate!
    cid = orchestrator.memory.ensure_conversation(title="Email Actions")
    return orchestrator.registry.execute(
        "send_email",
        {"to": body.to, "subject": body.subject, "body": body.body},
        conversation_id=cid,
    )


@app.get("/api/calendar")
def get_calendar(days: int = Query(7, ge=1, le=30)) -> Dict[str, Any]:
    return orchestrator.calendar.list_events(days=days)


# ─── Files (Sandboxed) ────────────────────────────────────────────
@app.get("/api/files")
def list_files(directory: Optional[str] = None) -> Dict[str, Any]:
    try:
        return orchestrator.files.list_files(directory)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@app.get("/api/files/search")
def search_files(q: str = Query(..., min_length=1)) -> Dict[str, Any]:
    return orchestrator.files.search_files(q)


@app.post("/api/files/document")
def create_document(body: FileCreateBody) -> Dict[str, Any]:
    try:
        return orchestrator.files.create_document(body.filename, body.content)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@app.post("/api/files/folder")
def create_folder(body: FolderCreateBody) -> Dict[str, Any]:
    try:
        return orchestrator.files.create_folder(body.folder_path)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@app.get("/api/files/organize-preview")
def organize_preview(directory: Optional[str] = None) -> Dict[str, Any]:
    try:
        return orchestrator.files.organize_downloads(directory, dry_run=True)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@app.post("/api/files/organize")
def organize_request(directory: Optional[str] = None) -> Dict[str, Any]:
    cid = orchestrator.memory.ensure_conversation(title="File Organization")
    args = {"dry_run": False}
    if directory:
        args["directory"] = directory
    return orchestrator.registry.execute("organize_downloads", args, conversation_id=cid)


# ─── Memory & History ─────────────────────────────────────────────
@app.get("/api/memory")
def get_memory() -> Dict[str, Any]:
    return {
        "preferences": orchestrator.memory.get_all_preferences(),
        "frequent_apps": orchestrator.memory.get_frequent_apps(10),
        "task_history": orchestrator.memory.get_task_history(100),
    }


@app.post("/api/memory/preferences")
def set_preference(body: PreferenceBody) -> Dict[str, Any]:
    orchestrator.memory.set_preference(body.key, body.value)
    return {"status": "ok", "key": body.key, "value": body.value}


@app.delete("/api/memory/preferences/{key}")
def delete_preference(key: str) -> Dict[str, Any]:
    orchestrator.memory.delete_preference(key)
    return {"status": "ok"}


# ─── Workflows & Scheduled Tasks ──────────────────────────────────
@app.get("/api/workflows")
def list_workflows() -> Dict[str, Any]:
    return {"workflows": orchestrator.memory.list_workflows()}


@app.post("/api/workflows")
def create_workflow(body: WorkflowBody) -> Dict[str, Any]:
    wf = orchestrator.memory.create_workflow(body.name, body.description, body.steps)
    return {"status": "ok", "workflow": wf}


@app.post("/api/workflows/{workflow_id}/run")
def run_workflow(workflow_id: str) -> Dict[str, Any]:
    res = orchestrator.execute_workflow(workflow_id)
    if res.get("status") == "error":
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.delete("/api/workflows/{workflow_id}")
def delete_workflow(workflow_id: str) -> Dict[str, Any]:
    orchestrator.memory.delete_workflow(workflow_id)
    return {"status": "ok"}


@app.get("/api/schedules")
def list_schedules() -> Dict[str, Any]:
    return {"tasks": orchestrator.memory.list_scheduled_tasks()}


@app.post("/api/schedules")
def create_schedule(body: ScheduledTaskBody) -> Dict[str, Any]:
    nxt = (datetime.now(timezone.utc) + timedelta(minutes=body.interval_minutes)).isoformat()
    task = orchestrator.memory.create_scheduled_task(body.name, body.command, body.interval_minutes, nxt)
    return {"status": "ok", "task": task}


@app.post("/api/schedules/{task_id}/toggle")
def toggle_schedule(task_id: str, enabled: bool = Query(...)) -> Dict[str, Any]:
    orchestrator.memory.update_scheduled_task(task_id, enabled=enabled)
    return {"status": "ok"}


@app.delete("/api/schedules/{task_id}")
def delete_schedule(task_id: str) -> Dict[str, Any]:
    orchestrator.memory.delete_scheduled_task(task_id)
    return {"status": "ok"}


# ─── Settings ─────────────────────────────────────────────────────
@app.post("/api/settings/llm")
async def update_llm_settings(body: LLMSettingsBody) -> Dict[str, Any]:
    if body.mode in {"auto", "openai", "ollama", "offline"}:
        settings.llm_mode = body.mode
        orchestrator.router.mode = body.mode
        orchestrator.memory.set_preference("llm_mode", body.mode)
    if body.openai_api_key is not None and body.openai_api_key.strip():
        settings.openai_api_key = body.openai_api_key.strip()
        storage = set_secret("OPENAI_API_KEY", settings.openai_api_key)
    else:
        storage = None
    if body.openai_model:
        settings.openai_model = body.openai_model.strip()
    if body.ollama_base_url:
        settings.ollama_base_url = body.ollama_base_url.strip().rstrip("/")
    if body.ollama_model:
        settings.ollama_model = body.ollama_model.strip()
    if body.confirm_desktop_input is not None:
        settings.confirm_desktop_input = body.confirm_desktop_input
    if body.allow_discovered_apps is not None:
        settings.allow_discovered_apps = body.allow_discovered_apps
        orchestrator.memory.set_preference("allow_discovered_apps", body.allow_discovered_apps)
        orchestrator.desktop.rescan_apps()
    if body.enable_demo_data is not None:
        settings.enable_demo_data = body.enable_demo_data
    return {
        "status": "ok",
        "key_storage": storage,
        "llm": await orchestrator.router.status(),
    }


@app.post("/api/settings/approved-dirs")
def add_approved_dir(body: ApprovedDirBody) -> Dict[str, Any]:
    try:
        added = orchestrator.policy.add_approved_dir(body.path)
        extras = [str(p) for p in orchestrator.policy._extra_approved_dirs]
        orchestrator.memory.set_preference("approved_dirs", extras)
        return {"status": "ok", "approved_dirs": [str(p) for p in orchestrator.policy.get_approved_dirs()], "added": str(added)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/settings/approved-dirs")
def remove_approved_dir(path: str = Query(...)) -> Dict[str, Any]:
    orchestrator.policy.remove_approved_dir(path)
    extras = [str(p) for p in orchestrator.policy._extra_approved_dirs]
    orchestrator.memory.set_preference("approved_dirs", extras)
    return {"status": "ok", "approved_dirs": [str(p) for p in orchestrator.policy.get_approved_dirs()]}


# ─── Serve Built React Frontend (Production) ──────────────────────
DIST_DIR = ROOT_DIR / "frontend" / "dist"
if DIST_DIR.exists():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = (DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(DIST_DIR.resolve()):
            return FileResponse(str(candidate))
        return FileResponse(str(DIST_DIR / "index.html"))
