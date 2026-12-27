"""Integration tests: MySQLStore against a REAL MySQL server.

These are skipped unless MYSQL_TEST_HOST is set. MySQL is deliberately NOT
published to the host, so run them from a container attached to the Compose
network. This also proves that Docker networking and service-name DNS work:

    docker build --target test -t cloud-chatbot-app:test .
    docker run --rm --network cloud-chatbot_chatbot-net --env-file .env \
        -e MYSQL_TEST_HOST=db cloud-chatbot-app:test \
        python -m pytest -v tests/test_mysql_integration.py

Every test uses a fresh random session id and deletes what it created.
"""

import os
import time
import uuid

import pytest

from storage import MySQLStore, NotFound, StorageError

HOST = os.environ.get("MYSQL_TEST_HOST")
pytestmark = pytest.mark.skipif(not HOST, reason="set MYSQL_TEST_HOST to run MySQL integration tests")


def make_store(**overrides):
    params = {
        "host": HOST,
        "port": int(os.environ.get("MYSQL_TEST_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "chatbot"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "chatbot"),
    }
    params.update(overrides)
    return MySQLStore(**params)


@pytest.fixture
def store():
    return make_store()


@pytest.fixture
def sid(store):
    session_id = str(uuid.uuid4())
    yield session_id
    for conv in store.list_conversations(session_id):  # clean up test data
        store.delete_conversation(session_id, conv["id"])


def count_messages(store, conversation_id):
    with store._cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM messages WHERE conversation_id = %s", (conversation_id,))
        return cur.fetchone()["n"]


def test_database_connectivity(store):
    store.ping()  # raises StorageError if MySQL is unreachable


def test_schema_exists(store):
    with store._cursor() as cur:
        cur.execute("SHOW TABLES")
        tables = {list(row.values())[0] for row in cur.fetchall()}
    assert {"conversations", "messages"} <= tables


def test_save_and_read_exchange(store, sid):
    conv = store.save_exchange(sid, None, "What is Docker?", "A container platform.", "What is Docker?")
    assert conv["title"] == "What is Docker?"
    assert store.get_conversation(sid, conv["id"])["id"] == conv["id"]

    messages = store.get_messages(sid, conv["id"])
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "What is Docker?"),
        ("assistant", "A container platform."),
    ]


def test_unicode_and_sql_text_round_trip(store, sid):
    tricky = "Robert'); DROP TABLE messages;-- 😀 नमस्ते \"quotes\" \\ backslash"
    conv = store.save_exchange(sid, None, tricky, tricky, "tricky")
    assert store.get_messages(sid, conv["id"])[0]["content"] == tricky
    store.ping()  # the table is still there: parameterized queries stopped the injection
    assert count_messages(store, conv["id"]) == 2


def test_follow_up_appends_and_moves_conversation_to_top(store, sid):
    first = store.save_exchange(sid, None, "one", "1", "first")
    time.sleep(0.01)
    store.save_exchange(sid, None, "two", "2", "second")
    time.sleep(0.01)
    store.save_exchange(sid, first["id"], "three", "3", "ignored")

    assert [c["title"] for c in store.list_conversations(sid)] == ["first", "second"]
    assert count_messages(store, first["id"]) == 4


def test_history_limit_returns_newest_messages_in_order(store, sid):
    conv = store.save_exchange(sid, None, "q1", "a1", "t")
    store.save_exchange(sid, conv["id"], "q2", "a2", "t")
    assert [m["content"] for m in store.get_messages(sid, conv["id"], limit=3)] == ["a1", "q2", "a2"]


def test_sessions_are_isolated(store, sid):
    conv = store.save_exchange(sid, None, "secret", "reply", "secret")
    other = str(uuid.uuid4())

    assert store.list_conversations(other) == []
    assert store.get_conversation(other, conv["id"]) is None
    assert store.get_messages(other, conv["id"]) == []
    assert store.delete_conversation(other, conv["id"]) is False
    with pytest.raises(NotFound):
        store.save_exchange(other, conv["id"], "hijack", "x", "x")
    assert count_messages(store, conv["id"]) == 2  # nothing was added


def test_delete_cascades_to_messages(store, sid):
    conv = store.save_exchange(sid, None, "q", "a", "t")
    assert store.delete_conversation(sid, conv["id"]) is True
    assert store.get_conversation(sid, conv["id"]) is None
    assert count_messages(store, conv["id"]) == 0  # ON DELETE CASCADE removed them


def test_wrong_password_raises_storage_error():
    with pytest.raises(StorageError):
        make_store(password="definitely-wrong").ping()


def test_unknown_host_raises_storage_error():
    with pytest.raises(StorageError):
        make_store(host="no-such-database-host").ping()
