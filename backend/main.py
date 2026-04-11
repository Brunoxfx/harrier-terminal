import asyncio
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import settings
from database import (
    init_db, list_jobs, get_job, update_job, delete_job,
    get_messages, get_media, get_topics_for_job,
    list_sessions, get_setting, set_setting,
)
from broadcaster import manager
from models import (
    RequestCodeRequest, VerifyCodeRequest,
    CreateJobRequest, PatchJobRequest, UpdateSettingsRequest,
)
import auth as auth_module
import jobs as jobs_module
import export as export_module
import lookup as lookup_module


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    for job in await list_jobs():
        if job["status"] in ("running", "paused", "waiting", "pending"):
            await update_job(job["id"], status="stopped", error_message="Interrupted by server restart")
    yield


app = FastAPI(title="Harrier API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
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
async def get_channels(phone: str):
    try:
        client = await auth_module.get_authenticated_client(phone)
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        dialogs = await client.get_dialogs(limit=500)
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
        return sorted(result, key=lambda x: x["name"].lower())
    finally:
        await client.disconnect()


@app.get("/jobs")
async def get_jobs():
    return await list_jobs()


@app.post("/jobs")
async def create_job(body: CreateJobRequest):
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
            await jobs_module.continue_job(job_id)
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


@app.get("/jobs/{job_id}/topics")
async def job_topics(job_id: str):
    return await get_topics_for_job(job_id)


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
    return {
        "api_id": await get_setting("api_id", str(settings.api_id)),
        "api_hash": await get_setting("api_hash", settings.api_hash),
        "download_dir": await get_setting("download_dir", settings.download_dir),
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
        if body.download_dir is not None:
            await set_setting("download_dir", body.download_dir)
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
