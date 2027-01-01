
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

# Database location
BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE_DIR = BASE_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "assistant.db"


def get_connection():
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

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


def get_all_conversations():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                c.id,
                c.title,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON c.id = m.conversation_id
            GROUP BY c.id
            ORDER BY c.updated_at DESC
        """).fetchall()

        return [dict(row) for row in rows]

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


def get_setting(key, default=None):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT value FROM settings WHERE key = ?
        """, (key,)).fetchone()

        return row["value"] if row else default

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
        documents = connection.execute("""
            SELECT COUNT(DISTINCT json_extract(payload, '$.metadata.document_id'))
            FROM (
                SELECT 1 AS payload
            )
        """).fetchone()

        conversation_count = connection.execute("""
            SELECT COUNT(*) FROM conversations
        """).fetchone()[0]

        message_count = connection.execute("""
            SELECT COUNT(*) FROM messages
        """).fetchone()[0]

        return {
            "total_conversations": conversation_count,
            "total_messages": message_count
        }

    finally:
        connection.close()
