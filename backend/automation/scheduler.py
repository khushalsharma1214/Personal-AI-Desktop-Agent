"""Lightweight async background task scheduler for recurring JARVIS commands."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Optional

from backend.memory.store import MemoryStore


CommandRunner = Callable[[str, str], Awaitable[dict]]


class TaskScheduler:
    def __init__(self, memory: MemoryStore, runner: CommandRunner) -> None:
        self.memory = memory
        self.runner = runner
        self._task: Optional[asyncio.Task] = None
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        while self._running:
            try:
                now = datetime.now(timezone.utc)
                for job in self.memory.list_scheduled_tasks():
                    if not job.get("enabled"):
                        continue
                    next_run_raw = job.get("next_run_at")
                    if not next_run_raw:
                        continue
                    next_run = datetime.fromisoformat(next_run_raw)
                    if now >= next_run:
                        conv_id = self.memory.ensure_conversation(title=f"Scheduled: {job['name']}")
                        try:
                            await self.runner(job["command"], conv_id)
                            status = "ok"
                        except Exception as exc:
                            status = f"error: {exc}"
                        nxt = (now + timedelta(minutes=max(1, job["interval_minutes"]))).isoformat()
                        self.memory.update_scheduled_task(
                            job["id"],
                            last_run_at=now.isoformat(),
                            next_run_at=nxt,
                            last_status=status,
                        )
            except Exception:
                pass
            await asyncio.sleep(30)
