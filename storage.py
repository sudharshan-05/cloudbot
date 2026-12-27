"""Conversation storage.

* MySQLStore  - the real database (used in Docker / on EC2).
* MemoryStore - keeps data in Python dicts. Used by the tests and when you run
                app.py directly on Windows without MySQL (DB_BACKEND=memory).

Every method that reads or changes a conversation takes ``session_id`` and
filters on it, so one browser can never see or delete another browser's chats.
"""

import threading
from contextlib import contextmanager
from datetime import datetime, timezone

import pymysql
import pymysql.cursors


class StorageError(Exception):
    """The database could not be reached or a query failed."""


class NotFound(Exception):
    """The conversation does not exist or belongs to another session."""


def _iso(value):
    """Format a datetime as ISO-8601 UTC for the JSON API."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)  # MySQL runs in UTC
    return value.isoformat()


def _conversation(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
    }


def _message(row):
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "created_at": _iso(row["created_at"]),
    }


class MySQLStore:
    def __init__(self, host, port, user, password, database):
        self.params = {
            "host": host,
            "port": port,
            "user": user,
            "password": password,
            "database": database,
            "charset": "utf8mb4",
            "cursorclass": pymysql.cursors.DictCursor,
            "connect_timeout": 5,
            "autocommit": False,
        }

    @contextmanager
    def _cursor(self):
        """Open a connection, yield a cursor, commit on success, roll back on error."""
        try:
            conn = pymysql.connect(**self.params)
        except pymysql.MySQLError as exc:
            raise StorageError(f"Cannot connect to MySQL: {exc}") from exc
        try:
            with conn.cursor() as cur:
                yield cur
            conn.commit()
        except pymysql.MySQLError as exc:
            conn.rollback()
            raise StorageError(f"MySQL query failed: {exc}") from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # All queries use %s placeholders: PyMySQL escapes the values, which
    # prevents SQL injection. Never build SQL with f-strings or +.

    def ping(self):
        with self._cursor() as cur:
            cur.execute("SELECT 1")

    def list_conversations(self, session_id, limit=100):
        with self._cursor() as cur:
            cur.execute(
                "SELECT id, title, created_at, updated_at FROM conversations "
                "WHERE session_id = %s ORDER BY updated_at DESC, id DESC LIMIT %s",
                (session_id, limit),
            )
            return [_conversation(r) for r in cur.fetchall()]

    def get_conversation(self, session_id, conversation_id):
        with self._cursor() as cur:
            cur.execute(
                "SELECT id, title, created_at, updated_at FROM conversations "
                "WHERE id = %s AND session_id = %s",
                (conversation_id, session_id),
            )
            row = cur.fetchone()
            return _conversation(row) if row else None

    def get_messages(self, session_id, conversation_id, limit=None):
        """Messages oldest-first. With ``limit``, only the newest ``limit`` messages."""
        sql = (
            "SELECT m.id, m.role, m.content, m.created_at FROM messages m "
            "JOIN conversations c ON c.id = m.conversation_id "
            "WHERE m.conversation_id = %s AND c.session_id = %s ORDER BY m.id DESC"
        )
        params = [conversation_id, session_id]
        if limit is not None:
            sql += " LIMIT %s"
            params.append(limit)
        with self._cursor() as cur:
            cur.execute(sql, params)
            return [_message(r) for r in reversed(cur.fetchall())]

    def save_exchange(self, session_id, conversation_id, user_text, assistant_text, title):
        """Store a question and its answer in one transaction.

        Creates the conversation first when ``conversation_id`` is None.
        Returns the conversation.
        """
        with self._cursor() as cur:
            if conversation_id is None:
                cur.execute(
                    "INSERT INTO conversations (session_id, title) VALUES (%s, %s)",
                    (session_id, title),
                )
                conversation_id = cur.lastrowid
            else:
                cur.execute(
                    "SELECT id FROM conversations WHERE id = %s AND session_id = %s FOR UPDATE",
                    (conversation_id, session_id),
                )
                if cur.fetchone() is None:
                    raise NotFound(conversation_id)

            cur.executemany(
                "INSERT INTO messages (conversation_id, role, content) VALUES (%s, %s, %s)",
                [(conversation_id, "user", user_text), (conversation_id, "assistant", assistant_text)],
            )
            cur.execute(
                "UPDATE conversations SET updated_at = CURRENT_TIMESTAMP(3) WHERE id = %s",
                (conversation_id,),
            )
            cur.execute(
                "SELECT id, title, created_at, updated_at FROM conversations WHERE id = %s",
                (conversation_id,),
            )
            return _conversation(cur.fetchone())

    def delete_conversation(self, session_id, conversation_id):
        """Returns True if a conversation was deleted. Messages go with it (ON DELETE CASCADE)."""
        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM conversations WHERE id = %s AND session_id = %s",
                (conversation_id, session_id),
            )
            return cur.rowcount > 0


class MemoryStore:
    """Same interface as MySQLStore, kept in memory. Data is lost on restart."""

    def __init__(self):
        self._lock = threading.Lock()
        self._conversations = {}  # id -> dict (includes session_id)
        self._messages = {}  # conversation id -> list of dicts
        self._next_conversation = 1
        self._next_message = 1

    def ping(self):
        return True

    def _owned(self, session_id, conversation_id):
        conv = self._conversations.get(conversation_id)
        return conv if conv and conv["session_id"] == session_id else None

    @staticmethod
    def _public(conv):
        return {k: (_iso(v) if isinstance(v, datetime) else v) for k, v in conv.items() if k != "session_id"}

    def list_conversations(self, session_id, limit=100):
        with self._lock:
            mine = [c for c in self._conversations.values() if c["session_id"] == session_id]
            mine.sort(key=lambda c: (c["updated_at"], c["id"]), reverse=True)
            return [self._public(c) for c in mine[:limit]]

    def get_conversation(self, session_id, conversation_id):
        with self._lock:
            conv = self._owned(session_id, conversation_id)
            return self._public(conv) if conv else None

    def get_messages(self, session_id, conversation_id, limit=None):
        with self._lock:
            if not self._owned(session_id, conversation_id):
                return []
            msgs = self._messages.get(conversation_id, [])
            if limit is not None:
                msgs = msgs[-limit:] if limit > 0 else []
            return [self._public(m) for m in msgs]

    def save_exchange(self, session_id, conversation_id, user_text, assistant_text, title):
        with self._lock:
            now = datetime.now(timezone.utc)
            if conversation_id is None:
                conversation_id = self._next_conversation
                self._next_conversation += 1
                self._conversations[conversation_id] = {
                    "id": conversation_id,
                    "session_id": session_id,
                    "title": title,
                    "created_at": now,
                    "updated_at": now,
                }
                self._messages[conversation_id] = []
            elif not self._owned(session_id, conversation_id):
                raise NotFound(conversation_id)

            for role, content in (("user", user_text), ("assistant", assistant_text)):
                self._messages[conversation_id].append(
                    {"id": self._next_message, "role": role, "content": content, "created_at": now}
                )
                self._next_message += 1
            conv = self._conversations[conversation_id]
            conv["updated_at"] = now
            return self._public(conv)

    def delete_conversation(self, session_id, conversation_id):
        with self._lock:
            if not self._owned(session_id, conversation_id):
                return False
            del self._conversations[conversation_id]
            self._messages.pop(conversation_id, None)
            return True


def build_store(settings):
    backend = settings["DB_BACKEND"]
    if backend == "memory":
        return MemoryStore()
    if backend == "mysql":
        return MySQLStore(
            host=settings["DB_HOST"],
            port=settings["DB_PORT"],
            user=settings["DB_USER"],
            password=settings["DB_PASSWORD"],
            database=settings["DB_NAME"],
        )
    raise ValueError(f"Unknown DB_BACKEND '{backend}' (use 'mysql' or 'memory')")
