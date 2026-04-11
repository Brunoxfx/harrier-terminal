import asyncio
import os
import re
import json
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
    get_job, get_setting,
)
from broadcaster import manager
from auth import get_authenticated_client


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


def _sanitize_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip().strip('.')[:64] or "_unnamed"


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


async def run_scraper(job_id: str):
    job = await get_job(job_id)
    if not job:
        return

    options = json.loads(job.get("options") or "{}")
    phone = job["session_phone"]
    channel_target = job["channel_target"]
    download_media_flag = options.get("download_media", True)
    scrape_text = options.get("scrape_text", True)
    message_limit = options.get("message_limit") or 0
    continuous = options.get("continuous", False)
    continuous_interval = int(options.get("continuous_interval", 300))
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

        download_dir = await get_setting("download_dir") or settings.download_dir
        base_dir = Path(download_dir) / _sanitize_name(channel_title)
        base_dir.mkdir(parents=True, exist_ok=True)

        watermark = job.get("watermark") or 0
        messages_scraped = job.get("progress_messages") or 0
        media_downloaded = job.get("progress_media") or 0

        await manager.emit_log(
            job_id, "info",
            f"Starting message iteration (min_id={watermark}, limit={message_limit or 'unlimited'})..."
        )

        iter_kwargs = dict(min_id=watermark, reverse=True)
        if message_limit:
            iter_kwargs["limit"] = message_limit

        async for message in client.iter_messages(entity, **iter_kwargs):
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

            if scrape_text:
                await insert_message(job_id, {
                    "tg_message_id": message.id,
                    "tg_sender_id": sender_id,
                    "sender_name": sender_name,
                    "topic_id": topic_tg_id,
                    "topic_title": topic_title,
                    "text": message.raw_text,
                    "date": message.date.strftime('%Y-%m-%dT%H:%M:%SZ') if message.date else None,
                    "has_media": 1 if message.media else 0,
                    "media_type": media_type,
                    "views": getattr(message, "views", 0) or 0,
                    "forwards": getattr(message, "forwards", 0) or 0,
                    "reactions": reactions,
                })

            if message.text:
                await _send_webhook(keywords, message.text, webhook_url, channel_title)

            if download_media_flag and message.media and not isinstance(message.media, MessageMediaWebPage):
                dl_dir = base_dir
                if topic_title:
                    dl_dir = base_dir / topic_title
                dl_dir.mkdir(parents=True, exist_ok=True)

                try:
                    downloaded_path = await message.download_media(file=str(dl_dir) + "/")
                    if downloaded_path:
                        file_path = Path(downloaded_path)
                        file_size = file_path.stat().st_size if file_path.exists() else 0
                        attrs = _get_doc_attributes(message.media)

                        await insert_media(job_id, message.id, {
                            "file_path": str(file_path),
                            "file_name": file_path.name,
                            "file_size": file_size,
                            "file_type": media_type,
                            "mime_type": attrs.get("mime_type"),
                            "width": attrs.get("width"),
                            "height": attrs.get("height"),
                            "duration": attrs.get("duration"),
                        })

                        media_downloaded += 1
                        await manager.emit_file_downloaded(
                            job_id, file_path.name, file_size, topic_title
                        )
                except FloodWaitError as e:
                    wait = e.seconds + 5
                    await manager.emit_log(
                        job_id, "warning",
                        f"FloodWait: sleeping {wait}s..."
                    )
                    await asyncio.sleep(wait)
                except Exception as e:
                    await manager.emit_log(job_id, "warning", f"Media download failed: {e}")

            messages_scraped += 1
            await update_job(
                job_id,
                watermark=message.id,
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

        was_stopped = _job_stop_flags.get(job_id, False)
        final_status = "stopped" if was_stopped else "completed"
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
