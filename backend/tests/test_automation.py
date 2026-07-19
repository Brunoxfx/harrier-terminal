from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
import pytest_asyncio
import aiosqlite

import database
from automation import AutomationService, safe_name, telegram_album_name
from bunkr import BunkrItem
from scraper import _finalize_telegram_album_paths


class FakeBunkr:
    async def list_items(self, url):
        return [BunkrItem("one", "photo.jpg", "photo", 10, "https://cdn.test/photo.jpg", "https://bunkr.si/f/one")]

    async def album_title(self, url):
        return "Album Test"

    async def resolve_item(self, url):
        return BunkrItem("one", "photo.jpg", "photo", 10, "https://cdn.test/photo.jpg", url)


@pytest_asyncio.fixture()
async def service(tmp_path, monkeypatch):
    monkeypatch.setattr(database.settings, "db_path", str(tmp_path / "harrier.db"))
    monkeypatch.setattr(database.settings, "download_dir", str(tmp_path / "downloads"))
    await database.init_db()
    return AutomationService(tmp_path / "harrier.db", FakeBunkr())


def test_names_are_safe_and_album_fallbacks():
    assert safe_name("CON") == "_CON"
    assert ".." not in safe_name("../album")
    assert telegram_album_name("#album Minha Colecao") == ("Minha Colecao", "explicit_tag", False)
    assert telegram_album_name("")[-1] is True


@pytest.mark.asyncio
async def test_enqueue_direct_url_creates_persistent_task(service):
    ids = await service.enqueue(["https://example.test/foto.jpg"])
    assert len(ids) == 1
    tasks = await service.list_tasks()
    albums = await service.list_albums()
    assert tasks[0]["status"] == "pending"
    assert albums[0]["source_type"] == "direct"
    assert albums[0]["review_required"] == 1


@pytest.mark.asyncio
async def test_bunkr_enqueue_and_monitor_do_not_duplicate_items(service):
    first = await service.enqueue(["https://bunkr.si/a/demo"])
    second = await service.enqueue(["https://bunkr.si/a/demo"])
    monitor_id = await service.create_monitor("https://bunkr.si/a/demo", 60)
    result = await service.check_monitor(monitor_id)
    tasks = await service.list_tasks()
    assert len(first) == 1
    assert len(second) == 1
    assert result["new_count"] == 0
    assert len(tasks) == 1
    assert tasks[0]["album_name"] == "Album Test"


@pytest.mark.asyncio
async def test_rename_album_updates_review_state(service, tmp_path):
    task_id = (await service.enqueue(["https://example.test/a.jpg"]))[0]
    task = (await service.list_tasks())[0]
    album = await service.album(task["album_id"])
    folder = tmp_path / "old"
    folder.mkdir()
    async with aiosqlite.connect(tmp_path / "harrier.db") as db:
        await db.execute("UPDATE automation_albums SET local_path = ? WHERE id = ?", (str(folder), album["id"]))
        await db.commit()
    renamed = await service.rename_album(album["id"], "New Album")
    assert renamed["album_name"] == "New Album"
    assert renamed["review_required"] == 0
    assert Path(renamed["local_path"]).exists()


@pytest.mark.asyncio
async def test_worker_downloads_to_album_folder(service, tmp_path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = b"small test media"
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/album.jpg"
        await service.enqueue([url])
        assert await service.run_once()
        task = (await service.list_tasks())[0]
        assert task["status"] == "completed"
        assert Path(task["file_path"]).exists()
        assert "Direct" in Path(task["file_path"]).parts
        assert not list((tmp_path / "downloads" / ".harrier-staging").rglob("*.part"))
    finally:
        server.shutdown()
        thread.join(timeout=2)


@pytest.mark.asyncio
async def test_telegram_staging_is_finalized_under_album(service, tmp_path):
    staging = tmp_path / "downloads" / "Channel" / ".harrier-staging" / "telegram" / "job-1"
    staging.mkdir(parents=True)
    file_path = staging / "photo.jpg"
    file_path.write_bytes(b"photo")
    await database.insert_media("job-1", 1, {"file_path": str(file_path), "file_name": "photo.jpg", "album_id": "job-1:9", "album_grouped_id": 9})
    await database.upsert_album("job-1", 9, {"id": "job-1:9", "caption": "#album Colecao", "first_media_path": str(file_path)})
    moved = await _finalize_telegram_album_paths("job-1")
    final_path = Path(moved[str(file_path)])
    assert final_path.parent.name == "Colecao"
    assert final_path.exists()
