import asyncio
import uuid
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from telethon.errors import FloodWaitError

from config import settings
from database import (
    init_db, list_jobs, get_job, update_job, delete_job,
    get_messages, get_media, get_topics_for_job,
    list_sessions, get_setting, set_setting,
    list_albums_aggregate, get_album, list_repost_tasks,
)
from broadcaster import manager
from models import (
    RequestCodeRequest, VerifyCodeRequest,
    CreateJobRequest, PatchJobRequest, UpdateSettingsRequest,
    RepostAlbumsRequest, RepostJobMediaRequest,
    AutomationEnqueueRequest, AutomationMonitorRequest, AutomationRenameRequest,
)
import auth as auth_module
import jobs as jobs_module
import export as export_module
import lookup as lookup_module
import poster as poster_module
from storage import parse_storage_roots, storage_roots_to_json
from automation import AutomationService
from repost_queue import RepostQueueService


CHANNEL_CACHE_TTL_SECONDS = 120
CHANNEL_FLOOD_GRACE_SECONDS = 5
_channels_cache: dict[str, dict] = {}
_channels_locks: dict[str, asyncio.Lock] = {}
automation_service = AutomationService()
repost_queue_service = RepostQueueService()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    for job in await list_jobs():
        if job["status"] in ("running", "paused", "waiting", "pending"):
            await update_job(job["id"], status="stopped", error_message="Interrupted by server restart")
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(automation_service.worker_loop(stop_event))
    repost_worker_task = asyncio.create_task(repost_queue_service.worker_loop(stop_event))
    app.state.automation_stop = stop_event
    app.state.automation_worker = worker_task
    app.state.repost_worker = repost_worker_task
    if not settings.telegram_bot_token:
        print("[harrier] TELEGRAM_BOT_TOKEN not configured; Telegram control bot disabled")
    try:
        yield
    finally:
        stop_event.set()
        worker_task.cancel()
        repost_worker_task.cancel()
        await asyncio.gather(worker_task, repost_worker_task, return_exceptions=True)


app = FastAPI(title="Harrier API", version="1.0.0", lifespan=lifespan)


def _is_loopback(host: str | None) -> bool:
    return (host or "") in {"127.0.0.1", "::1", "localhost", "testclient"}


