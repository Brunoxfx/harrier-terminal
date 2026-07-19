import asyncio
import json
import uuid
from database import create_job, update_job, get_job
from scraper import run_scraper, pause_job, resume_job, stop_job
from broadcaster import manager


_running_tasks: dict[str, asyncio.Task] = {}


async def create_and_start_job(channel_target: str, options: dict, session_phone: str) -> str:
    job_id = str(uuid.uuid4())
    await create_job(job_id, channel_target, options, session_phone)
    task = asyncio.create_task(run_scraper(job_id))
    _running_tasks[job_id] = task
    task.add_done_callback(lambda t: _running_tasks.pop(job_id, None))
    return job_id


async def pause(job_id: str):
    job = await get_job(job_id)
    if not job or job["status"] != "running":
        raise ValueError("Job is not running")
    pause_job(job_id)


async def resume(job_id: str):
    job = await get_job(job_id)
    if not job or job["status"] != "paused":
        raise ValueError("Job is not paused")
    resume_job(job_id)


async def stop(job_id: str):
    job = await get_job(job_id)
    if not job or job["status"] not in ("running", "paused", "waiting"):
        raise ValueError("Job is not running or paused")
    stop_job(job_id)
    if not is_task_alive(job_id):
        await update_job(job_id, status="stopped")


async def restart_job(job_id: str):
    job = await get_job(job_id)
    if not job:
        raise ValueError("Job not found")
    if job["status"] in ("running", "paused"):
        raise ValueError("Stop the job before restarting")
    await update_job(
        job_id,
        status="pending",
        progress_messages=0,
        progress_media=0,
        watermark=0,
        error_message=None,
        started_at=None,
        completed_at=None,
    )
    task = asyncio.create_task(run_scraper(job_id))
    _running_tasks[job_id] = task
    task.add_done_callback(lambda t: _running_tasks.pop(job_id, None))


async def continue_job(job_id: str, options: dict | None = None):
    job = await get_job(job_id)
    if not job:
        raise ValueError("Job not found")
    if job["status"] in ("running", "paused"):
        raise ValueError("Job is already running")

    update_fields = {
        "status": "pending",
        "error_message": None,
        "completed_at": None,
    }
    if options:
        current_options = json.loads(job.get("options") or "{}")
        current_options.update(options)
        update_fields["options"] = json.dumps(current_options)

    await update_job(
        job_id,
        **update_fields,
    )
    task = asyncio.create_task(run_scraper(job_id))
    _running_tasks[job_id] = task
    task.add_done_callback(lambda t: _running_tasks.pop(job_id, None))


def is_task_alive(job_id: str) -> bool:
    task = _running_tasks.get(job_id)
    return task is not None and not task.done()
