from pathlib import Path

import aiosqlite
import pytest

import database
import repost_queue
from repost_queue import RepostQueueService


class FakeClient:
    async def disconnect(self):
        return None


@pytest.fixture()
def queue_db(tmp_path, monkeypatch):
    db_path = tmp_path / "queue.db"
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    monkeypatch.setattr(database.settings, "db_path", str(db_path))
    monkeypatch.setattr(database.settings, "download_dir", str(downloads))
    return db_path, downloads


@pytest.mark.asyncio
async def test_queue_posts_records_and_deletes_file(queue_db, monkeypatch):
    db_path, downloads = queue_db
    await database.init_db()
    await database.create_job("job", "source", {}, "+5511")
    media_file = downloads / "photo.jpg"
    media_file.write_bytes(b"photo-content")
    media_id = await database.insert_media("job", 10, {
        "file_path": str(media_file), "file_name": media_file.name,
        "file_size": media_file.stat().st_size, "file_type": "photo",
        "source_caption": "caption", "source_caption_entities": [],
    })
    task_id = await database.enqueue_repost_task("job", "@destination", "+5511", "message:10", [media_id])

    sent = []
    monkeypatch.setattr(repost_queue, "get_authenticated_client", lambda *a, **k: _async(FakeClient()))
    monkeypatch.setattr(repost_queue, "_resolve_destination", lambda *a, **k: _async(object()))
    monkeypatch.setattr(repost_queue, "_send_media_batch", lambda client, entity, items: _append(sent, items))

    service = RepostQueueService(db_path, poll_seconds=0.1)
    assert await service.run_once() is True
    assert len(sent) == 1
    assert not media_file.exists()
    tasks = await database.list_repost_tasks("job")
    assert tasks[0]["id"] == task_id
    assert tasks[0]["status"] == "completed"
    async with aiosqlite.connect(db_path) as db:
        row = await (await db.execute("SELECT file_path, local_deleted_at FROM media WHERE id = ?", (media_id,))).fetchone()
    assert row[0] is None
    assert row[1]


@pytest.mark.asyncio
async def test_missing_file_is_retried_without_failing_scrape(queue_db):
    db_path, _ = queue_db
    await database.init_db()
    await database.create_job("job", "source", {}, "+5511")
    media_id = await database.insert_media("job", 11, {
        "file_path": "missing.jpg", "file_name": "missing.jpg", "file_type": "photo",
    })
    await database.enqueue_repost_task("job", "@destination", "+5511", "message:11", [media_id])
    service = RepostQueueService(db_path, poll_seconds=0.1)
    assert await service.run_once() is True
    tasks = await database.list_repost_tasks("job")
    assert tasks[0]["status"] == "retrying"
    job = await database.get_job("job")
    assert job["status"] == "pending"


@pytest.mark.asyncio
async def test_enqueue_is_idempotent_and_recovery_requeues_interrupted_task(queue_db):
    db_path, downloads = queue_db
    await database.init_db()
    await database.create_job("job", "source", {}, "+5511")
    media_file = downloads / "one.bin"
    media_file.write_bytes(b"one")
    media_id = await database.insert_media("job", 12, {
        "file_path": str(media_file), "file_name": "one.bin", "file_type": "document",
    })
    first = await database.enqueue_repost_task("job", "@destination", "+5511", "message:12", [media_id])
    second = await database.enqueue_repost_task("job", "@destination", "+5511", "message:12", [media_id])
    assert first == second
    async with aiosqlite.connect(db_path) as db:
        await db.execute("UPDATE repost_tasks SET status = 'posting' WHERE id = ?", (first,))
        await db.commit()
    await RepostQueueService(db_path).recover()
    tasks = await database.list_repost_tasks("job")
    assert tasks[0]["status"] == "retrying"


@pytest.mark.asyncio
async def test_cleanup_refuses_files_outside_configured_storage(queue_db):
    db_path, _ = queue_db
    await database.init_db()
    outside = db_path.parent / "outside.bin"
    outside.write_bytes(b"keep")
    errors = await RepostQueueService(db_path)._cleanup([{"id": 999, "file_path": str(outside)}])
    assert errors
    assert outside.exists()


async def _async(value):
    return value


async def _append(target, items):
    target.append(items)