@app.middleware("http")
async def protect_remote_api(request: Request, call_next):
    if settings.api_token and not _is_loopback(request.client.host if request.client else None):
        supplied = request.headers.get("authorization", "")
        if supplied != f"Bearer {settings.api_token}":
            return JSONResponse({"detail": "Invalid or missing Harrier API token"}, status_code=401)
    return await call_next(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    if settings.api_token and not _is_loopback(ws.client.host if ws.client else None):
        supplied = ws.query_params.get("token", "")
        if supplied != settings.api_token:
            await ws.close(code=1008)
            return
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(ws)
    except Exception:
        await manager.disconnect(ws)


@app.post("/auth/request-code")
async def request_code(body: RequestCodeRequest):
    try:
        await auth_module.request_code(body.phone)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(400, str(e))


@app.post("/auth/verify-code")
async def verify_code(body: VerifyCodeRequest):
    try:
        result = await auth_module.verify_code(body.phone, body.code, body.password)
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/auth/qr/{session_id}")
async def get_qr(session_id: str):
    try:
        img_data = await auth_module.generate_qr(session_id)
        return {"qr": img_data, "session_id": session_id}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/auth/qr/{session_id}/poll")
async def poll_qr(session_id: str):
    from telethon.errors import SessionPasswordNeededError
    try:
        result = await auth_module.poll_qr(session_id)
        return {"authenticated": result is not None, "user": result}
    except SessionPasswordNeededError:
        return {"authenticated": False, "needs_2fa": True}


@app.delete("/auth/sessions/{phone}")
async def logout(phone: str):
    await auth_module.logout(phone)
    return {"ok": True}


@app.get("/auth/sessions")
async def get_sessions():
    sessions = await list_sessions()
    safe = [{k: v for k, v in s.items() if k != "session_string"} for s in sessions]
    return safe


@app.get("/channels")
async def get_channels(phone: str, refresh: bool = False):
    now = time.time()
    cached = _channels_cache.get(phone)
    if not refresh and cached and cached.get("items") is not None:
        is_fresh = now - cached.get("fetched_at", 0) < CHANNEL_CACHE_TTL_SECONDS
        cooldown_until = cached.get("cooldown_until", 0)
        if is_fresh or now < cooldown_until:
            return cached["items"]

    lock = _channels_locks.setdefault(phone, asyncio.Lock())
    async with lock:
        now = time.time()
        cached = _channels_cache.get(phone)
        if not refresh and cached and cached.get("items") is not None:
            is_fresh = now - cached.get("fetched_at", 0) < CHANNEL_CACHE_TTL_SECONDS
            cooldown_until = cached.get("cooldown_until", 0)
            if is_fresh or now < cooldown_until:
                return cached["items"]

        if cached and now < cached.get("cooldown_until", 0):
            retry_after = max(1, int(cached["cooldown_until"] - now))
            raise HTTPException(
                status_code=429,
                detail=f"Telegram rate limit active. Try again in {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    try:
        client = await auth_module.get_authenticated_client(phone)
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        try:
            dialogs = await client.get_dialogs(limit=500)
        except FloodWaitError as e:
            wait = int(e.seconds) + CHANNEL_FLOOD_GRACE_SECONDS
            if wait <= 10:
                await asyncio.sleep(wait)
                dialogs = await client.get_dialogs(limit=500)
            else:
                raise
        result = []
        for d in dialogs:
            entity = d.entity
            entity_type = type(entity).__name__
            if entity_type not in ("Channel", "Chat", "ChatForbidden", "ChannelForbidden"):
                continue
            is_channel = entity_type == "Channel" and not getattr(entity, "megagroup", False)
            is_group = entity_type == "Chat" or (entity_type == "Channel" and getattr(entity, "megagroup", False))
            is_forum = bool(getattr(entity, "forum", False))
            result.append({
                "id": entity.id,
                "name": getattr(entity, "title", str(entity.id)),
                "username": getattr(entity, "username", None),
                "type": "channel" if is_channel else "group",
                "is_forum": is_forum,
                "members_count": getattr(entity, "participants_count", None),
                "unread_count": d.unread_count,
            })
        sorted_result = sorted(result, key=lambda x: x["name"].lower())
        _channels_cache[phone] = {
            "items": sorted_result,
            "fetched_at": time.time(),
            "cooldown_until": 0,
        }
        return sorted_result
    except FloodWaitError as e:
        wait = int(e.seconds) + CHANNEL_FLOOD_GRACE_SECONDS
        cooldown_until = time.time() + wait
        previous_items = cached.get("items") if cached else None
        _channels_cache[phone] = {
            "items": previous_items,
            "fetched_at": cached.get("fetched_at", 0) if cached else 0,
            "cooldown_until": cooldown_until,
        }
        if previous_items is not None:
            return previous_items
        raise HTTPException(
            status_code=429,
            detail=f"Telegram rate limit active. Try again in {wait}s.",
            headers={"Retry-After": str(wait)},
        )
    finally:
        await client.disconnect()


@app.get("/jobs")
async def get_jobs():
    return await list_jobs()


@app.post("/jobs")
async def create_job(body: CreateJobRequest):
    if body.options.get("send_to_destination"):
        if not body.options.get("download_media", True):
            raise HTTPException(400, "Automatic repost requires media downloads")
        if not str(body.options.get("destination_channel") or "").strip():
            raise HTTPException(400, "Destination channel is required for automatic repost")
    job_id = await jobs_module.create_and_start_job(
        body.channel_target, body.options, body.session_phone
    )
    return {"job_id": job_id}


@app.get("/jobs/{job_id}")
async def get_job_detail(job_id: str):
    job = await get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    job["task_alive"] = jobs_module.is_task_alive(job_id)
    return job


@app.patch("/jobs/{job_id}")
async def patch_job(job_id: str, body: PatchJobRequest):
    try:
        if body.action == "pause":
            await jobs_module.pause(job_id)
        elif body.action == "resume":
            await jobs_module.resume(job_id)
        elif body.action == "stop":
            await jobs_module.stop(job_id)
        elif body.action == "restart":
            await jobs_module.restart_job(job_id)
        elif body.action == "continue":
            await jobs_module.continue_job(job_id, body.options)
        else:
            raise HTTPException(400, f"Unknown action: {body.action}")
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/jobs/{job_id}")
async def remove_job(job_id: str):
    job = await get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] in ("running", "paused", "waiting"):
        raise HTTPException(400, "Stop the job before deleting it")
    await delete_job(job_id)
    return {"ok": True}


@app.get("/jobs/{job_id}/messages")
async def job_messages(
    job_id: str,
    page: int = 1,
    per_page: int = 50,
    topic: str = None,
    media_only: bool = False,
):
    return await get_messages(job_id, page, per_page, topic, media_only)


@app.get("/jobs/{job_id}/media")
async def job_media(job_id: str, page: int = 1, per_page: int = 50):
    return await get_media(job_id, page, per_page)


@app.get("/jobs/{job_id}/repost-tasks")
async def job_repost_tasks(job_id: str, limit: int = 200):
    if not await get_job(job_id):
        raise HTTPException(404, "Job not found")
    return await list_repost_tasks(job_id, limit)


@app.get("/jobs/{job_id}/topics")
async def job_topics(job_id: str):
    return await get_topics_for_job(job_id)


@app.post("/jobs/{job_id}/repost-media")
async def repost_job_media(job_id: str, body: RepostJobMediaRequest):
    job = await get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] in ("running", "paused", "waiting", "pending"):
        raise HTTPException(400, "Stop or finish the job before resending media")

    async def runner():
        try:
            await poster_module.repost_job_media(
                job_id,
                body.destination,
                body.session_phone,
                max(0, body.interval_seconds),
                body.skip_duplicates,
            )
        except Exception as e:
            await manager.broadcast("repost_update", job_id, {
                "status": "failed",
                "job_id": job_id,
                "error": str(e),
            })
            await manager.emit_notification("Media resend failed", str(e), "error")

    asyncio.create_task(runner())
    return {"ok": True, "queued": True}


