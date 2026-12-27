# JARVIS – Intelligent Personal Desktop Assistant

A local-first, security-conscious **Personal AI Desktop Agent** for Windows built with **FastAPI**, **React (Vite)**, **SQLite**, and a **hybrid local/cloud LLM router** (Ollama + OpenAI + built-in Offline Planner).

## Key Features

- **AI Command Center (`ChatView`)** – Natural language & voice interaction (Browser Web Speech API STT with live interim transcript, mic permission pre-check & clear diagnostics + TTS), multi-step tool execution traces, persistent conversation history, and inline **Approve / Reject confirmation cards**.
- **Hybrid AI Router** – `auto` mode prefers local **Ollama**, falls back to **OpenAI API**, and seamlessly uses the built-in **Offline Rule Planner** when no API key or local server is active (zero setup needed to start testing!).
- **Windows Desktop Automation** – Automatic Desktop & Start Menu app discovery (`app_discovery.py`, fuzzy launch matching, search & **Rescan PC Apps** button) plus built-in allowlisted apps (`shell=False` / `os.startfile`), Win32 window enumeration & focusing, and optional `pyautogui`/`pywinauto` typing, hotkeys, and mouse control.
- **Smart Email & Calendar Intelligence** – Gmail & Google Calendar OAuth adapters with priority categorization (`HIGH`/`MEDIUM`/`NORMAL`/`LOW`), deadline & action-item extraction, meeting detection, reply draft composer, and clearly-labeled **DEMO DATA** mode until OAuth is configured.
- **Sandboxed File Management** – Search, browse, create folders/documents, PDF preview (with `pypdf`), and categorized file organization strictly restricted to approved directories.
- **Memory, Workflows & Scheduler** – SQLite-backed preferences, frequent app stats, multi-step workflow runner (`Prepare My Day`, `Start Coding Session`, `Preview Workspace Cleanup`), background recurring tasks, and full permission audit log.

## Security Model

- **No arbitrary terminal command execution** – There is no shell/eval tool exposed to the LLM, and unsafe shell intent is blocked at the security gate.
- **Safe app access** – Launches built-in and discovered Desktop/Start Menu apps safely via `shell=False` / `os.startfile` while strictly blocking restricted shell/admin tools (`cmd`, `powershell`, `anaconda prompt`, `regedit`, `diskpart`, `administrative tools`, etc.).
- **Path sandboxing** – Every file operation resolves symlinks/`..` and enforces containment inside `approved_dirs`.
- **Human-in-the-loop confirmations** – Sending emails, deleting/moving/renaming files, organizing folders, closing apps, desktop input, form filling, and calendar event creation require explicit approval.
- **Secret masking** – API keys are never returned raw to the frontend and use the OS keyring when `keyring` is installed.

## Project Structure

```
Desktop Agent/
├── backend/
│   ├── main.py              # FastAPI API server + SPA static serving
│   ├── config.py            # .env loader, approved apps & dirs, defaults
│   ├── agent/orchestrator.py# Core agent loop, planning & tool execution
│   ├── llm/                 # OpenAI, Ollama, Hybrid Router & Offline Planner
│   ├── security/            # Permission policy, path sandbox, confirmations, secrets
│   ├── memory/store.py      # SQLite persistent memory & audit log
│   ├── tools/               # Desktop, app discovery, files, browser, email, calendar, system info
│   ├── voice/service.py     # Optional Whisper / Edge-TTS / pyttsx3 adapters
│   └── automation/          # Background recurring task scheduler
├── frontend/                # React + Vite dark command-center UI
├── tests/                   # Unit & end-to-end tests
├── .env.example             # Configuration template
├── requirements.txt         # Core Python dependencies
├── requirements-optional.txt# Optional hardware / Google OAuth / Playwright deps
└── start.bat                # Windows launcher script
```

## Quick Start

### 1. Start the Backend

```powershell
copy .env.example .env
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Run the React Frontend (Dev)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173`. Or build once for single-server mode:

```powershell
cd frontend
npm.cmd run build
```

Then just run `start.bat` and open `http://127.0.0.1:8000`!

### 3. Run Tests

```powershell
python -m unittest discover -s tests -v
```

### 4. Optional Integrations (`requirements-optional.txt`)

- **Local LLM**: Install [Ollama](https://ollama.com/) and run `ollama pull llama3.1:8b`.
- **Cloud LLM**: Set `OPENAI_API_KEY` in `.env` or Settings.
- **Desktop Input**: `pip install pyautogui pywinauto`
- **Browser Automation**: `pip install playwright` then `playwright install chromium`
- **PDF Summarization**: `pip install pypdf`
- **Local Voice**: `pip install openai-whisper edge-tts pyttsx3`
- **Gmail & Calendar**: `pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib`, place your Google OAuth desktop `credentials.json` in the project root, and complete OAuth consent to generate `token.json`.

## Development Phases Status

| Phase | Scope | Status |
|---|---|---|
| Phase 1 | Core AI Agent, NLU, Tool Selection, Hybrid LLM Router | Implemented |
| Phase 2 | Desktop Automation (allowlist launch/close, Win32 windows, optional input) | Implemented |
| Phase 3 | Voice Assistant (Browser STT/TTS ready, optional Whisper/pyttsx3 hooks) | Implemented |
| Phase 4 | Smart Email Assistant (priority, deadlines, drafts, Gmail OAuth + Demo mode) | Implemented |
| Phase 5 | Browser Automation (URL/search + optional Playwright extraction/forms) | Implemented |
| Phase 6 | Intelligent File Management (sandboxed search, create, organize, PDF hook) | Implemented |
| Phase 7 | Persistent SQLite Memory, Multi-step Planning & Audit Log | Implemented |
| Phase 8 | Calendar, Multi-step Workflows & Background Scheduler | Implemented |
