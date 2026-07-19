import asyncio
import os
import re
import json
import shutil
import aiosqlite
import aiohttp
from datetime import datetime
from pathlib import Path
from telethon import TelegramClient, events
try:
    from telethon.tl.functions.channels import GetForumTopicsRequest
    _HAS_FORUM_TOPICS = True
except ImportError:
    _HAS_FORUM_TOPICS = False
from telethon.tl.types import (
    MessageMediaPhoto, MessageMediaDocument, MessageMediaWebPage,
    DocumentAttributeVideo, DocumentAttributeAudio, DocumentAttributeFilename,
    Channel, Chat,
)
from telethon.errors import FloodWaitError, ChannelPrivateError

from config import settings
from database import (
    update_job, insert_message, insert_media, upsert_topic,
    get_job, get_setting, upsert_album, extract_album_name, enqueue_repost_task,
    find_source_repost,
)
from broadcaster import manager
from auth import get_authenticated_client
from storage import (
    StorageFullError,
    StorageSelector,
    is_no_space_error,
    media_expected_size,
    parse_storage_roots,
)
from automation import safe_name


_job_controls: dict[str, asyncio.Event] = {}
_job_stop_flags: dict[str, bool] = {}
_flood_wait_tracker: dict[str, float] = {}


def _extract_reactions(message) -> dict:
    if not getattr(message, "reactions", None):
        return {}
    results = getattr(message.reactions, "results", [])
    out = {}
    for r in results:
        reaction = getattr(r, "reaction", None)
        count = getattr(r, "count", 0)
        if reaction is None:
            continue
        emoticon = getattr(reaction, "emoticon", None)
        if emoticon:
            out[emoticon] = count
        else:
            doc_id = getattr(reaction, "document_id", None)
            if doc_id:
                out[f"custom:{doc_id}"] = count
    return out


def _serialize_entities(entities) -> list[dict]:
    result = []
    for entity in entities or []:
        try:
            if hasattr(entity, "to_dict"):
                result.append(entity.to_dict())
        except Exception:
            continue
    return result


def _sanitize_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip().strip('.')[:64] or "_unnamed"


