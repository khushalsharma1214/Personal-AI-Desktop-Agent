"""Browser automation tools.

Basic navigation & web searches work immediately via the system browser.
Headless extraction and form filling use Playwright when installed.
"""
from __future__ import annotations

import webbrowser
from typing import Any, Dict
from urllib.parse import quote_plus

from backend.security.policy import SecurityPolicy


class BrowserTools:
    def __init__(self, policy: SecurityPolicy) -> None:
        self.policy = policy

    def playwright_available(self) -> bool:
        try:
            import playwright  # type: ignore  # noqa: F401
            return True
        except Exception:
            return False

    def open_url(self, url: str) -> Dict[str, Any]:
        safe_url = self.policy.validate_url(url)
        webbrowser.open(safe_url, new=2)
        return {"status": "ok", "url": safe_url, "message": f"Opened {safe_url} in your default browser."}

    def web_search(self, query: str) -> Dict[str, Any]:
        cleaned = (query or "").strip()
        if not cleaned:
            return {"status": "error", "error": "Search query cannot be empty."}
        url = f"https://www.google.com/search?q={quote_plus(cleaned)}"
        webbrowser.open(url, new=2)
        return {"status": "ok", "query": cleaned, "url": url, "message": f"Searched the web for '{cleaned}'."}

    def extract_webpage(self, url: str, max_chars: int = 2000) -> Dict[str, Any]:
        safe_url = self.policy.validate_url(url)
        if not self.playwright_available():
            return {
                "status": "not_configured",
                "error": "Playwright is not installed. Run `pip install playwright && playwright install chromium`.",
                "url": safe_url,
            }
        from playwright.sync_api import sync_playwright  # type: ignore
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(safe_url, wait_until="domcontentloaded", timeout=20000)
                title = page.title()
                body_text = page.inner_text("body")[:max_chars]
                return {
                    "status": "ok",
                    "url": safe_url,
                    "title": title,
                    "content": body_text,
                    "message": f"Extracted content from '{title}'.",
                }
            finally:
                browser.close()

    def fill_web_form(self, url: str, fields: Dict[str, str], submit_selector: str | None = None) -> Dict[str, Any]:
        safe_url = self.policy.validate_url(url)
        if not self.playwright_available():
            return {
                "status": "not_configured",
                "error": "Playwright is not installed. Run `pip install playwright && playwright install chromium`.",
                "url": safe_url,
            }
        from playwright.sync_api import sync_playwright  # type: ignore
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            try:
                page = browser.new_page()
                page.goto(safe_url, wait_until="domcontentloaded", timeout=20000)
                for selector, value in (fields or {}).items():
                    page.fill(selector, str(value))
                if submit_selector:
                    page.click(submit_selector)
                return {
                    "status": "ok",
                    "url": safe_url,
                    "filled_fields": list((fields or {}).keys()),
                    "message": f"Filled {len(fields or {})} field(s) on {safe_url}.",
                }
            finally:
                browser.close()
