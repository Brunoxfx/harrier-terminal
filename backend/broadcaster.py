import asyncio
import json
from typing import Any
from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        async with self._lock:
            self.active.append(ws)

    async def disconnect(self, ws: WebSocket):
        async with self._lock:
            if ws in self.active:
                self.active.remove(ws)

    async def broadcast(self, event_type: str, job_id: str | None, data: Any):
        payload = json.dumps({"type": event_type, "job_id": job_id, "data": data})
        dead = []
        async with self._lock:
            targets = list(self.active)
        for ws in targets:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(ws)

    async def emit_log(self, job_id: str, level: str, message: str):
        await self.broadcast("log", job_id, {"level": level, "message": message})

    async def emit_job_update(self, job_id: str, data: dict):
        await self.broadcast("job_update", job_id, data)

    async def emit_file_downloaded(self, job_id: str, file_name: str, file_size: int,
                                    topic: str | None):
        await self.broadcast("file_downloaded", job_id, {
            "file_name": file_name,
            "file_size": file_size,
            "topic": topic,
        })

    async def emit_notification(self, title: str, body: str, variant: str = "info"):
        await self.broadcast("notification", None, {
            "title": title,
            "body": body,
            "variant": variant,
        })


manager = ConnectionManager()