def _positive_int(value, default: int = 0) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def _normalize_channel_target(target: str) -> str:
    cleaned = (target or "").strip()
    cleaned = re.sub(r"^https?://", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.removeprefix("www.")

    if cleaned.startswith("telegram.me/"):
        cleaned = cleaned[len("telegram.me/"):]
    elif cleaned.startswith("t.me/"):
        cleaned = cleaned[len("t.me/"):]

    cleaned = cleaned.strip("/")
    if cleaned.startswith("s/"):
        cleaned = cleaned[2:]

    parts = [p for p in cleaned.split("/") if p]
    if len(parts) >= 2 and parts[0] == "c" and parts[1].isdigit():
        return f"-100{parts[1]}"
    if parts and not parts[0].startswith(("+", "joinchat")):
        return parts[0]
    return cleaned


async def _resolve_channel_entity(client: TelegramClient, target: str, job_id: str, label: str):
    normalized_target = _normalize_channel_target(target)
    stripped = normalized_target.lstrip('-')
    is_numeric = stripped.isdigit()
    entity = None

    if not is_numeric:
        candidates = []
        for candidate in (target, normalized_target, normalized_target.lstrip('@')):
            if candidate and candidate not in candidates:
                candidates.append(candidate)

        for candidate in candidates:
            try:
                entity = await client.get_entity(candidate)
                break
            except Exception:
                continue
    else:
        candidates = [normalized_target, int(normalized_target)]
        if stripped.startswith("100") and len(stripped) > 3:
            candidates.append(int(stripped[3:]))
        else:
            candidates += [int(f"-100{stripped}"), int(stripped)]
        for candidate in candidates:
            try:
                entity = await client.get_entity(candidate)
                break
            except Exception:
                continue

        if entity is None:
            await manager.emit_log(job_id, "info", f"Direct {label} lookup failed - fetching dialogs to resolve channel...")
            try:
                target_marked = int(normalized_target)
                inner_id = int(stripped[3:]) if stripped.startswith("100") and len(stripped) > 3 else int(stripped)
                dialogs = await client.get_dialogs(limit=5000)
                await manager.emit_log(
                    job_id, "info",
                    f"Fetched {len(dialogs)} dialogs, looking for {label} id={target_marked} / inner={inner_id}"
                )
                for d in dialogs:
                    eid = getattr(d.entity, "id", None)
                    if d.id == target_marked or eid == inner_id:
                        entity = d.entity
                        await manager.emit_log(job_id, "info", f"Resolved {label} via dialogs: {getattr(entity, 'title', entity)}")
                        break
                if entity is None:
                    await manager.emit_log(job_id, "warning", f"{label.title()} channel not found in dialogs - are you a member?")
            except Exception as e:
                await manager.emit_log(job_id, "warning", f"{label.title()} dialog fetch error: {e}")

    if entity is None:
        raise ValueError(f"Could not resolve {label} channel '{target}'. Try using the @username or invite link instead.")
    return entity


def _get_media_type(media) -> str | None:
    if isinstance(media, MessageMediaPhoto):
        return "photo"
    if isinstance(media, MessageMediaDocument):
        doc = media.document
        for attr in doc.attributes:
            if isinstance(attr, DocumentAttributeVideo):
                return "video"
            if isinstance(attr, DocumentAttributeAudio):
                return "audio"
        return "document"
    return None


def _get_doc_attributes(media) -> dict:
    result = {}
    if not isinstance(media, MessageMediaDocument):
        return result
    doc = media.document
    result["mime_type"] = doc.mime_type
    result["file_size"] = doc.size
    for attr in doc.attributes:
        if isinstance(attr, DocumentAttributeVideo):
            result["width"] = attr.w
            result["height"] = attr.h
            result["duration"] = attr.duration
        elif isinstance(attr, DocumentAttributeAudio):
            result["duration"] = attr.duration
        elif isinstance(attr, DocumentAttributeFilename):
            result["file_name"] = attr.file_name
    return result


async def _download_media_with_storage_rotation(
    message,
    storage_selector: StorageSelector,
    topic_title: str | None,
    job_id: str,
) -> str | None:
    expected_size = media_expected_size(message)

    while True:
        dl_dir = storage_selector.get_download_dir(topic_title, expected_size)
        try:
            staging_dir = dl_dir / ".harrier-staging" / "telegram" / job_id
            staging_dir.mkdir(parents=True, exist_ok=True)
            return await message.download_media(file=str(staging_dir) + os.sep)
        except Exception as e:
            if not is_no_space_error(e):
                raise
            storage_selector.mark_full(dl_dir)
            await manager.emit_log(
                job_id,
                "warning",
                f"Storage full at {dl_dir}. Trying the next configured location..."
            )


async def _finalize_telegram_album_paths(job_id: str) -> dict[str, str]:
    """Move successful Telegram media out of staging into album folders."""
    moved: dict[str, str] = {}
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            """SELECT m.id, m.file_path, m.file_name, m.album_id, a.grouped_id, a.album_name
               FROM media m LEFT JOIN albums a ON a.id = m.album_id
               WHERE m.job_id = ? AND m.file_path IS NOT NULL""",
            (job_id,),
        )
        for row in rows:
            source = Path(row["file_path"])
            if not source.exists():
                continue
            parts = list(source.parts)
            if ".harrier-staging" not in parts:
                continue
            base = Path(*parts[:parts.index(".harrier-staging")])
            if row["album_id"]:
                album_name = row["album_name"] or f"album-{row['grouped_id']}"
                destination_dir = base / safe_name(album_name)
            else:
                destination_dir = base / "Sem album"
            destination_dir.mkdir(parents=True, exist_ok=True)
            target = destination_dir / safe_name(row["file_name"] or source.name, source.name)
            if target.exists() and target.resolve() != source.resolve():
                index = 1
                while target.exists():
                    target = destination_dir / f"{source.stem}__{index}{source.suffix}"
                    index += 1
            if target.resolve() != source.resolve():
                shutil.move(str(source), str(target))
            await db.execute("UPDATE media SET file_path = ?, file_name = ? WHERE id = ?", (str(target), target.name, row["id"]))
            moved[str(source)] = str(target)
        await db.commit()
    return moved


