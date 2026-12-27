"""Automated tests. Run with:  python -m pytest

They use the in-memory store and fake AI providers, so they need no MySQL,
no Docker and no API key, which makes them fast and safe to run in Jenkins.
"""

import pytest
import requests

from ai_client import AIError, GeminiProvider, MockProvider, build_provider
from app import MAX_MESSAGE_CHARS, create_app, make_title
from storage import MemoryStore, StorageError

TEST_SETTINGS = {
    "SECRET_KEY": "test-secret",
    "DB_BACKEND": "memory",
    "AI_PROVIDER": "mock",
    "MOCK_DELAY": 0,
    "MAX_HISTORY_MESSAGES": 20,
}


class RecordingProvider:
    """Fake AI that remembers what history it was given."""

    name = "recording"

    def __init__(self):
        self.calls = []

    def generate(self, history):
        self.calls.append([dict(m) for m in history])
        return f"answer {len(self.calls)}"


class FailingProvider:
    name = "failing"

    def __init__(self, error):
        self.error = error

    def generate(self, history):
        raise self.error


class BrokenStore(MemoryStore):
    def ping(self):
        raise StorageError("connection refused")

    def list_conversations(self, session_id, limit=100):
        raise StorageError("connection refused")


def make_app(store=None, provider=None):
    return create_app(TEST_SETTINGS, store=store or MemoryStore(), provider=provider or MockProvider())


@pytest.fixture
def client():
    return make_app().test_client()


def send(client, message, conversation_id=None):
    return client.post("/api/chat", json={"message": message, "conversation_id": conversation_id})


# ---------------------------------------------------------------- pages & health


