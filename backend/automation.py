from __future__ import annotations

import asyncio
import hashlib
import mimetypes
import os
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import aiosqlite
import httpx

from broadcaster import manager
from bunkr import BunkrAdapter, BunkrError, BunkrItem, is_bunkr_url
from config import settings
from database import get_setting
from storage import parse_storage_roots


VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
MAX_URLS = 20


async def _fetchone(db: aiosqlite.Connection, query: str, params: tuple = ()):
    async with db.execute(query, params) as cursor:
        return await cursor.fetchone()


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def safe_name(value: str | None, fallback: str = "Sem album") -> str:
    text = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", str(value or "")).strip(" .")
    text = re.sub(r"\s+", " ", text)[:100].strip(" .")
    if not text:
        text = fallback
    if text.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(?:COM|LPT)[1-9]", text.upper()):
        text = f"_{text}"
    return text


def validate_url(value: str) -> str:
    parsed = urlparse(str(value or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("A URL deve usar http ou https")
    return value.strip()


def telegram_album_name(caption: str | None, grouped_id: int | None = None) -> tuple[str, str, bool]:
    text = (caption or "").strip()
    match = re.search(r"#album\s+(.+?)(?:\s+-|\s+#|\n|$)", text, flags=re.IGNORECASE)
    if match:
        return safe_name(match.group(1)), "explicit_tag", False
    if text:
        first_line = next((line.strip(" #") for line in text.splitlines() if line.strip()), "")
        if first_line:
            return safe_name(first_line), "caption", False
    return safe_name(f"album-{grouped_id}" if grouped_id else "Sem album"), "fallback", True


class AutomationService:
    def __init__(self, db_path: str | Path | None = None, adapter: BunkrAdapter | None = None) -> None:
        self.db_path = Path(db_path or settings.db_path)
        self.adapter = adapter or BunkrAdapter()

    async def enqueue(self, urls: list[str]) -> list[int]:
        if not urls or len(urls) > MAX_URLS:
            raise ValueError(f"Informe entre 1 e {MAX_URLS} URLs")
        ids: list[int] = []
        for raw in urls:
            url = validate_url(raw)
            if is_bunkr_url(url):
                items = await self.adapter.list_items(url)
                title = await self.adapter.album_title(url)
                album_id = await self._ensure_album("bunkr", url, title or "Bunkr sem nome", "page_title" if title else "fallback", not bool(title))
                for item in items:
                    ids.append(await self._ensure_task(album_id, "bunkr", item.original_url, item.item_id, item.name, item.media_type, item.size_bytes))
            else:
                parsed = urlparse(url)
                name = Path(parsed.path).stem or "download"
                album_id = await self._ensure_album("direct", url, safe_name(name, "Downloads"), "url", True)
                item_key = parsed.path or url
                ids.append(await self._ensure_task(album_id, "direct", url, item_key, Path(parsed.path).name or "download.bin", None, 0))
        return ids

    async def create_monitor(self, url: str, interval_seconds: int = 3600) -> int:
        url = validate_url(url)
        if not is_bunkr_url(url):
            raise ValueError("O monitoramento exige uma URL de álbum Bunkr")
        seconds = max(60, int(interval_seconds))
        next_check = datetime.now(UTC) + timedelta(seconds=seconds)
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                """INSERT INTO automation_monitors(url, interval_seconds, next_check_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(url) DO UPDATE SET active = 1, interval_seconds = excluded.interval_seconds,
                   next_check_at = excluded.next_check_at""",
                (url, seconds, next_check.isoformat()),
            )
            await db.commit()
            if cur.lastrowid:
                return int(cur.lastrowid)
            row = await _fetchone(db, "SELECT id FROM automation_monitors WHERE url = ?", (url,))
            return int(row[0])

    async def check_monitor(self, monitor_id: int) -> dict:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            row = await _fetchone(db, "SELECT * FROM automation_monitors WHERE id = ?", (monitor_id,))
        if not row:
            raise ValueError("Monitoramento não encontrado")
        try:
            items = await self.adapter.list_items(row["url"])
            title = await self.adapter.album_title(row["url"])
            album_id = await self._ensure_album("bunkr", row["url"], title or "Bunkr sem nome", "page_title" if title else "fallback", not bool(title))
            new_count = 0
            for item in items:
                before = await self._task_id(album_id, item.item_id)
                await self._ensure_task(album_id, "bunkr", item.original_url, item.item_id, item.name, item.media_type, item.size_bytes)
                if before is None:
                    new_count += 1
            next_check = datetime.now(UTC) + timedelta(seconds=int(row["interval_seconds"]))
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""UPDATE automation_monitors SET last_checked_at = ?, next_check_at = ?,
                    found_count = ?, new_count = ?, last_error = NULL WHERE id = ?""",
                    (now_iso(), next_check.isoformat(), len(items), new_count, monitor_id))
                await db.commit()
            return {"id": monitor_id, "found_count": len(items), "new_count": new_count}
        except Exception as exc:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("UPDATE automation_monitors SET last_error = ? WHERE id = ?", (str(exc)[:1000], monitor_id))
                await db.commit()
            raise

    async def list_tasks(self, limit: int = 50) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            rows = await db.execute_fetchall("""SELECT t.*, a.album_name, a.local_path FROM automation_tasks t
                JOIN automation_albums a ON a.id = t.album_id ORDER BY t.created_at DESC LIMIT ?""", (max(1, min(limit, 200)),))
            return [dict(row) for row in rows]

    async def list_albums(self, query: str | None = None, limit: int = 50) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if query:
                rows = await db.execute_fetchall("SELECT * FROM automation_albums WHERE album_name LIKE ? ORDER BY updated_at DESC LIMIT ?", (f"%{query}%", max(1, min(limit, 200))))
            else:
                rows = await db.execute_fetchall("SELECT * FROM automation_albums ORDER BY updated_at DESC LIMIT ?", (max(1, min(limit, 200)),))
            result = []
            for row in rows:
                item = dict(row)
                task = await _fetchone(db, "SELECT COUNT(*) AS total, SUM(status = 'completed') AS done FROM automation_tasks WHERE album_id = ?", (row["id"],))
                item["total_count"] = int(task["total"] or 0)
                item["completed_count"] = int(task["done"] or 0)
                result.append(item)
            return result

    async def album(self, album_id: int) -> dict | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            row = await _fetchone(db, "SELECT * FROM automation_albums WHERE id = ?", (album_id,))
            if not row:
                return None
            result = dict(row)
            result["files"] = [dict(item) for item in await db.execute_fetchall("SELECT * FROM automation_tasks WHERE album_id = ? ORDER BY id", (album_id,))]
            return result

    async def rename_album(self, album_id: int, name: str) -> dict:
        new_name = safe_name(name)
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            row = await _fetchone(db, "SELECT * FROM automation_albums WHERE id = ?", (album_id,))
        if not row:
            raise ValueError("Álbum não encontrado")
        old_path = Path(row["local_path"]) if row["local_path"] else None
        new_path = None
        if old_path and old_path.exists():
            new_path = old_path.parent / new_name
            if new_path != old_path:
                new_path = self._unique_directory(new_path)
                shutil.move(str(old_path), str(new_path))
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE automation_albums SET album_name = ?, name_source = 'manual', review_required = 0, local_path = ?, updated_at = ? WHERE id = ?", (new_name, str(new_path or old_path or ""), now_iso(), album_id))
            await db.commit()
        return await self.album(album_id) or {}

    async def list_monitors(self) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            return [dict(row) for row in await db.execute_fetchall("SELECT * FROM automation_monitors ORDER BY created_at DESC")]

    async def set_monitor_active(self, monitor_id: int, active: bool) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE automation_monitors SET active = ? WHERE id = ?", (1 if active else 0, monitor_id))
            await db.commit()

    async def cancel_task(self, task_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE automation_tasks SET status = 'cancelled' WHERE id = ? AND status IN ('pending', 'retrying')", (task_id,))
            await db.commit()

    async def status(self) -> dict:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            task_rows = await db.execute_fetchall("SELECT status, COUNT(*) AS count FROM automation_tasks GROUP BY status")
            monitors = await _fetchone(db, "SELECT COUNT(*) AS count FROM automation_monitors WHERE active = 1")
            albums = await _fetchone(db, "SELECT COUNT(*) AS count FROM automation_albums")
            return {"tasks": {row["status"]: row["count"] for row in task_rows}, "active_monitors": int(monitors["count"]), "albums": int(albums["count"])}

    async def recover(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE automation_tasks SET status = 'pending', error_message = COALESCE(error_message, 'Recuperada após reinício') WHERE status = 'running'")
            await db.commit()

    async def run_once(self) -> bool:
        task = await self._claim_task()
        if not task:
            return False
        try:
            await self._process_task(task)
        except Exception as exc:
            attempts = int(task["attempts"])
            status = "failed" if attempts >= int(task["max_attempts"]) else "retrying"
            next_at = (datetime.now(UTC) + timedelta(seconds=min(300, 2**attempts * 5))).isoformat()
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("UPDATE automation_tasks SET status = ?, error_message = ?, next_attempt_at = ? WHERE id = ?", (status, str(exc)[:1000], next_at, task["id"]))
                await db.execute("UPDATE automation_albums SET status = 'failed', error_message = ?, updated_at = ? WHERE id = ?", (str(exc)[:1000], now_iso(), task["album_id"]))
                await db.commit()
            await manager.emit_log(None, "error", f"Automation task {task['id']} failed: {exc}")
        return True

    async def monitor_once(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            rows = await db.execute_fetchall("SELECT id FROM automation_monitors WHERE active = 1 AND (next_check_at IS NULL OR next_check_at <= ?)", (now_iso(),))
        for row in rows:
            try:
                await self.check_monitor(int(row[0]))
            except Exception:
                continue

    async def worker_loop(self, stop_event: asyncio.Event) -> None:
        await self.recover()
        monitor_elapsed = 0
        while not stop_event.is_set():
            did_work = await self.run_once()
            monitor_elapsed += 1
            if monitor_elapsed >= max(1, settings.automation_monitor_seconds // max(1, settings.automation_poll_seconds)):
                await self.monitor_once()
                monitor_elapsed = 0
            if not did_work:
                await asyncio.sleep(max(1, settings.automation_poll_seconds))

    async def _ensure_album(self, source_type: str, source_url: str, name: str, source: str, review: bool) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute("""INSERT INTO automation_albums(source_type, source_url, album_name, name_source, review_required)
                VALUES (?, ?, ?, ?, ?) ON CONFLICT(source_type, source_url) DO UPDATE SET album_name = excluded.album_name,
                name_source = excluded.name_source, review_required = excluded.review_required, updated_at = ?""",
                (source_type, source_url, safe_name(name), source, 1 if review else 0, now_iso()))
            await db.commit()
            if cur.lastrowid:
                return int(cur.lastrowid)
            row = await _fetchone(db, "SELECT id FROM automation_albums WHERE source_type = ? AND source_url = ?", (source_type, source_url))
            return int(row[0])

    async def _ensure_task(self, album_id: int, source_type: str, source_url: str, item_key: str, name: str, media_type: str | None, size: int) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute("""INSERT INTO automation_tasks(album_id, source_type, source_url, item_key, item_url, file_name, media_type, size_bytes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(album_id, item_key) DO NOTHING""",
                (album_id, source_type, source_url, item_key, source_url, safe_name(name, "download.bin"), media_type, size))
            await db.execute("UPDATE automation_albums SET total_count = (SELECT COUNT(*) FROM automation_tasks WHERE album_id = ?), updated_at = ? WHERE id = ?", (album_id, now_iso(), album_id))
            await db.commit()
            if cur.lastrowid:
                return int(cur.lastrowid)
            row = await _fetchone(db, "SELECT id FROM automation_tasks WHERE album_id = ? AND item_key = ?", (album_id, item_key))
            return int(row[0])

    async def _task_id(self, album_id: int, item_key: str) -> int | None:
        async with aiosqlite.connect(self.db_path) as db:
            row = await _fetchone(db, "SELECT id FROM automation_tasks WHERE album_id = ? AND item_key = ?", (album_id, item_key))
            return int(row[0]) if row else None

    async def _claim_task(self):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            row = await _fetchone(db, "SELECT * FROM automation_tasks WHERE status IN ('pending', 'retrying') AND (next_attempt_at IS NULL OR next_attempt_at <= ?) ORDER BY created_at LIMIT 1", (now_iso(),))
            if not row:
                return None
            await db.execute("UPDATE automation_tasks SET status = 'running', attempts = attempts + 1, started_at = ? WHERE id = ?", (now_iso(), row["id"]))
            await db.commit()
            return await _fetchone(db, "SELECT * FROM automation_tasks WHERE id = ?", (row["id"],))

    async def _process_task(self, task) -> None:
        album = await self.album(int(task["album_id"]))
        if not album:
            raise ValueError("Álbum da tarefa não encontrado")
        url = task["item_url"]
        name = task["file_name"] or "download.bin"
        if task["source_type"] == "bunkr":
            item = await self.adapter.resolve_item(url)
            url, name = item.download_url, item.name
        root = await self._storage_root()
        staging = root / ".harrier-staging" / "automation" / str(task["id"])
        staging.mkdir(parents=True, exist_ok=True)
        target = staging / safe_name(name, "download.bin")
        partial = target.with_suffix(target.suffix + ".part")
        async with httpx.AsyncClient(timeout=120, follow_redirects=True, headers={"User-Agent": "Harrier/1.0"}) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                with partial.open("wb") as handle:
                    async for chunk in response.aiter_bytes():
                        handle.write(chunk)
        partial.replace(target)
        digest = self._sha256(target)
        async with aiosqlite.connect(self.db_path) as db:
            duplicate = await _fetchone(db, "SELECT id FROM automation_tasks WHERE sha256 = ? AND status = 'completed'", (digest,))
        if duplicate:
            target.unlink(missing_ok=True)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("UPDATE automation_tasks SET status = 'completed', sha256 = ?, completed_at = ?, file_path = (SELECT file_path FROM automation_tasks WHERE id = ?) WHERE id = ?", (digest, now_iso(), duplicate[0], task["id"]))
                await db.commit()
            return
        final_dir = root / ("Bunkr" if task["source_type"] == "bunkr" else "Direct") / safe_name(album["album_name"], "Sem album")
        final_dir.mkdir(parents=True, exist_ok=True)
        final = self._unique_file(final_dir / safe_name(name, "download.bin"))
        shutil.move(str(target), str(final))
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE automation_tasks SET status = 'completed', sha256 = ?, file_path = ?, size_bytes = ?, completed_at = ?, error_message = NULL WHERE id = ?", (digest, str(final), final.stat().st_size, now_iso(), task["id"]))
            await db.execute("""UPDATE automation_albums SET completed_count = (SELECT COUNT(*) FROM automation_tasks WHERE album_id = ? AND status = 'completed'),
                status = CASE WHEN NOT EXISTS (SELECT 1 FROM automation_tasks WHERE album_id = ? AND status NOT IN ('completed', 'cancelled')) THEN 'completed' ELSE 'running' END,
                local_path = ?, updated_at = ? WHERE id = ?""", (task["album_id"], task["album_id"], str(final_dir), now_iso(), task["album_id"]))
            await db.commit()
        await manager.emit_file_downloaded(None, final.name, final.stat().st_size, album["album_name"])

    async def _storage_root(self) -> Path:
        primary = await get_setting("download_dir", settings.download_dir)
        roots = parse_storage_roots(await get_setting("download_dirs"), primary)
        if not roots:
            raise RuntimeError("Nenhum diretório de download configurado")
        for raw in roots:
            path = Path(raw)
            path.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(path).free > 64 * 1024 * 1024:
                return path
        raise RuntimeError("Nenhum diretório possui espaço livre suficiente")

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _unique_file(path: Path) -> Path:
        if not path.exists():
            return path
        for index in range(1, 10000):
            candidate = path.with_name(f"{path.stem}__{index}{path.suffix}")
            if not candidate.exists():
                return candidate
        raise RuntimeError("Não foi possível gerar nome único para o arquivo")

    @staticmethod
    def _unique_directory(path: Path) -> Path:
        if not path.exists():
            return path
        for index in range(1, 10000):
            candidate = path.with_name(f"{path.name}__{index}")
            if not candidate.exists():
                return candidate
        raise RuntimeError("Não foi possível gerar nome único para a pasta")