async def _enqueue_downloaded_batch(
    job_id: str,
    destination: str,
    phone: str,
    batch_key: str,
    media_ids: list[int],
) -> int | None:
    if not destination or not media_ids:
        return None
    await _finalize_telegram_album_paths(job_id)
    task_id = await enqueue_repost_task(job_id, destination, phone, batch_key, media_ids)
    await manager.emit_log(job_id, "info", f"Queued repost task {task_id} ({len(media_ids)} media)")
    await manager.broadcast("repost_update", job_id, {
        "status": "pending", "task_id": task_id, "item_count": len(media_ids),
    })
    return task_id


async def _send_webhook(keywords: list[str], msg_text: str | None, webhook_url: str | None, channel_title: str = ""):
    if not keywords or not msg_text or not webhook_url:
        return
    matched = any(kw.lower() in msg_text.lower() for kw in keywords if kw)
    if not matched:
        return
    source = f" from **{channel_title}**" if channel_title else ""
    body = f"**Keyword match{source}:**\n{msg_text[:500]}"
    payload = {"content": body, "text": body}
    try:
        async with aiohttp.ClientSession() as session:
            await session.post(webhook_url, json=payload, timeout=aiohttp.ClientTimeout(total=5))
    except Exception:
        pass


async def _send_downloaded_media_to_destination(
    client: TelegramClient,
    job_id: str,
    destination_target: str,
    downloaded_items: list[dict],
):
    if not destination_target:
        return
    if not downloaded_items:
        await manager.emit_log(job_id, "info", "No newly downloaded media to send to destination channel")
        return

    await manager.emit_log(job_id, "info", f"Resolving destination channel: {destination_target}")
    destination = await _resolve_channel_entity(client, destination_target, job_id, "destination")
    destination_title = getattr(destination, "title", str(getattr(destination, "id", destination_target)))

    await manager.emit_log(
        job_id, "info",
        f"Sending {len(downloaded_items)} media file(s) to destination: {destination_title}"
    )

    batches: list[list[dict]] = []
    album_indexes: dict[int, int] = {}
    for item in downloaded_items:
        grouped_id = item.get("grouped_id")
        if grouped_id:
            if grouped_id not in album_indexes:
                album_indexes[grouped_id] = len(batches)
                batches.append([])
            batches[album_indexes[grouped_id]].append(item)
        else:
            batches.append([item])

    sent_count = 0
    for batch in batches:
        if _job_stop_flags.get(job_id):
            await manager.emit_log(job_id, "warning", "Destination sending stopped by user")
            break

        file_paths = [Path(item["file_path"]) for item in batch]
        missing = [file_path for file_path in file_paths if not file_path.exists()]
        if missing:
            await manager.emit_log(job_id, "warning", f"Skipping media batch with missing file: {missing[0]}")
            continue

        captions = [item.get("caption") or "" for item in batch]
        entities = [item.get("entities") or [] for item in batch]
        caption = captions if len(batch) > 1 else (captions[0] or None)
        formatting_entities = entities if len(batch) > 1 else (entities[0] or None)

        try:
            await client.send_file(
                destination,
                [str(file_path) for file_path in file_paths] if len(batch) > 1 else str(file_paths[0]),
                caption=caption,
                formatting_entities=formatting_entities,
                parse_mode=None,
            )
            sent_count += len(batch)
            if sent_count % 5 == 0:
                await manager.emit_log(job_id, "info", f"Sent {sent_count}/{len(downloaded_items)} media file(s)")
        except FloodWaitError as e:
            wait = e.seconds + 5
            await manager.emit_log(job_id, "warning", f"FloodWait while sending: sleeping {wait}s...")
            await asyncio.sleep(wait)
            await client.send_file(
                destination,
                [str(file_path) for file_path in file_paths] if len(batch) > 1 else str(file_paths[0]),
                caption=caption,
                formatting_entities=formatting_entities,
                parse_mode=None,
            )
            sent_count += len(batch)
        except Exception as e:
            batch_name = file_paths[0].name if len(batch) == 1 else f"album {batch[0].get('grouped_id')}"
            raise RuntimeError(f"Failed to send '{batch_name}' to destination channel: {e}") from e

    await manager.emit_log(
        job_id, "info",
        f"Destination send complete: {sent_count}/{len(downloaded_items)} media file(s) sent"
    )