@app.get("/albums/aggregate")
async def aggregate_albums(
    jobs: str = None,
    artist: str = None,
    limit: int = 50,
):
    job_ids = [j.strip() for j in jobs.split(",") if j.strip()] if jobs else None
    return await list_albums_aggregate(job_ids, artist, limit)


@app.get("/albums/{album_id}")
async def album_detail(album_id: str):
    album = await get_album(album_id)
    if not album:
        raise HTTPException(404, "Album not found")
    return album


@app.post("/repost/albums")
async def repost_albums(body: RepostAlbumsRequest):
    if not body.selected_albums:
        raise HTTPException(400, "Select at least one album")
    if not body.destination.strip():
        raise HTTPException(400, "Destination is required")

    async def runner():
        try:
            await poster_module.repost_albums(
                body.selected_albums,
                body.destination.strip(),
                body.session_phone,
                max(0, body.interval_seconds),
                body.skip_duplicates,
            )
        except Exception as e:
            await manager.broadcast("repost_update", None, {
                "status": "failed",
                "error": str(e),
            })
            await manager.emit_notification("Album repost failed", str(e), "error")

    asyncio.create_task(runner())
    return {"ok": True, "queued": len(body.selected_albums)}


@app.post("/automation/enqueue")
async def automation_enqueue(body: AutomationEnqueueRequest):
    try:
        task_ids = await automation_service.enqueue(body.urls)
        return {"ok": True, "task_ids": task_ids, "count": len(task_ids)}
    except Exception as exc:
        raise HTTPException(400, str(exc))


@app.get("/automation/tasks")
async def automation_tasks(limit: int = 50):
    return await automation_service.list_tasks(limit)


@app.post("/automation/tasks/{task_id}/cancel")
async def automation_cancel_task(task_id: int):
    await automation_service.cancel_task(task_id)
    return {"ok": True}


@app.get("/automation/albums")
async def automation_albums(query: str | None = None, limit: int = 50):
    return await automation_service.list_albums(query, limit)


@app.get("/automation/albums/{album_id}")
async def automation_album(album_id: int):
    album = await automation_service.album(album_id)
    if not album:
        raise HTTPException(404, "Automation album not found")
    return album


@app.patch("/automation/albums/{album_id}")
async def automation_rename_album(album_id: int, body: AutomationRenameRequest):
    try:
        return await automation_service.rename_album(album_id, body.name)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@app.post("/automation/monitors")
