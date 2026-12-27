"""AI providers.

Two providers share one method, ``generate(history) -> str``:

* MockProvider   - canned replies, no API key needed. Used for development and tests.
* GeminiProvider - calls the Google Gemini REST API.

``history`` is a list of ``{"role": "user" | "assistant", "content": str}`` dicts,
oldest first. The last item is always the new user message.
"""

import logging
import time

import requests

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are Cloud Chatbot, a helpful and friendly assistant. "
    "Answer clearly and concisely. Use Markdown for formatting and fenced "
    "code blocks (with a language name) for code."
)


class AIError(Exception):
    """The AI provider could not produce a reply.

    ``message`` is safe to show to the user; ``status_code`` is the HTTP status
    the API returns to the browser.
    """

    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class MockProvider:
    """Returns predictable Markdown replies so the whole app works offline."""

    name = "mock"

    def __init__(self, delay=0.0):
        self.delay = delay

    def generate(self, history):
        if self.delay:
            time.sleep(self.delay)  # makes the loading animation visible

        question = history[-1]["content"]
        user_turns = [m["content"] for m in history if m["role"] == "user"]
        quoted = "\n".join(f"> {line}" for line in question.splitlines())

        parts = [f"**Mock reply #{len(user_turns)}**: no AI API is being called.", "", "You said:", quoted, ""]

        if len(user_turns) > 1:
            parts += [f"Your previous message was *\"{user_turns[-2][:80]}\"*, "
                      "so conversation context is reaching the backend.", ""]

        lowered = question.lower()
        if "code" in lowered or "python" in lowered:
            parts += [
                "Here is an example code block:",
                "",
                "```python",
                "def greet(name: str) -> str:",
                '    return f"Hello, {name}!"',
                "",
                'print(greet("cloud"))',
                "```",
            ]
        elif "docker" in lowered:
            parts += [
                "Docker basics:",
                "",
                "| Term | Meaning |",
                "| --- | --- |",
                "| Image | A read-only template |",
                "| Container | A running instance of an image |",
                "",
                "Run `docker ps` to list running containers.",
            ]
        else:
            parts += [
                "Set `AI_PROVIDER=gemini` and `GEMINI_API_KEY` in `.env` to get real answers.",
                "",
                "- Try asking for **code** to see a code block",
                "- Try asking about **docker** to see a table",
            ]
        return "\n".join(parts)


class GeminiProvider:
    """Google Gemini via the REST ``generateContent`` endpoint."""

    name = "gemini"
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    RETRY_STATUSES = {429, 500, 503}

    def __init__(self, api_key, model, timeout=30, max_retries=2, session=None, sleep=time.sleep):
        if not api_key:
            raise ValueError("GEMINI_API_KEY must be set when AI_PROVIDER=gemini")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = session or requests.Session()
        self.sleep = sleep

    def build_payload(self, history):
        return {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [
                {
                    # Gemini calls the assistant role "model".
                    "role": "model" if m["role"] == "assistant" else "user",
                    "parts": [{"text": m["content"]}],
                }
                for m in history
            ],
            "generationConfig": {"temperature": 0.7},
        }

    def generate(self, history):
        url = self.URL.format(model=self.model)
        # The key goes in a header, never in the URL, so it can't leak into logs.
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        payload = self.build_payload(history)

        for attempt in range(self.max_retries + 1):
            try:
                resp = self.session.post(url, json=payload, headers=headers, timeout=self.timeout)
            except requests.Timeout:
                raise AIError("The AI service took too long to respond. Please try again.", 504)
            except requests.RequestException as exc:
                log.warning("Gemini request failed: %s", type(exc).__name__)
                raise AIError("Could not reach the AI service. Please try again.", 502)

            if resp.status_code in self.RETRY_STATUSES and attempt < self.max_retries:
                wait = 2 ** attempt  # 1s, 2s, ... (exponential backoff)
                log.warning("Gemini returned %s, retrying in %ss", resp.status_code, wait)
                self.sleep(wait)
                continue
            break

        if resp.status_code == 429:
            raise AIError("The AI service rate limit was reached. Wait a minute and try again.", 429)
        if not resp.ok:
            log.error("Gemini error %s: %s", resp.status_code, resp.text[:500])
            if resp.status_code in (400, 401, 403) and "API key" in resp.text:
                raise AIError("The AI service rejected the API key. Check GEMINI_API_KEY.", 502)
            if resp.status_code == 404:
                raise AIError(f"Gemini model '{self.model}' was not found. Check GEMINI_MODEL.", 502)
            raise AIError("The AI service returned an error. Please try again.", 502)

        return self.extract_text(resp.json())

    @staticmethod
    def extract_text(data):
        candidates = data.get("candidates") or []
        if not candidates:
            if (data.get("promptFeedback") or {}).get("blockReason"):
                raise AIError("The AI service declined to answer this message.", 422)
            raise AIError("The AI service returned an empty response.", 502)

        candidate = candidates[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if not text:
            if candidate.get("finishReason") == "SAFETY":
                raise AIError("The AI service declined to answer this message.", 422)
            raise AIError("The AI service returned an empty response.", 502)
        return text


def build_provider(settings):
    provider = settings["AI_PROVIDER"]
    if provider == "mock":
        return MockProvider(delay=settings["MOCK_DELAY"])
    if provider == "gemini":
        return GeminiProvider(
            api_key=settings["GEMINI_API_KEY"],
            model=settings["GEMINI_MODEL"],
            timeout=settings["AI_TIMEOUT"],
        )
    raise ValueError(f"Unknown AI_PROVIDER '{provider}' (use 'mock' or 'gemini')")
