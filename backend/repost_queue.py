from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiosqlite
from telethon.errors import FloodWaitError

from auth import get_authenticated_client
from broadcaster import manager
from config import settings
from database import (
    find_media_repost,
    get_repost_task_media,
    get_setting,
    record_media_repost,
)
from poster import _media_content_hash, _normalize_destination, _resolve_destination, _send_media_batch
from storage import parse_storage_roots


BACKOFF_SECONDS = (30, 120, 300)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _safe_under_roots(path: Path, roots: list[Path]) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    for root in roots:
        try:
            resolved.relative_to(root.resolve())
            return True
        except (ValueError, OSError):
            continue
    return False


class RepostQueueService:
    def __init__(self, db_path: str | Path | None = None, poll_seconds: float = 1.0) -> None:
        self.db_path = Path(db_path or settings.db_path)
        self.poll_seconds = max(0.1, float(poll_seconds))

    async def recover(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """UPDATE repost_tasks SET status = 'retrying', next_attempt_at = ?,
                   last_error = COALESCE(last_error, 'Recovered after restart')
                   WHERE status IN ('posting', 'cleanup_pending')""",
                (_now(),),
            )
            await db.commit()

    async def _claim(self):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("BEGIN IMMEDIATE")
            async with db.execute(
                """SELECT * FROM repost_tasks
                   WHERE status IN ('pending', 'retrying', 'cleanup_pending')
                     AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                   ORDER BY created_at, id LIMIT 1""",
                (_now(),),
            ) as cursor:
                row = await cursor.fetchone()
            if not row:
                await db.commit()
                return None
            await db.execute(
                "UPDATE repost_tasks SET status = 'posting', attempts = attempts + 1, started_at = ? WHERE id = ?",
                (_now(), row["id"]),
            )
            await db.commit()
            return dict(row)

    async def run_once(self) -> bool:
        task = await self._claim()
        if not task:
            return False
        try:
            await self._publish(task)
        except Exception as exc:
            await self._retry_or_fail(task, exc)
        return True

    async def _publish(self, task: dict) -> None:
        persisted, items = await get_repost_task_media(int(task["id"]))
        if not persisted or not items:
            raise ValueError("Repost task has no media")

        destination_key = _normalize_destination(task["destination"])
        to_send = []
        hashes: dict[int, str] = {}
        for item in items:
            content_hash = item.get("queued_content_hash") or _media_content_hash(item)
            hashes[int(item["id"])] = content_hash
            if not item.get("queued_content_hash"):
                async with aiosqlite.connect(self.db_path) as db:
                    await db.execute(
                        "UPDATE repost_task_items SET content_hash = ? WHERE task_id = ? AND media_id = ?",
                        (content_hash, task["id"], item["id"]),
                    )
                    await db.commit()
            if await find_media_repost(destination_key, content_hash):
                continue
            if not Path(item.get("file_path") or "").is_file():
                raise FileNotFoundError(f"Missing queued media: {item.get('file_name') or item['id']}")
            to_send.append(item)

        if task.get("status") == "cleanup_pending":
            to_send = []

        client = None
        posted = 0
        if to_send:
            client = await get_authenticated_client(task["session_phone"], receive_updates=True)
            try:
                entity = await _resolve_destination(client, task["destination"])
                try:
                    await _send_media_batch(client, entity, to_send)
                except FloodWaitError as exc:
                    await manager.emit_log(task["job_id"], "warning", f"FloodWait: waiting {exc.seconds}s")
                    await asyncio.sleep(exc.seconds + 1)
                    await _send_media_batch(client, entity, to_send)
                for item in to_send:
                    await record_media_repost(
                        int(item["id"]), task["job_id"], destination_key,
                        hashes[int(item["id"])], "posted",
                    )
                    posted += 1
            finally:
                await client.disconnect()

        cleanup_errors = await self._cleanup(items)
        if cleanup_errors:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "UPDATE repost_tasks SET status = 'cleanup_pending', posted_count = ?, last_error = ?, next_attempt_at = ? WHERE id = ?",
                    (posted, cleanup_errors[0][:1000], (datetime.now(UTC) + timedelta(seconds=30)).isoformat(), task["id"]),
                )
                await db.commit()
            return

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """UPDATE repost_tasks SET status = 'completed', posted_count = ?, last_error = NULL,
                   completed_at = ?, next_attempt_at = NULL WHERE id = ?""",
                (posted, _now(), task["id"]),
            )
            await db.commit()
        await manager.broadcast("repost_update", task["job_id"], {
            "status": "completed", "task_id": task["id"], "posted": posted,
        })

    async def _cleanup(self, items: list[dict]) -> list[str]:
        primary = await get_setting("download_dir") or settings.download_dir
        roots = [Path(root) for root in parse_storage_roots(await get_setting("download_dirs"), primary)]
        errors = []
        for item in items:
            file_path = Path(item.get("file_path") or "")
            if not file_path.exists():
                continue
            if not _safe_under_roots(file_path, roots):
                errors.append(f"Refusing to delete outside configured storage: {file_path}")
                continue
            try:
                parent = file_path.parent
                file_path.unlink()
                async with aiosqlite.connect(self.db_path) as db:
                    await db.execute(
                        "UPDATE media SET file_path = NULL, local_deleted_at = ? WHERE id = ?",
                        (_now(), item["id"]),
                    )
                    await db.commit()
                try:
                    if parent.exists() and not any(parent.iterdir()) and _safe_under_roots(parent, roots):
                        parent.rmdir()
                except OSError:
                    pass
            except OSError as exc:
                errors.append(str(exc))
        return errors

    async def _retry_or_fail(self, task: dict, exc: Exception) -> None:
        attempts = int(task.get("attempts", 0)) + 1
        max_attempts = int(task.get("max_attempts", 4))
        if attempts >= max_attempts:
            status = "failed"
            next_at = None
        else:
            status = "retrying"
            delay = BACKOFF_SECONDS[min(attempts - 1, len(BACKOFF_SECONDS) - 1)]
            next_at = (datetime.now(UTC) + timedelta(seconds=delay)).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE repost_tasks SET status = ?, last_error = ?, next_attempt_at = ? WHERE id = ?",
                (status, str(exc)[:1000], next_at, task["id"]),
            )
            await db.commit()
        await manager.emit_log(task["job_id"], "error" if status == "failed" else "warning", f"Repost {status}: {exc}")
        await manager.broadcast("repost_update", task["job_id"], {
            "status": status, "task_id": task["id"], "attempts": attempts, "error": str(exc),
        })

    async def worker_loop(self, stop_event: asyncio.Event) -> None:
        await self.recover()
        while not stop_event.is_set():
            if not await self.run_once():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=self.poll_seconds)
                except TimeoutError:
                    pass
