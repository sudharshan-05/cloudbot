#!/usr/bin/env python3
"""Smoke test for a RUNNING Cloud Chatbot (local Docker or EC2).

Uses only the Python standard library, so it runs anywhere Python 3 exists,
including a fresh Ubuntu EC2 server.

    python scripts/smoke_test.py                          # default http://localhost:5000
    python3 scripts/smoke_test.py http://localhost        # on the EC2 server (port 80)
    python scripts/smoke_test.py http://<PUBLIC_IP>       # from your laptop
    python scripts/smoke_test.py URL --skip-chat          # skip AI calls (saves Gemini quota)

Exit code 0 = all checks passed, 1 = something failed.
It deletes the conversation it creates.
"""

import argparse
import http.cookiejar
import json
import sys
import urllib.error
import urllib.request


class Browser:
    """A tiny HTTP client that keeps cookies, like one browser tab."""

    def __init__(self, base):
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method, path, body=None, raw=None, content_type="application/json"):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", content_type)
        try:
            with self.opener.open(req, timeout=130) as resp:
                status, headers, text = resp.status, resp.headers, resp.read().decode()
        except urllib.error.HTTPError as err:
            status, headers, text = err.code, err.headers, err.read().decode()
        try:
            payload = json.loads(text) if text else None
        except ValueError:
            payload = None
        return status, headers, payload


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("base_url", nargs="?", default="http://localhost:5000")
    parser.add_argument("--skip-chat", action="store_true", help="do not send messages to the AI")
    args = parser.parse_args()

    alice, bob = Browser(args.base_url), Browser(args.base_url)
    ctx = {}
    results = []

    def check(name, fn):
        try:
            fn()
            results.append((name, "PASS", ""))
        except Exception as exc:  # report every failure, keep going
            results.append((name, "FAIL", str(exc) or type(exc).__name__))

    def expect(condition, message):
        if not condition:
            raise AssertionError(message)

    # ---------- health & pages ----------
    def health():
        status, _, body = alice.request("GET", "/api/health")
        expect(status == 200, f"HTTP {status}, body {body}")
        expect(body["database"] == "up", f"database is {body['database']}")
        ctx["provider"] = body["ai_provider"]

    def index_page():
        status, headers, _ = alice.request("GET", "/")
        expect(status == 200, f"HTTP {status}")
        expect("script-src 'self'" in headers.get("Content-Security-Policy", ""), "CSP header missing")

    def static_files():
        for path in ("/static/style.css", "/static/script.js", "/static/vendor/purify.min.js"):
            status, _, _ = alice.request("GET", path)
            expect(status == 200, f"{path} -> HTTP {status}")

    # ---------- invalid input ----------
    def rejects_empty():
        status, _, body = alice.request("POST", "/api/chat", {"message": "   "})
        expect(status == 400 and "error" in body, f"HTTP {status}")

    def rejects_too_long():
        status, _, _ = alice.request("POST", "/api/chat", {"message": "x" * 4001})
        expect(status == 400, f"HTTP {status}")

    def rejects_non_json():
        status, _, _ = alice.request("POST", "/api/chat", raw=b"message=hi", content_type="text/plain")
        expect(status == 415, f"HTTP {status}")

    def unknown_conversation():
        status, _, _ = alice.request("GET", "/api/conversations/999999999")
        expect(status == 404, f"HTTP {status}")

    # ---------- chat flow ----------
    def first_message():
        status, _, body = alice.request("POST", "/api/chat", {"message": "Smoke test: say hello"})
        expect(status == 200, f"HTTP {status}: {body}")
        expect(body["reply"].strip(), "empty reply")
        ctx["conv"] = body["conversation"]["id"]

    def follow_up():
        status, _, body = alice.request("POST", "/api/chat", {"message": "And again", "conversation_id": ctx["conv"]})
        expect(status == 200, f"HTTP {status}: {body}")
        _, _, conv = alice.request("GET", f"/api/conversations/{ctx['conv']}")
        expect(len(conv["messages"]) == 4, f"expected 4 messages, got {len(conv['messages'])}")

    def listed():
        _, _, body = alice.request("GET", "/api/conversations")
        expect(any(c["id"] == ctx["conv"] for c in body["conversations"]), "conversation not in list")

    def isolation():
        _, _, body = bob.request("GET", "/api/conversations")
        expect(all(c["id"] != ctx["conv"] for c in body["conversations"]), "other browser can see it")
        status, _, _ = bob.request("GET", f"/api/conversations/{ctx['conv']}")
        expect(status == 404, f"other browser got HTTP {status}")

    def delete():
        status, _, _ = alice.request("DELETE", f"/api/conversations/{ctx['conv']}")
        expect(status == 204, f"HTTP {status}")
        status, _, _ = alice.request("GET", f"/api/conversations/{ctx['conv']}")
        expect(status == 404, f"still exists (HTTP {status})")

    check("Health endpoint: app up, database up", health)
    check("Chat page loads with security headers", index_page)
    check("Static files (CSS, JS, vendor libs) served", static_files)
    check("Rejects empty message (400)", rejects_empty)
    check("Rejects message over 4000 chars (400)", rejects_too_long)
    check("Rejects non-JSON body (415)", rejects_non_json)
    check("Unknown conversation returns 404", unknown_conversation)
    if args.skip_chat:
        results.append(("Chat flow (create, follow-up, isolation, delete)", "SKIP", "--skip-chat"))
    else:
        check("Send first message, conversation created", first_message)
        if "conv" in ctx:
            check("Follow-up stored in same conversation", follow_up)
            check("Conversation appears in history list", listed)
            check("Another browser cannot see it", isolation)
            check("Delete conversation (204, then 404)", delete)

    width = max(len(name) for name, _, _ in results)
    print(f"\nSmoke test against {args.base_url} (AI provider: {ctx.get('provider', '?')})\n")
    for name, status, detail in results:
        print(f"  [{status}] {name.ljust(width)}  {detail}")
    failed = [r for r in results if r[1] == "FAIL"]
    print(f"\n{len(results) - len(failed)} passed/skipped, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