async def automation_create_monitor(body: AutomationMonitorRequest):
    try:
        monitor_id = await automation_service.create_monitor(body.url, body.interval_seconds)
        return {"ok": True, "id": monitor_id}
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/automation/monitors")
async def automation_monitors():
    return await automation_service.list_monitors()


@app.patch("/automation/monitors/{monitor_id}")
async def automation_toggle_monitor(monitor_id: int, active: bool):
    await automation_service.set_monitor_active(monitor_id, active)
    return {"ok": True}


@app.delete("/automation/monitors/{monitor_id}")
async def automation_delete_monitor(monitor_id: int):
    await automation_service.set_monitor_active(monitor_id, False)
    return {"ok": True}


@app.get("/automation/status")
async def automation_status():
    result = await automation_service.status()
    result["jobs"] = await list_jobs()
    result["bot_enabled"] = bool(settings.telegram_bot_token)
    return result


@app.get("/export/{job_id}/csv")
async def export_csv(job_id: str):
    return await export_module.export_messages_csv(job_id)


@app.get("/export/{job_id}/json")
async def export_json(job_id: str):
    return await export_module.export_messages_json(job_id)


@app.get("/export/{job_id}/zip")
async def export_zip(job_id: str):
    return await export_module.export_zip(job_id)


@app.get("/auth/account-status")
async def account_status():
    sessions = await list_sessions()
    if not sessions:
        return {"connected": False, "accounts": []}
    active = []
    for s in sessions:
        try:
            client = await auth_module.get_authenticated_client(s["phone"])
            me = await client.get_me()
            await client.disconnect()
            active.append({
                "phone": s["phone"],
                "display_name": s["display_name"],
                "username": s.get("username"),
                "valid": True,
            })
        except Exception:
            active.append({
                "phone": s["phone"],
                "display_name": s["display_name"],
                "username": s.get("username"),
                "valid": False,
            })
    return {"connected": any(a["valid"] for a in active), "accounts": active}


@app.get("/auth/test-connection")
async def test_connection():
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    api_id = await auth_module._get_api_id()
    api_hash = await auth_module._get_api_hash()
    if not api_id or not api_hash:
        raise HTTPException(400, "API_ID and API_HASH are not configured")
    try:
        client = TelegramClient(StringSession(""), api_id, api_hash)
        await client.connect()
        connected = client.is_connected()
        await client.disconnect()
        return {"ok": connected, "api_id": api_id, "api_hash": api_hash[:4] + "****"}
    except Exception as e:
        raise HTTPException(500, f"Connection failed: {e}")


@app.get("/lookup")
async def lookup_user(query: str, phone: str):
    try:
        return await lookup_module.lookup_user(query, phone)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/settings")
async def get_settings():
    download_dir = await get_setting("download_dir", settings.download_dir)
    download_dirs = parse_storage_roots(await get_setting("download_dirs"), download_dir)
    return {
        "api_id": await get_setting("api_id", str(settings.api_id)),
        "api_hash": await get_setting("api_hash", settings.api_hash),
        "download_dir": download_dirs[0] if download_dirs else download_dir,
        "download_dirs": download_dirs,
        "webhook_url": await get_setting("webhook_url", settings.webhook_url),
        "webhook_keywords": await get_setting("webhook_keywords", settings.webhook_keywords),
    }


@app.post("/settings")
async def update_settings(body: UpdateSettingsRequest):
    try:
        if body.api_id is not None:
            await set_setting("api_id", str(body.api_id))
        if body.api_hash is not None:
            await set_setting("api_hash", body.api_hash)
        if body.download_dirs is not None:
            download_dirs = parse_storage_roots(body.download_dirs, body.download_dir or settings.download_dir)
            await set_setting("download_dirs", storage_roots_to_json(download_dirs))
            if download_dirs:
                await set_setting("download_dir", download_dirs[0])
        elif body.download_dir is not None:
            download_dirs = parse_storage_roots([body.download_dir], settings.download_dir)
            await set_setting("download_dir", download_dirs[0] if download_dirs else body.download_dir)
            await set_setting("download_dirs", storage_roots_to_json(download_dirs))
        if body.webhook_url is not None:
            await set_setting("webhook_url", body.webhook_url)
        if body.webhook_keywords is not None:
            await set_setting("webhook_keywords", body.webhook_keywords)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(500, str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=settings.host, port=settings.port, reload=False)
