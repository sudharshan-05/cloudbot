"""Optional browser tests (end-to-end) using Playwright.

Skipped unless E2E_BASE_URL is set. They drive a real browser against a
RUNNING app in mock mode:

    pip install playwright
    playwright install chromium          # or use installed Edge: E2E_BROWSER_CHANNEL=msedge
    docker compose up -d
    $env:E2E_BASE_URL="http://localhost:5000"; python -m pytest -v tests/e2e
"""

import json
import os
import urllib.request

import pytest

BASE = os.environ.get("E2E_BASE_URL")
if not BASE:
    pytest.skip("set E2E_BASE_URL to run browser tests", allow_module_level=True)
sync_api = pytest.importorskip("playwright.sync_api")

with urllib.request.urlopen(BASE.rstrip("/") + "/api/health", timeout=10) as _resp:
    if json.load(_resp)["ai_provider"] != "mock":
        pytest.skip("browser tests expect AI_PROVIDER=mock", allow_module_level=True)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        channel = os.environ.get("E2E_BROWSER_CHANNEL") or None
        b = p.chromium.launch(channel=channel, headless=True)
        yield b
        b.close()


class Tab:
    """A fresh browser context (= a new visitor) that records console errors."""

    def __init__(self, browser, **context_args):
        self.context = browser.new_context(**context_args)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("dialog", lambda d: d.accept())  # auto-confirm "Delete?"
        self.page.goto(BASE)

    def send(self, text):
        count = self.page.locator(".message.assistant .markdown").count()
        self.page.fill("#input", text)
        self.page.keyboard.press("Enter")
        self.page.locator(".message.assistant .markdown").nth(count).wait_for(timeout=15000)


@pytest.fixture
def tab(browser):
    t = Tab(browser, viewport={"width": 1280, "height": 800})
    yield t
    t.context.close()


def test_send_message_shows_loading_then_reply(tab):
    page = tab.page
    assert page.locator("#welcome").is_visible()
    page.fill("#input", "Show me python code")
    page.keyboard.press("Enter")
    page.locator(".typing").wait_for(timeout=3000)  # loading animation
    page.locator(".code-block").wait_for(timeout=15000)  # Markdown code block rendered
    assert not page.locator("#welcome").is_visible()
    # The sidebar refreshes with a second request just after the reply, so wait for it.
    page.locator(".conversation").first.wait_for(timeout=5000)
    assert page.locator(".conversation").count() == 1
    assert "#/c/" in page.url
    assert tab.errors == []


def test_html_in_messages_is_not_executed(tab):
    tab.send("<img src=x onerror=alert(1)>")
    assert tab.page.locator(".messages img").count() == 0
    assert "<img src=x" in tab.page.locator(".message.user .bubble").first.inner_text()
    assert tab.errors == []


def test_history_survives_reload_and_theme_persists(tab):
    tab.send("remember me")
    tab.page.click("#theme-toggle")
    tab.page.reload()
    tab.page.locator(".message.assistant").first.wait_for()
    assert tab.page.locator(".message.user").count() == 1
    assert tab.page.evaluate("document.documentElement.dataset.theme") == "dark"


def test_new_chat_and_delete(tab):
    tab.send("first chat")
    tab.page.click("#new-chat")
    assert tab.page.locator("#welcome").is_visible()
    tab.page.click(".conversation .conversation-delete")
    tab.page.locator("#history-empty").wait_for(state="visible")
    assert tab.page.locator(".conversation").count() == 0


def test_mobile_sidebar_opens_and_closes(browser):
    t = Tab(browser, viewport={"width": 390, "height": 780}, is_mobile=True, has_touch=True)
    try:
        sidebar = t.page.locator("#sidebar")
        assert "open" not in (sidebar.get_attribute("class") or "")
        t.page.click("#open-sidebar")
        assert "open" in sidebar.get_attribute("class")
        t.page.click("#close-sidebar")
        assert "open" not in sidebar.get_attribute("class")
        assert t.errors == []
    finally:
        t.context.close()
