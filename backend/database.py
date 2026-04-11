import aiosqlite
import json
from datetime import datetime
from config import settings


async def get_db():
    return await aiosqlite.connect(settings.db_path)


async def init_db():
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT UNIQUE,
                session_string TEXT,
                display_name TEXT,
                username TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z')
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                channel_target TEXT NOT NULL,
                channel_title TEXT,
                channel_id INTEGER,
                is_forum INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                progress_messages INTEGER DEFAULT 0,
                progress_media INTEGER DEFAULT 0,
                total_messages INTEGER DEFAULT 0,
                watermark INTEGER DEFAULT 0,
                options TEXT DEFAULT '{}',
                error_message TEXT,
                session_phone TEXT,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                started_at TEXT,
                completed_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                tg_topic_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                UNIQUE(job_id, tg_topic_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                tg_message_id INTEGER NOT NULL,
                tg_sender_id INTEGER,
                sender_name TEXT,
                topic_id INTEGER,
                topic_title TEXT,
                text TEXT,
                date TEXT,
                has_media INTEGER DEFAULT 0,
                media_type TEXT,
                views INTEGER DEFAULT 0,
                forwards INTEGER DEFAULT 0,
                reactions TEXT DEFAULT '{}',
                UNIQUE(job_id, tg_message_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                message_id INTEGER NOT NULL,
                file_path TEXT,
                file_name TEXT,
                file_size INTEGER DEFAULT 0,
                file_type TEXT,
                mime_type TEXT,
                width INTEGER,
                height INTEGER,
                duration INTEGER,
                metadata TEXT DEFAULT '{}',
                downloaded_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z')
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings_store (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        try:
            await db.execute("ALTER TABLE messages ADD COLUMN reactions TEXT DEFAULT '{}'")
        except Exception:
            pass
        await db.commit()


async def get_setting(key: str, default=None):
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute("SELECT value FROM settings_store WHERE key = ?", (key,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else default


async def set_setting(key: str, value: str):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            "INSERT OR REPLACE INTO settings_store (key, value) VALUES (?, ?)",
            (key, value)
        )
        await db.commit()


async def create_job(job_id: str, channel_target: str, options: dict, session_phone: str):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """INSERT INTO jobs (id, channel_target, options, session_phone, status)
               VALUES (?, ?, ?, ?, 'pending')""",
            (job_id, channel_target, json.dumps(options), session_phone)
        )
        await db.commit()


async def get_job(job_id: str) -> dict | None:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def list_jobs() -> list[dict]:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM jobs ORDER BY created_at DESC") as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


async def update_job(job_id: str, **kwargs):
    if not kwargs:
        return
    set_clause = ", ".join(f"{k} = ?" for k in kwargs)
    values = list(kwargs.values()) + [job_id]
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(f"UPDATE jobs SET {set_clause} WHERE id = ?", values)
        await db.commit()


async def delete_job(job_id: str):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("DELETE FROM media WHERE job_id = ?", (job_id,))
        await db.execute("DELETE FROM messages WHERE job_id = ?", (job_id,))
        await db.execute("DELETE FROM topics WHERE job_id = ?", (job_id,))
        await db.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        await db.commit()


async def upsert_topic(job_id: str, tg_topic_id: int, title: str):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            "INSERT OR IGNORE INTO topics (job_id, tg_topic_id, title) VALUES (?, ?, ?)",
            (job_id, tg_topic_id, title)
        )
        await db.commit()


async def insert_message(job_id: str, data: dict):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """INSERT OR IGNORE INTO messages
               (job_id, tg_message_id, tg_sender_id, sender_name, topic_id, topic_title,
                text, date, has_media, media_type, views, forwards, reactions)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                job_id,
                data.get("tg_message_id"),
                data.get("tg_sender_id"),
                data.get("sender_name"),
                data.get("topic_id"),
                data.get("topic_title"),
                data.get("text"),
                data.get("date"),
                data.get("has_media", 0),
                data.get("media_type"),
                data.get("views", 0),
                data.get("forwards", 0),
                json.dumps(data.get("reactions", {})),
            )
        )
        await db.commit()


async def insert_media(job_id: str, message_id: int, data: dict):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """INSERT INTO media
               (job_id, message_id, file_path, file_name, file_size, file_type,
                mime_type, width, height, duration, metadata)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                job_id,
                message_id,
                data.get("file_path"),
                data.get("file_name"),
                data.get("file_size", 0),
                data.get("file_type"),
                data.get("mime_type"),
                data.get("width"),
                data.get("height"),
                data.get("duration"),
                json.dumps(data.get("metadata", {})),
            )
        )
        await db.commit()


async def get_messages(job_id: str, page: int = 1, per_page: int = 50,
                       topic_filter: str = None, media_only: bool = False) -> dict:
    offset = (page - 1) * per_page
    conditions = ["job_id = ?"]
    params = [job_id]
    if topic_filter:
        conditions.append("topic_title = ?")
        params.append(topic_filter)
    if media_only:
        conditions.append("has_media = 1")
    where = " AND ".join(conditions)

    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"SELECT COUNT(*) FROM messages WHERE {where}", params
        ) as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            f"SELECT * FROM messages WHERE {where} ORDER BY date DESC LIMIT ? OFFSET ?",
            params + [per_page, offset]
        ) as cur:
            rows = await cur.fetchall()
        return {"total": total, "items": [dict(r) for r in rows]}


async def get_media(job_id: str, page: int = 1, per_page: int = 50) -> dict:
    offset = (page - 1) * per_page
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT COUNT(*) FROM media WHERE job_id = ?", (job_id,)
        ) as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT * FROM media WHERE job_id = ? ORDER BY downloaded_at DESC LIMIT ? OFFSET ?",
            (job_id, per_page, offset)
        ) as cur:
            rows = await cur.fetchall()
        return {"total": total, "items": [dict(r) for r in rows]}


async def get_topics_for_job(job_id: str) -> list[dict]:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM topics WHERE job_id = ?", (job_id,)
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


async def get_session(phone: str) -> dict | None:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM sessions WHERE phone = ?", (phone,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def list_sessions() -> list[dict]:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM sessions ORDER BY created_at DESC") as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


async def upsert_session(phone: str, session_string: str, display_name: str, username: str):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """INSERT OR REPLACE INTO sessions (phone, session_string, display_name, username, is_active)
               VALUES (?, ?, ?, ?, 1)""",
            (phone, session_string, display_name, username)
        )
        await db.commit()


async def delete_session(phone: str):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("DELETE FROM sessions WHERE phone = ?", (phone,))
        await db.commit()