async def run_scraper(job_id: str):
    job = await get_job(job_id)
    if not job:
        return

    options = json.loads(job.get("options") or "{}")
    phone = job["session_phone"]
    channel_target = job["channel_target"]
    download_media_flag = options.get("download_media", True)
    scrape_text = options.get("scrape_text", True)
    message_limit = _positive_int(options.get("message_limit"), 0)
    media_limit = _positive_int(options.get("media_limit"), 0)
    send_to_destination = bool(options.get("send_to_destination", False))
    destination_channel = (options.get("destination_channel") or "").strip()
    continuous = options.get("continuous", False)
    continuous_interval = int(options.get("continuous_interval", 300))
    if send_to_destination and (not download_media_flag or not destination_channel):
        await update_job(job_id, status="failed", error_message="Automatic repost requires media download and a destination channel")
        await manager.emit_job_update(job_id, {"status": "failed", "error": "Destination channel is required"})
        return
    keywords_raw = await get_setting("webhook_keywords", settings.webhook_keywords)
    keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()] if keywords_raw else []
    webhook_url = await get_setting("webhook_url", settings.webhook_url)

    _job_controls[job_id] = asyncio.Event()
    _job_controls[job_id].set()
    _job_stop_flags[job_id] = False

    await update_job(
        job_id,
        status="running",
        started_at=datetime.utcnow().isoformat() + "Z",
    )
    await manager.emit_job_update(job_id, {"status": "running"})
    await manager.emit_log(job_id, "info", f"Connecting to Telegram as {phone}...")

    try:
        client: TelegramClient = await get_authenticated_client(phone, receive_updates=True)
    except Exception as e:
        await update_job(job_id, status="failed", error_message=str(e))
        await manager.emit_job_update(job_id, {"status": "failed", "error": str(e)})
        await manager.emit_log(job_id, "error", f"Auth failed: {e}")
        return

    try:
        await manager.emit_log(job_id, "info", f"Resolving channel: {channel_target}")
        entity = None
        stripped = channel_target.lstrip('-')
        is_numeric = stripped.isdigit()

        if not is_numeric:
            try:
                entity = await client.get_entity(channel_target.lstrip('@'))
            except Exception:
                pass
        else:
            candidates = [channel_target, int(channel_target)]
            if stripped.startswith("100") and len(stripped) > 3:
                candidates.append(int(stripped[3:]))
            else:
                candidates += [int(f"-100{stripped}"), int(stripped)]
            for candidate in candidates:
                try:
                    entity = await client.get_entity(candidate)
                    break
                except Exception:
                    continue

            if entity is None:
                await manager.emit_log(job_id, "info", "Direct lookup failed — fetching dialogs to resolve channel...")
                try:
                    target_marked = int(channel_target)
                    inner_id = int(stripped[3:]) if stripped.startswith("100") and len(stripped) > 3 else int(stripped)
                    dialogs = await client.get_dialogs(limit=5000)
                    await manager.emit_log(job_id, "info", f"Fetched {len(dialogs)} dialogs, looking for id={target_marked} / inner={inner_id}")
                    for d in dialogs:
                        eid = getattr(d.entity, "id", None)
                        if d.id == target_marked or eid == inner_id:
                            entity = d.entity
                            await manager.emit_log(job_id, "info", f"Resolved via dialogs: {getattr(entity, 'title', entity)}")
                            break
                    if entity is None:
                        await manager.emit_log(job_id, "warning", "Channel not found in dialogs — are you a member?")
                except Exception as e:
                    await manager.emit_log(job_id, "warning", f"Dialog fetch error: {e}")

        if entity is None:
            raise ValueError(f"Could not resolve channel '{channel_target}'. Try using the @username or invite link instead.")

        channel_title = getattr(entity, "title", str(entity.id))
        channel_tg_id = entity.id
        is_forum = bool(getattr(entity, "forum", False))

        await manager.emit_log(
            job_id, "info",
            f"Channel resolved: {channel_title} | Forum: {is_forum}"
        )
        await update_job(
            job_id,
            channel_title=channel_title,
            channel_id=channel_tg_id,
            is_forum=int(is_forum),
        )

        topic_map: dict[int, str] = {}
        if is_forum and _HAS_FORUM_TOPICS:
            await manager.emit_log(job_id, "info", "Fetching forum topics...")
            offset_topic = 0
            while True:
                result = await client(GetForumTopicsRequest(
                    channel=entity,
                    q="",
                    offset_date=0,
                    offset_id=0,
                    offset_topic=offset_topic,
                    limit=100,
                ))
                for t in result.topics:
                    sanitized = _sanitize_name(t.title)
                    topic_map[t.id] = sanitized
                    await upsert_topic(job_id, t.id, sanitized)
                if len(result.topics) < 100:
                    break
                offset_topic = result.topics[-1].id
        elif is_forum:
            await manager.emit_log(job_id, "warning", "Forum topic fetching not supported in this Telethon version — files saved without topic subdirectories")
            await manager.emit_log(job_id, "info", f"Found {len(topic_map)} topics")

        primary_download_dir = await get_setting("download_dir") or settings.download_dir
        storage_roots = parse_storage_roots(
            await get_setting("download_dirs"),
            primary_download_dir,
        )
        storage_selector = StorageSelector(storage_roots, _sanitize_name(channel_title))
        await manager.emit_log(
            job_id,
            "info",
            f"Storage locations: {storage_selector.describe_roots()}"
        )

        watermark = job.get("watermark") or 0
        messages_scraped = job.get("progress_messages") or 0
        media_downloaded = job.get("progress_media") or 0
        downloaded_this_run: list[dict] = []
        limit_album_group_id = None
        active_album_group: int | None = None
        active_album_media_ids: list[int] = []
        active_album_watermark = watermark
        active_album_failed = False

        await manager.emit_log(
            job_id, "info",
            f"Starting message iteration (min_id={watermark}, message_limit={message_limit or 'unlimited'}, media_limit={media_limit or 'unlimited'})..."
        )

        iter_kwargs = dict(min_id=watermark, reverse=True)
        if message_limit:
            iter_kwargs["limit"] = message_limit

        async for message in client.iter_messages(entity, **iter_kwargs):
            grouped_id = getattr(message, "grouped_id", None)
            if active_album_group is not None and grouped_id != active_album_group:
                if active_album_failed:
                    raise RuntimeError(f"Album {active_album_group} was not downloaded completely; continue the job to retry")
                if send_to_destination:
                    await _enqueue_downloaded_batch(
                        job_id, destination_channel, phone,
                        f"album:{active_album_group}", active_album_media_ids,
                    )
                watermark = active_album_watermark
                await update_job(job_id, watermark=watermark)
                active_album_group = None
                active_album_media_ids = []
                active_album_failed = False
            if grouped_id and active_album_group is None:
                active_album_group = grouped_id
            if grouped_id:
                active_album_watermark = message.id
            if media_limit and media_downloaded >= media_limit and grouped_id != limit_album_group_id:
                await manager.emit_log(job_id, "info", f"Media limit reached ({media_downloaded}/{media_limit})")
                break

            if _job_stop_flags.get(job_id):
                break

            pause_event = _job_controls.get(job_id)
            if pause_event and not pause_event.is_set():
                await manager.emit_log(job_id, "info", "Scraper paused — waiting...")
                await update_job(job_id, status="paused")
                await manager.emit_job_update(job_id, {"status": "paused"})
                await pause_event.wait()
                if _job_stop_flags.get(job_id):
                    break
                await update_job(job_id, status="running")
                await manager.emit_job_update(job_id, {"status": "running"})
                await manager.emit_log(job_id, "info", "Scraper resumed")

            topic_title = None
            topic_tg_id = None
            if is_forum and message.reply_to:
                topic_tg_id = (
                    getattr(message.reply_to, "reply_to_top_id", None)
                    or getattr(message.reply_to, "reply_to_msg_id", None)
                )
                topic_title = topic_map.get(topic_tg_id, "_general")

            sender_name = None
            sender_id = None
            if message.sender:
                sender_id = message.sender.id
                fn = getattr(message.sender, "first_name", None) or ""
                ln = getattr(message.sender, "last_name", None) or ""
                uname = getattr(message.sender, "username", None)
                sender_name = f"{fn} {ln}".strip() or uname or str(sender_id)

            media_type = _get_media_type(message.media) if message.media else None
            reactions = _extract_reactions(message)
            source_date = message.date.strftime('%Y-%m-%dT%H:%M:%SZ') if message.date else None
            serialized_entities = _serialize_entities(getattr(message, "entities", None))

            if scrape_text:
                await insert_message(job_id, {
                    "tg_message_id": message.id,
                    "tg_sender_id": sender_id,
                    "sender_name": sender_name,
                    "topic_id": topic_tg_id,
                    "topic_title": topic_title,
                    "text": message.raw_text,
                    "date": source_date,
                    "has_media": 1 if message.media else 0,
                    "media_type": media_type,
                    "views": getattr(message, "views", 0) or 0,
                    "forwards": getattr(message, "forwards", 0) or 0,
                    "reactions": reactions,
                })

            if message.text:
                await _send_webhook(keywords, message.text, webhook_url, channel_title)

            if download_media_flag and message.media and not isinstance(message.media, MessageMediaWebPage):
                try:
                    if send_to_destination:
                        from poster import _normalize_destination
                        already_posted = await find_source_repost(
                            job_id, message.id, _normalize_destination(destination_channel),
                        )
                        if already_posted:
                            await manager.emit_log(job_id, "info", f"Skipping already posted message {message.id}")
                            messages_scraped += 1
                            if not grouped_id:
                                watermark = message.id
                            await update_job(job_id, watermark=watermark, progress_messages=messages_scraped)
                            continue
                    downloaded_path = await _download_media_with_storage_rotation(
                        message,
                        storage_selector,
                        topic_title,
                        job_id,
                    )
                    if downloaded_path:
                        file_path = Path(downloaded_path)
                        file_size = file_path.stat().st_size if file_path.exists() else 0
                        attrs = _get_doc_attributes(message.media)
                        album_id = f"{job_id}:{grouped_id}" if grouped_id else None

                        media_id = await insert_media(job_id, message.id, {
                            "file_path": str(file_path),
                            "file_name": file_path.name,
                            "file_size": file_size,
                            "file_type": media_type,
                            "mime_type": attrs.get("mime_type"),
                            "width": attrs.get("width"),
                            "height": attrs.get("height"),
                            "duration": attrs.get("duration"),
                            "album_id": album_id,
                            "album_grouped_id": grouped_id,
                            "album_index": message.id,
                            "source_caption": message.raw_text,
                            "source_caption_entities": serialized_entities,
                            "source_date": source_date,
                        })

                        if grouped_id:
                            await upsert_album(job_id, grouped_id, {
                                "id": album_id,
                                "caption": message.raw_text,
                                "caption_entities": serialized_entities,
                                "album_name": extract_album_name(message.raw_text),
                                "first_media_path": str(file_path),
                                "source_date": source_date,
                            })

                        media_downloaded += 1
                        await manager.emit_file_downloaded(
                            job_id, file_path.name, file_size, topic_title
                        )
                        downloaded_this_run.append({
                            "file_path": str(file_path),
                            "topic": topic_title,
                            "caption": message.raw_text,
                            "entities": getattr(message, "entities", None) or [],
                            "grouped_id": grouped_id,
                            "message_id": message.id,
                        })
                        if grouped_id:
                            active_album_media_ids.append(media_id)
                        elif send_to_destination:
                            await _enqueue_downloaded_batch(
                                job_id, destination_channel, phone,
                                f"message:{message.id}", [media_id],
                            )
                        if media_limit and media_downloaded >= media_limit and grouped_id:
                            limit_album_group_id = grouped_id
                except FloodWaitError as e:
                    if grouped_id:
                        active_album_failed = True
                    wait = e.seconds + 5
                    await manager.emit_log(
                        job_id, "warning",
                        f"FloodWait: sleeping {wait}s..."
                    )
                    await asyncio.sleep(wait)
                except StorageFullError:
                    raise
                except Exception as e:
                    if grouped_id:
                        active_album_failed = True
                    await manager.emit_log(job_id, "warning", f"Media download failed: {e}")

            messages_scraped += 1
            if not grouped_id:
                watermark = message.id
            await update_job(
                job_id,
                watermark=watermark,
                progress_messages=messages_scraped,
                progress_media=media_downloaded,
            )

            if messages_scraped % 10 == 0:
                await manager.emit_job_update(job_id, {
                    "progress_messages": messages_scraped,
                    "progress_media": media_downloaded,
                })
            if messages_scraped % 50 == 0:
                await manager.emit_log(
                    job_id, "info",
                    f"Progress: {messages_scraped} messages, {media_downloaded} media files"
                )
            if media_limit and media_downloaded >= media_limit and not limit_album_group_id:
                await manager.emit_log(job_id, "info", f"Media limit reached ({media_downloaded}/{media_limit})")
                break

        was_stopped = _job_stop_flags.get(job_id, False)
        if active_album_group is not None and not was_stopped:
            if active_album_failed:
                raise RuntimeError(f"Album {active_album_group} was not downloaded completely; continue the job to retry")
            if send_to_destination:
                await _enqueue_downloaded_batch(
                    job_id, destination_channel, phone,
                    f"album:{active_album_group}", active_album_media_ids,
                )
            watermark = active_album_watermark
            await update_job(job_id, watermark=watermark)
        final_status = "stopped" if was_stopped else "completed"

        moved_paths = await _finalize_telegram_album_paths(job_id)
        for item in downloaded_this_run:
            item["file_path"] = moved_paths.get(item["file_path"], item["file_path"])

        await update_job(
            job_id,
            status=final_status,
            completed_at=datetime.utcnow().isoformat() + "Z",
            progress_messages=messages_scraped,
            progress_media=media_downloaded,
        )
        await manager.emit_job_update(job_id, {
            "status": final_status,
            "progress_messages": messages_scraped,
            "progress_media": media_downloaded,
        })
        await manager.emit_log(
            job_id, "info" if final_status == "completed" else "warning",
            f"Job {final_status}: {messages_scraped} messages, {media_downloaded} media"
        )
        await manager.emit_notification(
            "Job Complete" if final_status == "completed" else "Job Stopped",
            f"{channel_title}: {messages_scraped} messages, {media_downloaded} files",
            "success" if final_status == "completed" else "warning",
        )

        if continuous and not was_stopped:
            await manager.emit_log(job_id, "info", f"Continuous mode — next cycle in {continuous_interval}s")
            next_cycle_at = (datetime.utcnow().timestamp() + continuous_interval) * 1000
            await update_job(job_id, status="waiting")
            await manager.emit_job_update(job_id, {"status": "waiting", "next_cycle_at": next_cycle_at})
            elapsed = 0
            while elapsed < continuous_interval:
                if _job_stop_flags.get(job_id):
                    break
                await asyncio.sleep(1)
                elapsed += 1
                remaining = continuous_interval - elapsed
                if elapsed % 30 == 0 or remaining == 0:
                    await manager.emit_log(job_id, "info", f"Next cycle in {remaining}s...")
                    await manager.emit_job_update(job_id, {
                        "status": "waiting",
                        "next_cycle_at": next_cycle_at,
                    })
            if not _job_stop_flags.get(job_id):
                await update_job(job_id, status="running", completed_at=None)
                await manager.emit_log(job_id, "info", "Starting next continuous cycle...")
                await client.disconnect()
                await run_scraper(job_id)
                return

    except Exception as e:
        await update_job(job_id, status="failed", error_message=str(e))
        await manager.emit_job_update(job_id, {"status": "failed", "error": str(e)})
        await manager.emit_log(job_id, "error", f"Fatal error: {e}")
        await manager.emit_notification("Job Failed", str(e), "error")
    finally:
        _job_controls.pop(job_id, None)
        _job_stop_flags.pop(job_id, None)
        try:
            await client.disconnect()
        except Exception:
            pass


def pause_job(job_id: str):
    ev = _job_controls.get(job_id)
    if ev:
        ev.clear()


def resume_job(job_id: str):
    ev = _job_controls.get(job_id)
    if ev:
        ev.set()


def stop_job(job_id: str):
    _job_stop_flags[job_id] = True
    ev = _job_controls.get(job_id)
    if ev:
        ev.set()
