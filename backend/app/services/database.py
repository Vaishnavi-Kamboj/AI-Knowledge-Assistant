
import json
import sqlite3
from datetime import datetime, timedelta, timezone

from app.core.config import DATABASE_DIR, DATABASE_PATH


def get_connection():
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH, timeout=30.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute("PRAGMA journal_mode = WAL")

    return connection


def init_db():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Conversations table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New Chat',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        # Messages table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id)
                    REFERENCES conversations(id)
                    ON DELETE CASCADE
            )
        """)

        # User settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.commit()

    finally:
        connection.close()


def create_conversation(conversation_id, title="New Chat"):
    now = datetime.now(timezone.utc).isoformat()
    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO conversations (id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
        """, (conversation_id, title, now, now))

        connection.commit()

    finally:
        connection.close()


def save_message(conversation_id, role, content, sources=None):
    now = datetime.now(timezone.utc).isoformat()
    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO messages (
                conversation_id, role, content, sources, created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (conversation_id, role, content, sources, now))

        connection.execute("""
            UPDATE conversations
            SET updated_at = ?
            WHERE id = ?
        """, (now, conversation_id))

        connection.commit()

    finally:
        connection.close()


def get_conversation_by_id(conversation_id):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT
                c.id,
                c.title,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON c.id = m.conversation_id
            WHERE c.id = ?
            GROUP BY c.id
        """, (conversation_id,)).fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


def get_all_conversations():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                c.id,
                c.title,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count,
                (
                    SELECT m2.content
                    FROM messages m2
                    WHERE m2.conversation_id = c.id
                    ORDER BY m2.created_at DESC, m2.id DESC
                    LIMIT 1
                ) AS last_message,
                (
                    SELECT m2.role
                    FROM messages m2
                    WHERE m2.conversation_id = c.id
                    ORDER BY m2.created_at DESC, m2.id DESC
                    LIMIT 1
                ) AS last_role
            FROM conversations c
            LEFT JOIN messages m ON c.id = m.conversation_id
            GROUP BY c.id
            ORDER BY c.updated_at DESC
        """).fetchall()

        source_rows = connection.execute("""
            SELECT conversation_id, sources
            FROM messages
            WHERE role = 'assistant'
              AND sources IS NOT NULL
              AND sources != ''
        """).fetchall()

        doc_names_by_conv: dict[str, list[str]] = {}
        for srow in source_rows:
            cid = srow["conversation_id"]
            try:
                parsed = json.loads(srow["sources"])
            except Exception:
                continue
            if not isinstance(parsed, list):
                continue
            bucket = doc_names_by_conv.setdefault(cid, [])
            for src in parsed:
                name = None
                if isinstance(src, str):
                    name = src
                elif isinstance(src, dict):
                    name = (
                        src.get("file_name")
                        or src.get("filename")
                        or src.get("source")
                    )
                if name and name not in bucket:
                    bucket.append(name)

        conversations = []
        for row in rows:
            item = dict(row)
            item["documents"] = doc_names_by_conv.get(item["id"], [])
            if item.get("last_message"):
                item["last_message"] = str(item["last_message"]).strip()
            conversations.append(item)

        return conversations

    finally:
        connection.close()


