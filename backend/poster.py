import asyncio
import hashlib
import re
from pathlib import Path

from telethon.errors import FloodWaitError
from telethon.tl import types

from auth import get_authenticated_client
from broadcaster import manager
from database import (
    find_album_repost,
    find_media_repost,
    get_job,
    get_job_media_for_repost,
    get_albums_by_ids,
    record_album_repost,
    record_media_repost,
)


def _normalize_destination(target: str) -> str:
    cleaned = (target or "").strip()
    cleaned = re.sub(r"^https?://", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.removeprefix("www.")
    if cleaned.startswith("telegram.me/"):
        cleaned = cleaned[len("telegram.me/"):]
    elif cleaned.startswith("t.me/"):
        cleaned = cleaned[len("t.me/"):]
    cleaned = cleaned.strip("/")
    parts = [part for part in cleaned.split("/") if part]
    if len(parts) >= 2 and parts[0] == "c" and parts[1].isdigit():
        return f"-100{parts[1]}"
    if parts and not parts[0].startswith(("+", "joinchat")):
        return parts[0]
    return cleaned


async def _resolve_destination(client, destination: str):
    normalized = _normalize_destination(destination)
    stripped = normalized.lstrip("-")
    if stripped.isdigit():
        candidates = [normalized, int(normalized)]
        if stripped.startswith("100") and len(stripped) > 3:
            candidates.append(int(stripped[3:]))
        else:
            candidates += [int(f"-100{stripped}"), int(stripped)]
    else:
        candidates = [destination, normalized, normalized.lstrip("@")]

    for candidate in candidates:
        if not candidate:
            continue
        try:
            return await client.get_entity(candidate)
        except Exception:
            continue
    raise ValueError(f"Could not resolve destination '{destination}'")


def _entity_from_dict(data: dict):
    if not isinstance(data, dict):
        return None
    class_name = data.get("_")
    cls = getattr(types, class_name, None)
    if cls is None:
        return None
    kwargs = {key: value for key, value in data.items() if key != "_"}
    try:
        return cls(**kwargs)
    except Exception:
        return None


def _restore_entities(entity_dicts: list[dict]) -> list:
    restored = []
    for entity_dict in entity_dicts or []:
        entity = _entity_from_dict(entity_dict)
        if entity is not None:
            restored.append(entity)
    return restored


def _album_content_hash(album: dict) -> str:
    digest = hashlib.sha256()
    digest.update((album.get("caption") or "").encode("utf-8", errors="ignore"))
    for media in album.get("media", []):
        file_path = Path(media["file_path"])
        digest.update(file_path.name.encode("utf-8", errors="ignore"))
        digest.update(str(media.get("file_size") or "").encode())
        if file_path.exists():
            with file_path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
    return digest.hexdigest()


def _media_content_hash(media: dict) -> str:
    digest = hashlib.sha256()
    digest.update(str(media.get("job_id") or "").encode("utf-8", errors="ignore"))
    digest.update(str(media.get("message_id") or "").encode("utf-8", errors="ignore"))
    digest.update(str(media.get("file_name") or "").encode("utf-8", errors="ignore"))
    digest.update(str(media.get("file_size") or "").encode("utf-8", errors="ignore"))
    digest.update(str(media.get("source_caption") or media.get("message_text") or "").encode("utf-8", errors="ignore"))

    file_path = Path(media.get("file_path") or "")
    if file_path.is_file():
        with file_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    else:
        digest.update(str(file_path).encode("utf-8", errors="ignore"))

    return digest.hexdigest()


def _album_files_and_captions(album: dict):
    media_items = album.get("media", [])
    files = []
    captions = []
    entities = []

    for media in media_items:
        file_path = Path(media["file_path"])
        if not file_path.exists():
            raise FileNotFoundError(f"Missing media file for album '{album['id']}': {file_path}")
        files.append(str(file_path))
        captions.append(media.get("source_caption") or "")
        entities.append(_restore_entities(media.get("source_caption_entities") or []))

    if not any(captions) and album.get("caption"):
        captions = [album.get("caption") or ""] + [""] * max(0, len(files) - 1)
        entities = [_restore_entities(album.get("caption_entities") or [])] + [[] for _ in files[1:]]

    return files, captions, entities


def _media_caption(media: dict) -> str:
    return media.get("source_caption") or media.get("message_text") or ""


def _media_entities(media: dict) -> list:
    return _restore_entities(media.get("source_caption_entities") or [])


def _chunked(items: list[dict], size: int) -> list[list[dict]]:
    return [items[index:index + size] for index in range(0, len(items), size)]


def _media_batches(media_items: list[dict]) -> list[list[dict]]:
    batches: list[list[dict]] = []
    current_album_id = None
    current_album: list[dict] = []

    def flush_album():
        nonlocal current_album, current_album_id
        if current_album:
            batches.extend(_chunked(current_album, 10))
            current_album = []
            current_album_id = None

    for media in media_items:
        grouped_id = media.get("album_grouped_id")
        if grouped_id:
            if current_album_id is None:
                current_album_id = grouped_id
            if grouped_id == current_album_id:
                current_album.append(media)
                continue
            flush_album()
            current_album_id = grouped_id
            current_album.append(media)
            continue

        flush_album()
        batches.append([media])

    flush_album()
    return batches


async def _send_media_batch(client, destination_entity, batch: list[dict]):
    file_paths = [Path(item.get("file_path") or "") for item in batch]
    missing = [file_path for file_path in file_paths if not file_path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing media file: {missing[0]}")

    files = [str(file_path) for file_path in file_paths]
    captions = [_media_caption(item) for item in batch]
    entities = [_media_entities(item) for item in batch]

    if len(batch) == 1:
        await client.send_file(
            destination_entity,
            files[0],
            caption=captions[0] or None,
            formatting_entities=entities[0] or None,
            parse_mode=None,
        )
        return

    await client.send_file(
        destination_entity,
        files,
        caption=captions,
        formatting_entities=entities,
        parse_mode=None,
    )


async def repost_job_media(
    job_id: str,
    destination: str | None = None,
    session_phone: str | None = None,
    interval_seconds: int = 0,
    skip_duplicates: bool = True,
    client=None,
) -> dict:
    job = await get_job(job_id)
    if not job:
        raise ValueError("Job not found")

    options = {}
    try:
        import json
        options = json.loads(job.get("options") or "{}")
    except Exception:
        options = {}

    destination_target = (destination or options.get("destination_channel") or "").strip()
    if not destination_target:
        raise ValueError("Destination channel is required to resend media")

    phone = session_phone or job.get("session_phone")
    if not phone and client is None:
        raise ValueError("A Telegram session is required to resend media")

    media_items = await get_job_media_for_repost(job_id)
    if not media_items:
        raise ValueError("No media found for this job")

    own_client = client is None
    if own_client:
        client = await get_authenticated_client(phone, receive_updates=True)

    destination_key = _normalize_destination(destination_target)
    posted = 0
    skipped = 0
    failed = 0
    missing = 0
    results = []

    try:
        destination_entity = await _resolve_destination(client, destination_target)
        destination_title = getattr(destination_entity, "title", str(destination_target))
        batches = _media_batches(media_items)

        await manager.emit_log(
            job_id,
            "info",
            f"Resend check: {len(media_items)} media file(s), {len(batches)} batch(es), destination {destination_title}"
        )
        await manager.broadcast("repost_update", job_id, {
            "status": "running",
            "job_id": job_id,
            "total": len(media_items),
            "posted": posted,
            "skipped": skipped,
            "failed": failed,
            "destination": destination_title,
        })

        seen_hashes: set[str] = set()
        for batch_index, batch in enumerate(batches, start=1):
            batch_to_send = []
            batch_hashes = {}

            for media in batch:
                content_hash = _media_content_hash(media)
                batch_hashes[media["id"]] = content_hash
                is_duplicate = content_hash in seen_hashes or await find_media_repost(destination_key, content_hash)
                if skip_duplicates and is_duplicate:
                    skipped += 1
                    results.append({"media_id": media["id"], "status": "skipped_duplicate"})
                    continue
                seen_hashes.add(content_hash)
                batch_to_send.append(media)

            if not batch_to_send:
                continue

            try:
                await _send_media_batch(client, destination_entity, batch_to_send)
                for media in batch_to_send:
                    await record_media_repost(
                        media["id"],
                        job_id,
                        destination_key,
                        batch_hashes[media["id"]],
                        "posted",
                    )
                    posted += 1
                    results.append({"media_id": media["id"], "status": "posted"})
            except FloodWaitError as e:
                wait = e.seconds + 5
                await manager.emit_log(job_id, "warning", f"FloodWait while resending: sleeping {wait}s...")
                await manager.broadcast("repost_update", job_id, {
                    "status": "waiting",
                    "job_id": job_id,
                    "message": f"FloodWait: sleeping {wait}s",
                    "wait_seconds": wait,
                })
                await asyncio.sleep(wait)
                await _send_media_batch(client, destination_entity, batch_to_send)
                for media in batch_to_send:
                    await record_media_repost(
                        media["id"],
                        job_id,
                        destination_key,
                        batch_hashes[media["id"]],
                        "posted",
                    )
                    posted += 1
                    results.append({"media_id": media["id"], "status": "posted"})
            except FileNotFoundError as e:
                failed += len(batch_to_send)
                missing += len(batch_to_send)
                for media in batch_to_send:
                    results.append({"media_id": media["id"], "status": "missing", "error": str(e)})
                await manager.emit_log(job_id, "warning", str(e))
            except Exception as e:
                failed += len(batch_to_send)
                for media in batch_to_send:
                    await record_media_repost(
                        media["id"],
                        job_id,
                        destination_key,
                        batch_hashes[media["id"]],
                        "failed",
                        str(e),
                    )
                    results.append({"media_id": media["id"], "status": "failed", "error": str(e)})
                await manager.emit_log(job_id, "warning", f"Resend batch {batch_index}/{len(batches)} failed: {e}")

            if batch_index % 10 == 0 or batch_index == len(batches):
                await manager.emit_log(
                    job_id,
                    "info",
                    f"Resend progress: {posted} posted, {skipped} skipped, {failed} failed"
                )
                await manager.broadcast("repost_update", job_id, {
                    "status": "progress",
                    "job_id": job_id,
                    "index": batch_index,
                    "total_batches": len(batches),
                    "total": len(media_items),
                    "posted": posted,
                    "skipped": skipped,
                    "failed": failed,
                })

            if interval_seconds > 0 and batch_index < len(batches):
                await asyncio.sleep(interval_seconds)

        summary = {
            "status": "completed",
            "job_id": job_id,
            "posted": posted,
            "skipped": skipped,
            "failed": failed,
            "missing": missing,
            "total": len(media_items),
            "results": results,
        }
        await manager.broadcast("repost_update", job_id, summary)
        await manager.emit_notification(
            "Media resend complete",
            f"{posted} posted, {skipped} skipped, {failed} failed",
            "success" if failed == 0 else "warning",
        )
        return summary
    finally:
        if own_client:
            await client.disconnect()


async def repost_albums(
    album_ids: list[str],
    destination: str,
    session_phone: str | None = None,
    interval_seconds: int = 0,
    skip_duplicates: bool = True,
) -> dict:
    albums = await get_albums_by_ids(album_ids)
    if not albums:
        raise ValueError("No albums found for reposting")

    phone = session_phone or albums[0].get("session_phone")
    if not phone:
        raise ValueError("A Telegram session is required to repost albums")

    client = await get_authenticated_client(phone, receive_updates=True)
    posted = 0
    skipped = 0
    failed = 0
    results = []

    try:
        destination_key = _normalize_destination(destination)
        destination_entity = await _resolve_destination(client, destination)
        destination_title = getattr(destination_entity, "title", str(destination))

        await manager.broadcast("repost_update", None, {
            "status": "running",
            "total": len(albums),
            "posted": posted,
            "skipped": skipped,
            "failed": failed,
            "destination": destination_title,
        })

        for index, album in enumerate(albums, start=1):
            content_hash = _album_content_hash(album)

            if skip_duplicates and await find_album_repost(destination_key, content_hash):
                skipped += 1
                results.append({"album_id": album["id"], "status": "skipped_duplicate"})
                await manager.broadcast("repost_update", None, {
                    "status": "skipped_duplicate",
                    "album_id": album["id"],
                    "album_name": album.get("album_name"),
                    "index": index,
                    "total": len(albums),
                    "posted": posted,
                    "skipped": skipped,
                    "failed": failed,
                })
                continue

            try:
                files, captions, entities = _album_files_and_captions(album)
                await manager.broadcast("repost_update", None, {
                    "status": "posting",
                    "album_id": album["id"],
                    "album_name": album.get("album_name"),
                    "message": f"Posting album {index}/{len(albums)}",
                    "index": index,
                    "total": len(albums),
                })

                await client.send_file(
                    destination_entity,
                    files,
                    caption=captions,
                    formatting_entities=entities,
                    parse_mode=None,
                )
                await record_album_repost(album["id"], destination_key, content_hash, "posted")
                posted += 1
                results.append({"album_id": album["id"], "status": "posted"})
            except FloodWaitError as e:
                wait = e.seconds + 5
                await manager.broadcast("repost_update", None, {
                    "status": "waiting",
                    "album_id": album["id"],
                    "message": f"FloodWait: sleeping {wait}s",
                    "wait_seconds": wait,
                })
                await asyncio.sleep(wait)
                files, captions, entities = _album_files_and_captions(album)
                await client.send_file(
                    destination_entity,
                    files,
                    caption=captions,
                    formatting_entities=entities,
                    parse_mode=None,
                )
                await record_album_repost(album["id"], destination_key, content_hash, "posted")
                posted += 1
                results.append({"album_id": album["id"], "status": "posted"})
            except Exception as e:
                failed += 1
                await record_album_repost(album["id"], destination_key, content_hash, "failed", str(e))
                results.append({"album_id": album["id"], "status": "failed", "error": str(e)})
                await manager.broadcast("repost_update", None, {
                    "status": "failed",
                    "album_id": album["id"],
                    "album_name": album.get("album_name"),
                    "error": str(e),
                    "posted": posted,
                    "skipped": skipped,
                    "failed": failed,
                })

            await manager.broadcast("repost_update", None, {
                "status": "progress",
                "album_id": album["id"],
                "album_name": album.get("album_name"),
                "index": index,
                "total": len(albums),
                "posted": posted,
                "skipped": skipped,
                "failed": failed,
            })

            if interval_seconds > 0 and index < len(albums):
                await manager.broadcast("repost_update", None, {
                    "status": "scheduled_wait",
                    "message": f"Waiting {interval_seconds}s before next album",
                    "wait_seconds": interval_seconds,
                })
                await asyncio.sleep(interval_seconds)

        summary = {
            "status": "completed",
            "posted": posted,
            "skipped": skipped,
            "failed": failed,
            "total": len(albums),
            "results": results,
        }
        await manager.broadcast("repost_update", None, summary)
        await manager.emit_notification(
            "Album repost complete",
            f"{posted} posted, {skipped} skipped, {failed} failed",
            "success" if failed == 0 else "warning",
        )
        return summary
    finally:
        await client.disconnect()
