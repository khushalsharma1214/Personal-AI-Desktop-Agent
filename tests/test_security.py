"""Security policy & confirmation unit tests."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.config import Settings
from backend.security.policy import PermissionLevel, SecurityError, SecurityPolicy


class TestSecurityPolicy(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.approved = Path(self.tmp.name) / "workspace"
        self.approved.mkdir()
        self.outside = Path(self.tmp.name) / "secret.txt"
        self.outside.write_text("top secret", encoding="utf-8")
        self.settings = Settings(
            approved_dirs=[self.approved],
            db_path=Path(self.tmp.name) / "test.db",
        )
        self.policy = SecurityPolicy(self.settings)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_valid_path_inside_approved_dir(self) -> None:
        p = self.policy.validate_path("notes.txt")
        self.assertTrue(str(p).startswith(str(self.approved.resolve())))

    def test_blocks_path_traversal(self) -> None:
        with self.assertRaises(SecurityError):
            self.policy.validate_path("../secret.txt")

    def test_blocks_outside_absolute_path(self) -> None:
        with self.assertRaises(SecurityError):
            self.policy.validate_path(str(self.outside))

    def test_allows_approved_app_alias(self) -> None:
        key, info = self.policy.resolve_app("vs code")
        self.assertEqual(key, "vscode")
        self.assertEqual(info["display_name"], "Visual Studio Code")

    def test_blocks_restricted_shell_apps(self) -> None:
        for bad in ("powershell", "cmd.exe", "regedit", "diskpart"):
            with self.assertRaises(SecurityError):
                self.policy.resolve_app(bad)

    def test_blocks_unknown_app(self) -> None:
        with self.assertRaises(SecurityError):
            self.policy.resolve_app("totally_not_approved_binary")

    def test_resolves_discovered_desktop_app_and_blocks_restricted_variants(self) -> None:
        discovered = {
            "spotify": {
                "key": "spotify",
                "display_name": "Spotify",
                "launch_path": str(self.approved / "Spotify.lnk"),
                "source": "desktop",
            },
            "microsoft_word": {
                "key": "microsoft_word",
                "display_name": "Microsoft Word",
                "launch_path": str(self.approved / "Word.lnk"),
                "source": "start_menu",
            },
        }
        key, info = self.policy.resolve_app("word", discovered_apps=discovered)
        self.assertEqual(key, "microsoft_word")
        self.assertEqual(info["display_name"], "Microsoft Word")

        for bad in ("Windows PowerShell", "Command Prompt (Admin)", "Registry Editor"):
            with self.assertRaises(SecurityError):
                self.policy.resolve_app(bad, discovered_apps=discovered)

    def test_url_validation(self) -> None:
        self.assertEqual(self.policy.validate_url("example.com"), "https://example.com")
        with self.assertRaises(SecurityError):
            self.policy.validate_url("file:///C:/Windows/System32/cmd.exe")
        with self.assertRaises(SecurityError):
            self.policy.validate_url("javascript:alert(1)")

    def test_unsafe_command_detection(self) -> None:
        self.assertIsNotNone(self.policy.check_unsafe_command_intent("run shell command rm -rf /"))
        self.assertIsNotNone(self.policy.check_unsafe_command_intent("execute powershell script"))
        self.assertIsNone(self.policy.check_unsafe_command_intent("prepare my day"))

    def test_permission_levels(self) -> None:
        self.assertEqual(self.policy.tool_permission_level("send_email"), PermissionLevel.CONFIRM)
        self.assertEqual(self.policy.tool_permission_level("delete_file"), PermissionLevel.CONFIRM)
        self.assertEqual(self.policy.tool_permission_level("list_files"), PermissionLevel.AUTO)
        self.assertEqual(self.policy.tool_permission_level("unknown_tool"), PermissionLevel.DENY)


if __name__ == "__main__":
    unittest.main()