def test_index_page_renders(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"Cloud Chatbot" in resp.data
    assert "session" in resp.headers.get("Set-Cookie", "")


def test_index_shows_deployed_version():
    app = create_app({**TEST_SETTINGS, "APP_VERSION": "42"}, store=MemoryStore(), provider=MockProvider())
    assert b"AI: mock \xc2\xb7 v42" in app.test_client().get("/").data


def test_health_ok(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"
    assert resp.get_json()["database"] == "up"


def test_health_reports_database_down():
    resp = make_app(store=BrokenStore()).test_client().get("/api/health")
    assert resp.status_code == 503
    assert resp.get_json()["database"] == "down"


def test_database_error_returns_503_json():
    resp = make_app(store=BrokenStore()).test_client().get("/api/conversations")
    assert resp.status_code == 503
    assert "database" in resp.get_json()["error"].lower()


def test_unknown_route_returns_json_404(client):
    resp = client.get("/api/does-not-exist")
    assert resp.status_code == 404
    assert "error" in resp.get_json()


def test_security_headers(client):
    resp = client.get("/")
    assert "script-src 'self'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"


# ---------------------------------------------------------------- chat


def test_chat_creates_conversation(client):
    resp = send(client, "Hello there")
    assert resp.status_code == 200
    data = resp.get_json()
    assert "Mock reply" in data["reply"]
    assert data["conversation"]["title"] == "Hello there"

    listed = client.get("/api/conversations").get_json()["conversations"]
    assert [c["id"] for c in listed] == [data["conversation"]["id"]]


def test_follow_up_sends_conversation_context():
    provider = RecordingProvider()
    client = make_app(provider=provider).test_client()

    conv_id = send(client, "My name is Asha").get_json()["conversation"]["id"]
    send(client, "What is my name?", conv_id)

    assert provider.calls[1] == [
        {"role": "user", "content": "My name is Asha"},
        {"role": "assistant", "content": "answer 1"},
        {"role": "user", "content": "What is my name?"},
    ]


def test_context_is_limited_and_starts_with_user_turn():
    provider = RecordingProvider()
    app = create_app({**TEST_SETTINGS, "MAX_HISTORY_MESSAGES": 3}, store=MemoryStore(), provider=provider)
    client = app.test_client()

    conv_id = send(client, "one").get_json()["conversation"]["id"]
    send(client, "two", conv_id)
    send(client, "three", conv_id)

    history = provider.calls[-1]
    assert history[0]["role"] == "user"
    assert [m["content"] for m in history] == ["two", "answer 2", "three"]


def test_get_conversation_returns_messages(client):
    conv_id = send(client, "Hi").get_json()["conversation"]["id"]
    data = client.get(f"/api/conversations/{conv_id}").get_json()
    assert [m["role"] for m in data["messages"]] == ["user", "assistant"]
    assert data["messages"][0]["content"] == "Hi"


def test_delete_conversation(client):
    conv_id = send(client, "Delete me").get_json()["conversation"]["id"]
    assert client.delete(f"/api/conversations/{conv_id}").status_code == 204
    assert client.get(f"/api/conversations/{conv_id}").status_code == 404
    assert client.delete(f"/api/conversations/{conv_id}").status_code == 404


def test_conversations_are_isolated_between_browsers():
    app = make_app()
    alice, bob = app.test_client(), app.test_client()

    conv_id = send(alice, "Alice's secret").get_json()["conversation"]["id"]

    assert bob.get("/api/conversations").get_json()["conversations"] == []
    assert bob.get(f"/api/conversations/{conv_id}").status_code == 404
    assert send(bob, "hijack", conv_id).status_code == 404
    assert bob.delete(f"/api/conversations/{conv_id}").status_code == 404
    assert alice.get(f"/api/conversations/{conv_id}").status_code == 200


# ---------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "body, status",
    [
        ({"message": ""}, 400),
        ({"message": "   "}, 400),
        ({"message": 123}, 400),
        ({}, 400),
        ({"message": "x" * (MAX_MESSAGE_CHARS + 1)}, 400),
        ({"message": "hi", "conversation_id": "1"}, 400),
        ({"message": "hi", "conversation_id": 0}, 400),
        ({"message": "hi", "conversation_id": True}, 400),
        ({"message": "hi", "conversation_id": 999}, 404),
        (["not", "an", "object"], 400),
    ],
)
def test_chat_rejects_bad_input(client, body, status):
    resp = client.post("/api/chat", json=body)
    assert resp.status_code == status
    assert "error" in resp.get_json()


def test_chat_requires_json(client):
    resp = client.post("/api/chat", data="message=hi", content_type="application/x-www-form-urlencoded")
    assert resp.status_code == 415


def test_html_in_message_is_stored_as_text(client):
    payload = "<script>alert(1)</script>"
    conv_id = send(client, payload).get_json()["conversation"]["id"]
    stored = client.get(f"/api/conversations/{conv_id}").get_json()["messages"][0]["content"]
    assert stored == payload  # stored as-is; the frontend displays it as text


def test_make_title_shortens_long_messages():
    title = make_title("word " * 50)
    assert len(title) <= 60 and title.endswith("…")
    assert make_title("  hello \n world ") == "hello world"


# ---------------------------------------------------------------- AI errors


@pytest.mark.parametrize("status", [429, 502, 504])
def test_ai_failure_returns_error_and_saves_nothing(status):
    app = make_app(provider=FailingProvider(AIError("AI is down", status)))
    client = app.test_client()
    resp = send(client, "Hello")
    assert resp.status_code == status
    assert resp.get_json()["error"] == "AI is down"
    assert client.get("/api/conversations").get_json()["conversations"] == []


# ---------------------------------------------------------------- providers


def test_build_provider_rejects_unknown_name():
    with pytest.raises(ValueError):
        build_provider({"AI_PROVIDER": "nope"})


def test_gemini_requires_api_key():
    with pytest.raises(ValueError):
        GeminiProvider(api_key="", model="m")


def test_mock_provider_renders_code_block():
    reply = MockProvider().generate([{"role": "user", "content": "show me python code"}])
    assert "```python" in reply


class FakeResponse:
    def __init__(self, status, payload=None, text=""):
        self.status_code = status
        self._payload = payload or {}
        self.text = text
        self.ok = 200 <= status < 300

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def post(self, url, **kwargs):
        self.requests.append({"url": url, **kwargs})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def gemini(responses):
    session = FakeSession(responses)
    return GeminiProvider("test-key", "test-model", session=session, sleep=lambda s: None), session


def ok_reply(text):
    return FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


def test_gemini_success_and_payload():
    provider, session = gemini([ok_reply("Hi from Gemini")])
    history = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
        {"role": "user", "content": "c"},
    ]
    assert provider.generate(history) == "Hi from Gemini"

    req = session.requests[0]
    assert "test-model:generateContent" in req["url"]
    assert "test-key" not in req["url"]  # key must not be in the URL
    assert req["headers"]["x-goog-api-key"] == "test-key"
    assert [c["role"] for c in req["json"]["contents"]] == ["user", "model", "user"]


def test_gemini_retries_then_succeeds():
    provider, session = gemini([FakeResponse(503), ok_reply("ok")])
    assert provider.generate([{"role": "user", "content": "x"}]) == "ok"
    assert len(session.requests) == 2


def test_gemini_rate_limit_after_retries():
    provider, session = gemini([FakeResponse(429)] * 3)
    with pytest.raises(AIError) as exc:
        provider.generate([{"role": "user", "content": "x"}])
    assert exc.value.status_code == 429
    assert len(session.requests) == 3


def test_gemini_timeout():
    provider, _ = gemini([requests.Timeout()])
    with pytest.raises(AIError) as exc:
        provider.generate([{"role": "user", "content": "x"}])
    assert exc.value.status_code == 504


def test_gemini_bad_api_key():
    provider, _ = gemini([FakeResponse(400, text='{"error": {"message": "API key not valid."}}')])
    with pytest.raises(AIError) as exc:
        provider.generate([{"role": "user", "content": "x"}])
    assert "GEMINI_API_KEY" in exc.value.message


def test_gemini_blocked_prompt():
    provider, _ = gemini([FakeResponse(200, {"promptFeedback": {"blockReason": "SAFETY"}})])
    with pytest.raises(AIError) as exc:
        provider.generate([{"role": "user", "content": "x"}])
    assert exc.value.status_code == 422


def test_gemini_ignores_thought_parts():
    data = {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": "Answer"}]}}]}
    assert GeminiProvider.extract_text(data) == "Answer"
