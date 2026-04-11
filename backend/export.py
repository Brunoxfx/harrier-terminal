import csv
import json
import io
import zipfile
import os
import aiosqlite
from fastapi.responses import StreamingResponse
from config import settings


async def export_messages_csv(job_id: str) -> StreamingResponse:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM messages WHERE job_id = ? ORDER BY date ASC", (job_id,)
        ) as cur:
            rows = await cur.fetchall()

    if not rows:
        rows = []

    column_order = [
        "date", "sender_name", "topic_title", "text",
        "reactions", "media_type", "views", "forwards",
        "tg_message_id", "tg_sender_id", "topic_id", "has_media", "job_id", "id",
    ]

    output = io.StringIO()
    if rows:
        all_keys = list(dict(rows[0]).keys())
        fieldnames = [c for c in column_order if c in all_keys] + \
                     [c for c in all_keys if c not in column_order]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))
    else:
        output.write("no data\n")

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="harrier_{job_id}_messages.csv"'},
    )


async def export_messages_json(job_id: str) -> StreamingResponse:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM messages WHERE job_id = ? ORDER BY date ASC", (job_id,)
        ) as cur:
            rows = await cur.fetchall()
        async with db.execute(
            "SELECT * FROM media WHERE job_id = ? ORDER BY downloaded_at ASC", (job_id,)
        ) as cur:
            media_rows = await cur.fetchall()

    payload = {
        "job_id": job_id,
        "messages": [dict(r) for r in rows],
        "media": [dict(r) for r in media_rows],
    }
    content = json.dumps(payload, ensure_ascii=False, indent=2)

    return StreamingResponse(
        iter([content]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="harrier_{job_id}.json"'},
    )


async def export_zip(job_id: str) -> StreamingResponse:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM messages WHERE job_id = ? ORDER BY date ASC", (job_id,)
        ) as cur:
            msg_rows = await cur.fetchall()
        async with db.execute(
            "SELECT * FROM media WHERE job_id = ? ORDER BY downloaded_at ASC", (job_id,)
        ) as cur:
            media_rows = await cur.fetchall()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        column_order = [
            "date", "sender_name", "topic_title", "text",
            "media_type", "views", "forwards",
            "tg_message_id", "tg_sender_id", "topic_id", "has_media", "job_id", "id",
        ]
        csv_out = io.StringIO()
        if msg_rows:
            all_keys = list(dict(msg_rows[0]).keys())
            fieldnames = [c for c in column_order if c in all_keys] + \
                         [c for c in all_keys if c not in column_order]
            writer = csv.DictWriter(csv_out, fieldnames=fieldnames)
            writer.writeheader()
            for row in msg_rows:
                writer.writerow(dict(row))
        else:
            csv_out.write("no messages\n")
        zf.writestr("messages.csv", csv_out.getvalue())

        payload = {
            "job_id": job_id,
            "messages": [dict(r) for r in msg_rows],
            "media": [dict(r) for r in media_rows],
        }
        zf.writestr("data.json", json.dumps(payload, ensure_ascii=False, indent=2))

        for media in media_rows:
            fp = media["file_path"]
            if fp and os.path.exists(fp):
                arcname = os.path.join(
                    "files",
                    media["file_type"] or "misc",
                    os.path.basename(fp),
                )
                zf.write(fp, arcname)

    buf.seek(0)

    def stream_zip():
        while True:
            chunk = buf.read(65536)
            if not chunk:
                break
            yield chunk

    return StreamingResponse(
        stream_zip(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="harrier_{job_id}.zip"'},
    )
