import aiosqlite
import json
import re
from datetime import datetime
from config import settings


async def get_db():
    return await aiosqlite.connect(settings.db_path)


async def init_db():
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("PRAGMA journal_mode = WAL")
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
            CREATE TABLE IF NOT EXISTS albums (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                grouped_id INTEGER NOT NULL,
                caption TEXT,
                caption_entities TEXT DEFAULT '[]',
                album_name TEXT,
                first_media_path TEXT,
                source_date TEXT,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                updated_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                UNIQUE(job_id, grouped_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS album_reposts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                album_id TEXT NOT NULL,
                destination TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                status TEXT DEFAULT 'posted',
                error_message TEXT,
                reposted_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                UNIQUE(destination, content_hash)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS media_reposts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                media_id INTEGER NOT NULL,
                job_id TEXT NOT NULL,
                destination TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                status TEXT DEFAULT 'posted',
                error_message TEXT,
                reposted_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                UNIQUE(destination, content_hash)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS repost_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                destination TEXT NOT NULL,
                session_phone TEXT NOT NULL,
                batch_key TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 4,
                next_attempt_at TEXT,
                last_error TEXT,
                posted_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                started_at TEXT,
                completed_at TEXT,
                UNIQUE(job_id, destination, batch_key)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS repost_task_items (
                task_id INTEGER NOT NULL,
                media_id INTEGER NOT NULL,
                item_order INTEGER NOT NULL DEFAULT 0,
                content_hash TEXT,
                PRIMARY KEY(task_id, media_id),
                FOREIGN KEY(task_id) REFERENCES repost_tasks(id),
                FOREIGN KEY(media_id) REFERENCES media(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings_store (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS automation_albums (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                source_url TEXT NOT NULL,
                album_name TEXT NOT NULL,
                name_source TEXT NOT NULL DEFAULT 'fallback',
                review_required INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'queued',
                local_path TEXT,
                total_count INTEGER NOT NULL DEFAULT 0,
                completed_count INTEGER NOT NULL DEFAULT 0,
                error_message TEXT,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                updated_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                UNIQUE(source_type, source_url)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS automation_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                album_id INTEGER NOT NULL,
                source_type TEXT NOT NULL,
                source_url TEXT NOT NULL,
                item_key TEXT NOT NULL,
                item_url TEXT NOT NULL,
                file_name TEXT,
                media_type TEXT,
                size_bytes INTEGER DEFAULT 0,
                sha256 TEXT,
                file_path TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3,
                next_attempt_at TEXT,
                error_message TEXT,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'),
                started_at TEXT,
                completed_at TEXT,
                UNIQUE(album_id, item_key),
                FOREIGN KEY(album_id) REFERENCES automation_albums(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS automation_monitors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE,
                active INTEGER NOT NULL DEFAULT 1,
                interval_seconds INTEGER NOT NULL DEFAULT 3600,
                next_check_at TEXT,
                last_checked_at TEXT,
                found_count INTEGER NOT NULL DEFAULT 0,
                new_count INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z')
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_automation_tasks_status ON automation_tasks(status, next_attempt_at)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_automation_albums_status ON automation_albums(status, review_required)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_repost_tasks_status ON repost_tasks(status, next_attempt_at)")
        try:
            await db.execute("ALTER TABLE messages ADD COLUMN reactions TEXT DEFAULT '{}'")
        except Exception:
            pass
        for statement in (
            "ALTER TABLE media ADD COLUMN album_id TEXT",
            "ALTER TABLE media ADD COLUMN album_grouped_id INTEGER",
            "ALTER TABLE media ADD COLUMN album_index INTEGER",
            "ALTER TABLE media ADD COLUMN source_caption TEXT",
            "ALTER TABLE media ADD COLUMN source_caption_entities TEXT DEFAULT '[]'",
            "ALTER TABLE media ADD COLUMN source_date TEXT",
            "ALTER TABLE media ADD COLUMN local_deleted_at TEXT",
        ):
            try:
                await db.execute(statement)
            except Exception:
                pass
        await db.commit()


def extract_album_name(caption: str | None) -> str | None:
    if not caption:
        return None
    match = re.search(r"#album\s+(.+?)(?:\s+-|\s+#|\n|$)", caption, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    hashtag = re.search(r"#([A-Za-z0-9_\-]+)", caption)
    return hashtag.group(1) if hashtag else None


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
        await db.execute("DELETE FROM repost_task_items WHERE task_id IN (SELECT id FROM repost_tasks WHERE job_id = ?)", (job_id,))
        await db.execute("DELETE FROM repost_tasks WHERE job_id = ?", (job_id,))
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
        async with db.execute(
            "SELECT id FROM media WHERE job_id = ? AND message_id = ? ORDER BY id LIMIT 1",
            (job_id, message_id),
        ) as cursor:
            existing = await cursor.fetchone()
        if existing:
            await db.execute(
                """UPDATE media SET file_path=?, file_name=?, file_size=?, file_type=?,
                   mime_type=?, width=?, height=?, duration=?, album_id=?, album_grouped_id=?,
                   album_index=?, source_caption=?, source_caption_entities=?, source_date=?,
                   local_deleted_at=NULL WHERE id=?""",
                (
                    data.get("file_path"), data.get("file_name"), data.get("file_size", 0),
                    data.get("file_type"), data.get("mime_type"), data.get("width"),
                    data.get("height"), data.get("duration"), data.get("album_id"),
                    data.get("album_grouped_id"), data.get("album_index"),
                    data.get("source_caption"), json.dumps(data.get("source_caption_entities", [])),
                    data.get("source_date"), existing[0],
                ),
            )
            await db.commit()
            return int(existing[0])
        cur = await db.execute(
            """INSERT INTO media
               (job_id, message_id, file_path, file_name, file_size, file_type,
                mime_type, width, height, duration, metadata, album_id,
                album_grouped_id, album_index, source_caption,
                source_caption_entities, source_date)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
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
                data.get("album_id"),
                data.get("album_grouped_id"),
                data.get("album_index"),
                data.get("source_caption"),
                json.dumps(data.get("source_caption_entities", [])),
                data.get("source_date"),
            )
        )
        await db.commit()
        async with db.execute(
            "SELECT id FROM media WHERE job_id = ? AND message_id = ?",
            (job_id, message_id),
        ) as cursor:
            row = await cursor.fetchone()
        return int(row[0])


async def upsert_album(job_id: str, grouped_id: int, data: dict):
    album_id = data.get("id") or f"{job_id}:{grouped_id}"
    caption = data.get("caption") or ""
    first_line = next((line.strip(" #") for line in caption.splitlines() if line.strip()), "")
    album_name = data.get("album_name") or extract_album_name(caption) or first_line or f"album-{grouped_id}"
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """INSERT INTO albums
               (id, job_id, grouped_id, caption, caption_entities, album_name,
                first_media_path, source_date)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                caption = CASE
                    WHEN excluded.caption IS NOT NULL AND excluded.caption != '' THEN excluded.caption
                    ELSE albums.caption
                END,
                caption_entities = CASE
                    WHEN excluded.caption_entities IS NOT NULL AND excluded.caption_entities != '[]' THEN excluded.caption_entities
                    ELSE albums.caption_entities
                END,
                album_name = COALESCE(excluded.album_name, albums.album_name),
                first_media_path = COALESCE(albums.first_media_path, excluded.first_media_path),
                source_date = COALESCE(albums.source_date, excluded.source_date),
                updated_at = strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z'""",
            (
                album_id,
                job_id,
                grouped_id,
                caption,
                json.dumps(data.get("caption_entities", [])),
                album_name,
                data.get("first_media_path"),
                data.get("source_date"),
            )
        )
        await db.commit()
    return album_id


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


async def get_job_media_for_repost(job_id: str) -> list[dict]:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT
                m.*,
                msg.text AS message_text,
                msg.date AS message_date,
                msg.topic_title AS message_topic_title
            FROM media m
            LEFT JOIN messages msg ON msg.job_id = m.job_id AND msg.tg_message_id = m.message_id
            WHERE m.job_id = ?
            ORDER BY m.message_id ASC, m.id ASC
            """,
            (job_id,),
        ) as cur:
            rows = await cur.fetchall()

    items = [dict(row) for row in rows]
    for item in items:
        _decode_json_field(item, "metadata", {})
        _decode_json_field(item, "source_caption_entities", [])
    return items


def _decode_json_field(row: dict, key: str, fallback):
    try:
        row[key] = json.loads(row.get(key) or "")
    except Exception:
        row[key] = fallback


async def list_albums_aggregate(
    job_ids: list[str] | None = None,
    artist: str | None = None,
    limit: int = 50,
) -> list[dict]:
    conditions = ["1 = 1"]
    params: list = []

    if job_ids:
        placeholders = ",".join("?" for _ in job_ids)
        conditions.append(f"a.job_id IN ({placeholders})")
        params.extend(job_ids)

    if artist:
        like = f"%{artist}%"
        conditions.append("(a.caption LIKE ? OR a.album_name LIKE ? OR j.channel_title LIKE ? OR j.channel_target LIKE ?)")
        params.extend([like, like, like, like])

    where = " AND ".join(conditions)
    params.append(max(1, min(int(limit or 50), 500)))

    normalized_limit = max(1, min(int(limit or 50), 500))

    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"""
            SELECT
                a.*,
                j.channel_title,
                j.channel_target,
                j.session_phone,
                COUNT(m.id) AS media_count,
                MIN(m.file_path) AS first_media_path_from_media,
                MAX(r.reposted_at) AS last_reposted_at
            FROM albums a
            JOIN jobs j ON j.id = a.job_id
            LEFT JOIN media m ON m.album_id = a.id
            LEFT JOIN album_reposts r ON r.album_id = a.id AND r.status = 'posted'
            WHERE {where}
            GROUP BY a.id
            ORDER BY COALESCE(a.source_date, a.created_at) DESC
            LIMIT ?
            """,
            params,
        ) as cur:
            rows = await cur.fetchall()

    result = []
    for row in rows:
        item = dict(row)
        _decode_json_field(item, "caption_entities", [])
        if not item.get("first_media_path"):
            item["first_media_path"] = item.get("first_media_path_from_media")
        item["source_type"] = "telegram_album"
        result.append(item)

    inferred = await list_inferred_albums_aggregate(job_ids, artist, normalized_limit)
    combined = result + inferred
    combined.sort(key=lambda item: item.get("source_date") or item.get("created_at") or "", reverse=True)
    return combined[:normalized_limit]


async def list_inferred_albums_aggregate(
    job_ids: list[str] | None = None,
    artist: str | None = None,
    limit: int = 50,
) -> list[dict]:
    conditions = ["m.album_id IS NULL"]
    params: list = []
    if job_ids:
        placeholders = ",".join("?" for _ in job_ids)
        conditions.append(f"m.job_id IN ({placeholders})")
        params.extend(job_ids)
    where = " AND ".join(conditions)

    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"""
            SELECT
                m.*,
                msg.text AS message_text,
                msg.date AS message_date,
                j.channel_title,
                j.channel_target,
                j.session_phone
            FROM media m
            JOIN (
                SELECT job_id, message_id, MAX(id) AS media_row_id
                FROM media
                GROUP BY job_id, message_id
            ) latest ON latest.media_row_id = m.id
            LEFT JOIN messages msg ON msg.job_id = m.job_id AND msg.tg_message_id = m.message_id
            JOIN jobs j ON j.id = m.job_id
            WHERE {where}
            ORDER BY m.job_id, m.message_id ASC, m.id ASC
            """,
            params,
        ) as cur:
            rows = [dict(row) for row in await cur.fetchall()]

    artist_lower = artist.lower() if artist else None
    inferred: list[dict] = []
    current = None

    for row in rows:
        caption = row.get("source_caption") or row.get("message_text") or ""
        has_caption = bool(caption.strip())
        same_job = current and current["job_id"] == row["job_id"]

        if has_caption:
            if current:
                inferred.append(current)
                if len(inferred) >= limit:
                    break
            matches = not artist_lower or artist_lower in caption.lower()
            current = None
            if matches:
                source_date = row.get("source_date") or row.get("message_date") or row.get("downloaded_at")
                current = {
                    "id": f"inferred:{row['job_id']}:{row['message_id']}",
                    "job_id": row["job_id"],
                    "grouped_id": None,
                    "caption": caption,
                    "caption_entities": [],
                    "album_name": extract_album_name(caption) or caption.splitlines()[0][:48],
                    "first_media_path": row.get("file_path"),
                    "source_date": source_date,
                    "created_at": row.get("downloaded_at"),
                    "updated_at": row.get("downloaded_at"),
                    "channel_title": row.get("channel_title"),
                    "channel_target": row.get("channel_target"),
                    "session_phone": row.get("session_phone"),
                    "media_count": 1,
                    "first_media_path_from_media": row.get("file_path"),
                    "last_reposted_at": None,
                    "source_type": "caption_group",
                }
        elif current and same_job:
            current["media_count"] += 1
        elif current:
            inferred.append(current)
            if len(inferred) >= limit:
                break
            current = None

    if current and len(inferred) < limit:
        inferred.append(current)

    inferred.sort(key=lambda item: item.get("source_date") or item.get("created_at") or "", reverse=True)
    return inferred[:limit]


async def get_album(album_id: str) -> dict | None:
    if album_id.startswith("inferred:"):
        return await get_inferred_album(album_id)

    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT a.*, j.channel_title, j.channel_target, j.session_phone
            FROM albums a
            JOIN jobs j ON j.id = a.job_id
            WHERE a.id = ?
            """,
            (album_id,),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return None
        album = dict(row)
        _decode_json_field(album, "caption_entities", [])
        album["media"] = await _get_album_media(db, album_id)
        return album


async def get_albums_by_ids(album_ids: list[str]) -> list[dict]:
    if not album_ids:
        return []
    inferred_ids = [album_id for album_id in album_ids if album_id.startswith("inferred:")]
    stored_ids = [album_id for album_id in album_ids if not album_id.startswith("inferred:")]

    albums_by_id = {}
    for album_id in inferred_ids:
        album = await get_inferred_album(album_id)
        if album:
            albums_by_id[album_id] = album

    if not stored_ids:
        return [albums_by_id[album_id] for album_id in album_ids if album_id in albums_by_id]

    placeholders = ",".join("?" for _ in stored_ids)
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"""
            SELECT a.*, j.channel_title, j.channel_target, j.session_phone
            FROM albums a
            JOIN jobs j ON j.id = a.job_id
            WHERE a.id IN ({placeholders})
            """,
            stored_ids,
        ) as cur:
            rows = await cur.fetchall()

        for row in rows:
            album = dict(row)
            _decode_json_field(album, "caption_entities", [])
            album["media"] = await _get_album_media(db, album["id"])
            albums_by_id[album["id"]] = album
        return [albums_by_id[album_id] for album_id in album_ids if album_id in albums_by_id]


async def _get_album_media(db: aiosqlite.Connection, album_id: str) -> list[dict]:
    async with db.execute(
        """
        SELECT *
        FROM media
        WHERE album_id = ?
        ORDER BY COALESCE(album_index, message_id) ASC, id ASC
        """,
        (album_id,),
    ) as cur:
        rows = await cur.fetchall()
    items = [dict(row) for row in rows]
    for item in items:
        _decode_json_field(item, "metadata", {})
        _decode_json_field(item, "source_caption_entities", [])
    return items


async def get_inferred_album(album_id: str) -> dict | None:
    try:
        _, job_id, start_message_id_raw = album_id.split(":", 2)
        start_message_id = int(start_message_id_raw)
    except ValueError:
        return None

    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT
                m.*,
                msg.text AS message_text,
                msg.date AS message_date,
                j.channel_title,
                j.channel_target,
                j.session_phone
            FROM media m
            JOIN (
                SELECT job_id, message_id, MAX(id) AS media_row_id
                FROM media
                WHERE job_id = ? AND message_id >= ?
                GROUP BY job_id, message_id
            ) latest ON latest.media_row_id = m.id
            LEFT JOIN messages msg ON msg.job_id = m.job_id AND msg.tg_message_id = m.message_id
            JOIN jobs j ON j.id = m.job_id
            WHERE m.job_id = ? AND m.album_id IS NULL
            ORDER BY m.message_id ASC, m.id ASC
            """,
            (job_id, start_message_id, job_id),
        ) as cur:
            rows = [dict(row) for row in await cur.fetchall()]

    if not rows or rows[0]["message_id"] != start_message_id:
        return None

    media = []
    caption = rows[0].get("source_caption") or rows[0].get("message_text") or ""
    for row in rows:
        row_caption = row.get("source_caption") or row.get("message_text") or ""
        if row["message_id"] != start_message_id and row_caption.strip():
            break
        item = dict(row)
        item["source_caption"] = row_caption if row["message_id"] == start_message_id else ""
        item["source_caption_entities"] = []
        _decode_json_field(item, "metadata", {})
        media.append(item)

    first = rows[0]
    source_date = first.get("source_date") or first.get("message_date") or first.get("downloaded_at")
    return {
        "id": album_id,
        "job_id": job_id,
        "grouped_id": None,
        "caption": caption,
        "caption_entities": [],
        "album_name": extract_album_name(caption) or caption.splitlines()[0][:48],
        "first_media_path": first.get("file_path"),
        "source_date": source_date,
        "created_at": first.get("downloaded_at"),
        "updated_at": first.get("downloaded_at"),
        "channel_title": first.get("channel_title"),
        "channel_target": first.get("channel_target"),
        "session_phone": first.get("session_phone"),
        "media_count": len(media),
        "last_reposted_at": None,
        "source_type": "caption_group",
        "media": media,
    }


async def find_album_repost(destination: str, content_hash: str) -> dict | None:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM album_reposts WHERE destination = ? AND content_hash = ? AND status = 'posted'",
            (destination, content_hash),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def record_album_repost(
    album_id: str,
    destination: str,
    content_hash: str,
    status: str = "posted",
    error_message: str | None = None,
):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """INSERT OR REPLACE INTO album_reposts
               (album_id, destination, content_hash, status, error_message, reposted_at)
               VALUES (?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z')""",
            (album_id, destination, content_hash, status, error_message),
        )
        await db.commit()


async def find_media_repost(destination: str, content_hash: str) -> dict | None:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM media_reposts WHERE destination = ? AND content_hash = ? AND status = 'posted'",
            (destination, content_hash),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def find_source_repost(job_id: str, message_id: int, destination: str) -> dict | None:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT r.* FROM media_reposts r
               JOIN media m ON m.id = r.media_id
               WHERE m.job_id = ? AND m.message_id = ? AND r.destination = ? AND r.status = 'posted'
               ORDER BY r.id DESC LIMIT 1""",
            (job_id, message_id, destination),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def record_media_repost(
    media_id: int,
    job_id: str,
    destination: str,
    content_hash: str,
    status: str = "posted",
    error_message: str | None = None,
):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """INSERT OR REPLACE INTO media_reposts
               (media_id, job_id, destination, content_hash, status, error_message, reposted_at)
               VALUES (?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%S', 'now') || 'Z')""",
            (media_id, job_id, destination, content_hash, status, error_message),
        )
        await db.commit()


async def enqueue_repost_task(
    job_id: str,
    destination: str,
    session_phone: str,
    batch_key: str,
    media_ids: list[int],
) -> int:
    """Persist one publishable unit. A unit is a single item or a complete Telegram album."""
    if not media_ids:
        raise ValueError("A repost task requires at least one media item")
    async with aiosqlite.connect(settings.db_path) as db:
        cur = await db.execute(
            """INSERT INTO repost_tasks(job_id, destination, session_phone, batch_key)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(job_id, destination, batch_key) DO NOTHING""",
            (job_id, destination.strip(), session_phone, batch_key),
        )
        if cur.lastrowid:
            task_id = int(cur.lastrowid)
        else:
            async with db.execute(
                "SELECT id FROM repost_tasks WHERE job_id = ? AND destination = ? AND batch_key = ?",
                (job_id, destination.strip(), batch_key),
            ) as cursor:
                row = await cursor.fetchone()
            task_id = int(row[0])
        for index, media_id in enumerate(media_ids):
            await db.execute(
                "INSERT OR IGNORE INTO repost_task_items(task_id, media_id, item_order) VALUES (?, ?, ?)",
                (task_id, int(media_id), index),
            )
        await db.commit()
        return task_id


async def list_repost_tasks(job_id: str | None = None, limit: int = 200) -> list[dict]:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        where = "WHERE t.job_id = ?" if job_id else ""
        params = (job_id, max(1, min(limit, 500))) if job_id else (max(1, min(limit, 500)),)
        rows = await db.execute_fetchall(
            f"""SELECT t.*, COUNT(i.media_id) AS item_count
                FROM repost_tasks t LEFT JOIN repost_task_items i ON i.task_id = t.id
                {where} GROUP BY t.id ORDER BY t.created_at DESC LIMIT ?""",
            params,
        )
        return [dict(row) for row in rows]


async def get_repost_task_media(task_id: int) -> tuple[dict | None, list[dict]]:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM repost_tasks WHERE id = ?", (task_id,)) as cursor:
            task_row = await cursor.fetchone()
        if not task_row:
            return None, []
        rows = await db.execute_fetchall(
            """SELECT m.*, i.content_hash AS queued_content_hash, msg.text AS message_text
               FROM repost_task_items i JOIN media m ON m.id = i.media_id
               LEFT JOIN messages msg ON msg.job_id = m.job_id AND msg.tg_message_id = m.message_id
               WHERE i.task_id = ? ORDER BY i.item_order, m.id""",
            (task_id,),
        )
        items = [dict(row) for row in rows]
        for item in items:
            _decode_json_field(item, "metadata", {})
            _decode_json_field(item, "source_caption_entities", [])
        return dict(task_row), items


async def repost_task_counts(job_id: str) -> dict[str, int]:
    async with aiosqlite.connect(settings.db_path) as db:
        rows = await db.execute_fetchall(
            "SELECT status, COUNT(*) FROM repost_tasks WHERE job_id = ? GROUP BY status",
            (job_id,),
        )
        return {str(row[0]): int(row[1]) for row in rows}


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