def get_conversation_messages(conversation_id):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT id, conversation_id, role, content, sources, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC, id ASC
        """, (conversation_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def update_conversation_title(conversation_id, title):
    connection = get_connection()

    try:
        cursor = connection.execute("""
            UPDATE conversations
            SET title = ?, updated_at = ?
            WHERE id = ?
        """, (
            title,
            datetime.now(timezone.utc).isoformat(),
            conversation_id
        ))

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


def delete_conversation(conversation_id):
    connection = get_connection()

    try:
        cursor = connection.execute("""
            DELETE FROM conversations WHERE id = ?
        """, (conversation_id,))

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


def clone_conversation(source_conversation_id, new_conversation_id, title=None):
    """Create an independent copy of a conversation and its messages atomically.

    Preserves the original conversation and assigns brand-new message IDs so
    both conversations evolve independently without shared state or IDs.
    Returns None if the source conversation does not exist.
    """
    now = datetime.now(timezone.utc).isoformat()
    connection = get_connection()

    try:
        source_row = connection.execute("""
            SELECT id, title, created_at, updated_at
            FROM conversations
            WHERE id = ?
        """, (source_conversation_id,)).fetchone()

        if source_row is None:
            return None

        source_messages = connection.execute("""
            SELECT role, content, sources, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC, id ASC
        """, (source_conversation_id,)).fetchall()

        if not source_messages:
            return {"empty": True}

        if title and title.strip():
            new_title = title.strip()[:200]
        else:
            base_title = (source_row["title"] or "New Chat").strip()
            suffix = " (Copy)"
            if len(base_title) + len(suffix) > 200:
                base_title = base_title[: 200 - len(suffix)].rstrip()
            new_title = f"{base_title}{suffix}"

        connection.execute("""
            INSERT INTO conversations (id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
        """, (new_conversation_id, new_title, now, now))

        connection.executemany("""
            INSERT INTO messages (
                conversation_id, role, content, sources, created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, [
            (
                new_conversation_id,
                msg["role"],
                msg["content"],
                msg["sources"],
                msg["created_at"],
            )
            for msg in source_messages
        ])

        connection.commit()

        new_conv_row = connection.execute("""
            SELECT
                c.id,
                c.title,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON c.id = m.conversation_id
            WHERE c.id = ?
            GROUP BY c.id
        """, (new_conversation_id,)).fetchone()

        new_messages = connection.execute("""
            SELECT id, conversation_id, role, content, sources, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC, id ASC
        """, (new_conversation_id,)).fetchall()

        return {
            "empty": False,
            "conversation": dict(new_conv_row),
            "messages": [dict(m) for m in new_messages],
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def clear_all_conversations():
    connection = get_connection()

    try:
        cursor = connection.execute("DELETE FROM conversations")
        connection.commit()
        return cursor.rowcount

    finally:
        connection.close()


def get_setting(key, default=None):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT value FROM settings WHERE key = ?
        """, (key,)).fetchone()

        return row["value"] if row else default

    finally:
        connection.close()


def get_all_settings(defaults=None):
    result = dict(defaults) if defaults else {}
    connection = get_connection()

    try:
        rows = connection.execute("SELECT key, value FROM settings").fetchall()
        for row in rows:
            if not defaults or row["key"] in defaults:
                result[row["key"]] = row["value"]
        return result

    finally:
        connection.close()


def save_setting(key, value):
    now = datetime.now(timezone.utc).isoformat()
    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key)
            DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
        """, (key, value, now))

        connection.commit()

    finally:
        connection.close()


def get_dashboard_stats():
    connection = get_connection()

    try:
        conversation_count = connection.execute(
            "SELECT COUNT(*) FROM conversations"
        ).fetchone()[0]

        message_count = connection.execute(
            "SELECT COUNT(*) FROM messages"
        ).fetchone()[0]

        question_count = connection.execute(
            "SELECT COUNT(*) FROM messages WHERE role = 'user'"
        ).fetchone()[0]

        week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        chats_this_week = connection.execute(
            "SELECT COUNT(*) FROM conversations WHERE updated_at >= ?",
            (week_ago,)
        ).fetchone()[0]

        source_rows = connection.execute("""
            SELECT sources
            FROM messages
            WHERE role = 'assistant'
              AND sources IS NOT NULL
              AND sources != ''
        """).fetchall()

        total_sources = 0
        answers_with_sources = 0
        for row in source_rows:
            try:
                parsed = json.loads(row["sources"])
                if isinstance(parsed, list) and len(parsed) > 0:
                    total_sources += len(parsed)
                    answers_with_sources += 1
            except Exception:
                continue

        avg_sources = (
            round(total_sources / answers_with_sources, 1)
            if answers_with_sources > 0
            else 0.0
        )

        return {
            "total_conversations": conversation_count,
            "total_messages": message_count,
            "total_questions": question_count,
            "chats_this_week": chats_this_week,
            "avg_sources_per_answer": avg_sources,
        }

    finally:
        connection.close()
