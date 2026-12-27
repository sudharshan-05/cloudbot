"""Cloud Chatbot - Flask backend.

Run locally (Windows, no Docker):   python app.py
Run in Docker (production server):  gunicorn "app:create_app()"
"""

import logging
import os
import secrets
import uuid
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException

from ai_client import AIError, build_provider
from storage import NotFound, StorageError, build_store

load_dotenv()  # reads .env when running locally; Docker passes real env vars

log = logging.getLogger("chatbot")

MAX_MESSAGE_CHARS = 4000
TITLE_CHARS = 60


def load_settings():
    """All configuration comes from environment variables (12-factor style)."""
    env = os.environ.get
    return {
        "SECRET_KEY": env("SECRET_KEY", ""),
        "COOKIE_SECURE": env("COOKIE_SECURE", "false").lower() == "true",
        "APP_VERSION": env("APP_VERSION", "dev"),
        "AI_PROVIDER": env("AI_PROVIDER", "mock").lower(),
        "GEMINI_API_KEY": env("GEMINI_API_KEY", ""),
        "GEMINI_MODEL": env("GEMINI_MODEL", "gemini-flash-latest"),
        "AI_TIMEOUT": float(env("AI_TIMEOUT", "30")),
        "MOCK_DELAY": float(env("MOCK_DELAY", "0.8")),
        "MAX_HISTORY_MESSAGES": int(env("MAX_HISTORY_MESSAGES", "20")),
        "DB_BACKEND": env("DB_BACKEND", "mysql").lower(),
        "DB_HOST": env("DB_HOST", "db"),
        "DB_PORT": int(env("DB_PORT", "3306")),
        "DB_NAME": env("DB_NAME", "chatbot"),
        "DB_USER": env("DB_USER", "chatbot"),
        "DB_PASSWORD": env("DB_PASSWORD", ""),
    }


def make_title(message):
    title = " ".join(message.split())
    return title if len(title) <= TITLE_CHARS else title[: TITLE_CHARS - 1].rstrip() + "…"


def error(message, status):
    return jsonify(error=message), status


def create_app(overrides=None, store=None, provider=None):
    """Application factory. Tests pass overrides / fake store / fake provider."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    settings = load_settings()
    settings.update(overrides or {})

    if not settings["SECRET_KEY"]:
        log.warning("SECRET_KEY is not set: using a random key. Users will lose "
                    "their chat list every time the app restarts.")
        settings["SECRET_KEY"] = secrets.token_hex(32)

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=settings["SECRET_KEY"],
        SESSION_COOKIE_HTTPONLY=True,  # JavaScript can't read the cookie
        SESSION_COOKIE_SAMESITE="Lax",  # basic CSRF protection
        SESSION_COOKIE_SECURE=settings["COOKIE_SECURE"],  # set true once you use HTTPS
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        MAX_CONTENT_LENGTH=64 * 1024,  # reject request bodies over 64 KB
    )

    store = store or build_store(settings)
    provider = provider or build_provider(settings)
    max_history = settings["MAX_HISTORY_MESSAGES"]
    log.info("Starting: ai_provider=%s db_backend=%s version=%s",
             provider.name, settings["DB_BACKEND"], settings["APP_VERSION"])

    def session_id():
        """Each browser gets a random anonymous id, stored in a signed cookie.

        All database queries filter by this id, which keeps conversations
        private between browsers without needing user accounts.
        """
        sid = session.get("sid")
        if not sid:
            sid = str(uuid.uuid4())
            session["sid"] = sid
            session.permanent = True
        return sid

    # ---------- pages ----------

    @app.get("/")
    def index():
        session_id()
        return render_template("index.html", provider=provider.name, version=settings["APP_VERSION"])

    # ---------- API ----------

    @app.get("/api/health")
    def health():
        try:
            store.ping()
            db_ok = True
        except Exception as exc:  # any failure means "not healthy"
            log.error("Health check: database unavailable: %s", exc)
            db_ok = False
        body = {
            "status": "ok" if db_ok else "degraded",
            "database": "up" if db_ok else "down",
            "ai_provider": provider.name,
            "version": settings["APP_VERSION"],
        }
        return jsonify(body), 200 if db_ok else 503

    @app.get("/api/conversations")
    def list_conversations():
        return jsonify(conversations=store.list_conversations(session_id()))

    @app.get("/api/conversations/<int:conversation_id>")
    def get_conversation(conversation_id):
        sid = session_id()
        conv = store.get_conversation(sid, conversation_id)
        if conv is None:
            return error("Conversation not found.", 404)
        return jsonify(conversation=conv, messages=store.get_messages(sid, conversation_id))

    @app.delete("/api/conversations/<int:conversation_id>")
    def delete_conversation(conversation_id):
        if not store.delete_conversation(session_id(), conversation_id):
            return error("Conversation not found.", 404)
        return "", 204

    @app.post("/api/chat")
    def chat():
        # Requiring JSON also blocks cross-site HTML form posts (CSRF).
        if not request.is_json:
            return error("Request body must be JSON (Content-Type: application/json).", 415)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Request body must be a JSON object.", 400)

        message = data.get("message")
        if not isinstance(message, str) or not message.strip():
            return error("Message cannot be empty.", 400)
        message = message.strip()
        if len(message) > MAX_MESSAGE_CHARS:
            return error(f"Message is too long (max {MAX_MESSAGE_CHARS} characters).", 400)

        conversation_id = data.get("conversation_id")
        if conversation_id is not None and (
            isinstance(conversation_id, bool) or not isinstance(conversation_id, int) or conversation_id < 1
        ):
            return error("conversation_id must be a positive integer.", 400)

        sid = session_id()
        history = []
        if conversation_id is not None:
            if store.get_conversation(sid, conversation_id) is None:
                return error("Conversation not found.", 404)
            # Conversation context: send the most recent messages to the AI.
            history = [
                {"role": m["role"], "content": m["content"]}
                for m in store.get_messages(sid, conversation_id, limit=max_history)
            ]
            while history and history[0]["role"] != "user":
                history.pop(0)  # Gemini expects the history to start with a user turn
        history.append({"role": "user", "content": message})

        try:
            reply = provider.generate(history)
        except AIError as exc:
            # Nothing is saved, so the user can simply resend the message.
            return error(exc.message, exc.status_code)

        try:
            conv = store.save_exchange(sid, conversation_id, message, reply, make_title(message))
        except NotFound:
            return error("Conversation not found.", 404)
        return jsonify(conversation=conv, reply=reply)

    # ---------- errors & headers ----------

    @app.errorhandler(StorageError)
    def handle_storage_error(exc):
        log.error("%s", exc)
        return error("The database is unavailable. Please try again shortly.", 503)

    @app.errorhandler(HTTPException)
    def handle_http_error(exc):
        return error(exc.description, exc.code)

    @app.errorhandler(Exception)
    def handle_unexpected(exc):
        log.exception("Unhandled error")
        return error("Something went wrong on the server.", 500)

    @app.after_request
    def security_headers(resp):
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
            "form-action 'self'"
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    return app


if __name__ == "__main__":
    # Development server only. In Docker, gunicorn runs the app instead.
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
