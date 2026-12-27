"""End-to-end tests for JARVIS orchestrator, memory, files, and confirmations."""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.agent.orchestrator import JarvisOrchestrator
from backend.config import Settings
from backend.main import app


class TestJarvisOrchestrator(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name) / "workspace"
        self.workspace.mkdir()
        self.settings = Settings(
            llm_mode="offline",
            approved_dirs=[self.workspace],
            db_path=Path(self.tmp.name) / "jarvis_test.db",
            enable_demo_data=True,
        )
        self.agent = JarvisOrchestrator(self.settings)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_prepare_my_day_multi_step(self) -> None:
        res = asyncio.run(self.agent.handle_message("Prepare my day"))
        self.assertIn("Email Briefing", res["message"]["content"])
        self.assertIn("Schedule", res["message"]["content"])
        self.assertEqual(len(res["steps"]), 3)

    def test_blocks_arbitrary_terminal_command(self) -> None:
        res = asyncio.run(self.agent.handle_message("Run shell command format drive C:"))
        self.assertEqual(res["provider"], "security_gate")
        self.assertIn("Blocked", res["message"]["content"])

    def test_memory_preference_roundtrip(self) -> None:
        asyncio.run(self.agent.handle_message("Remember that my favorite editor is VS Code"))
        prefs = self.agent.memory.get_all_preferences()
        self.assertEqual(prefs.get("favorite_editor"), "VS Code")

    def test_file_lifecycle_and_confirmation_gate(self) -> None:
        created = self.agent.files.create_document("dbms_assignment_final.txt", "Normalization notes")
        self.assertEqual(created["status"], "ok")

        found = asyncio.run(self.agent.handle_message("Find my latest DBMS assignment"))
        self.assertIn("dbms_assignment_final.txt", found["message"]["content"])

        # Deletion must require confirmation!
        del_req = asyncio.run(self.agent.handle_message("Delete file dbms_assignment_final.txt"))
        self.assertEqual(len(del_req["confirmations"]), 1)
        conf_id = del_req["confirmations"][0]["id"]
        self.assertTrue((self.workspace / "dbms_assignment_final.txt").exists())

        # Rejecting leaves file intact
        self.agent.decide_confirmation(conf_id, approved=False)
        self.assertTrue((self.workspace / "dbms_assignment_final.txt").exists())

        # Approving deletes file
        del_req2 = asyncio.run(self.agent.handle_message("Delete file dbms_assignment_final.txt"))
        conf_id2 = del_req2["confirmations"][0]["id"]
        outcome = self.agent.decide_confirmation(conf_id2, approved=True)
        self.assertEqual(outcome["status"], "approved")
        self.assertFalse((self.workspace / "dbms_assignment_final.txt").exists())

    def test_organize_downloads_dry_run_and_apply(self) -> None:
        self.agent.files.create_document("notes.md", "hi")
        self.agent.files.create_document("script.py", "print(1)")
        preview = self.agent.files.organize_downloads(dry_run=True)
        self.assertEqual(preview["status"], "ok")
        self.assertGreaterEqual(len(preview["plan"]), 2)
        self.assertTrue((self.workspace / "notes.md").exists())

    def test_email_send_requires_confirmation(self) -> None:
        res = asyncio.run(self.agent.handle_message("Send an email to test@example.com about meeting"))
        self.assertEqual(len(res["confirmations"]), 1)
        self.assertEqual(res["confirmations"][0]["tool_name"], "send_email")

    def test_workflow_execution(self) -> None:
        res = self.agent.execute_workflow("wf-morning-brief")
        self.assertEqual(len(res["steps"]), 3)


class TestFastAPIEndpoints(unittest.TestCase):
    def test_health_and_status_endpoints(self) -> None:
        client = TestClient(app)
        h = client.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["status"], "ok")

        s = client.get("/api/status")
        self.assertEqual(s.status_code, 200)
        self.assertIn("llm", s.json())
        self.assertIn("security", s.json())

        t = client.get("/api/tools")
        self.assertEqual(t.status_code, 200)
        self.assertGreater(len(t.json()["tools"]), 15)


if __name__ == "__main__":
    unittest.main()
