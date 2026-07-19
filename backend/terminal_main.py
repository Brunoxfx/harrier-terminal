from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
from pathlib import Path

import httpx


async def _wait_ready(url: str, token: str, process) -> None:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx.AsyncClient(headers=headers, timeout=1) as client:
        for _ in range(80):
            if process.returncode is not None:
                raise RuntimeError("Harrier backend stopped during startup")
            try:
                response = await client.get(f"{url}/settings")
                if response.status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.25)
    raise TimeoutError("Harrier backend did not become ready")


async def main_async(args) -> int:
    process = None
    bot_process = None
    token = args.token or ""
    url = args.remote.rstrip("/") if args.remote else f"http://127.0.0.1:{args.port}"
    if not args.remote:
        env = os.environ.copy()
        env["INTERNAL_API"] = url
        if args.listen_lan:
            token = token or secrets.token_urlsafe(24)
            env["API_TOKEN"] = token
        host = "0.0.0.0" if args.listen_lan else "127.0.0.1"
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "uvicorn", "main:app", "--host", host, "--port", str(args.port),
            cwd=str(Path(__file__).parent), env=env,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await _wait_ready(url, token, process)
        from config import settings as local_settings
        if local_settings.telegram_bot_token:
            bot_process = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "bot_main", cwd=str(Path(__file__).parent), env=env,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )
        if args.listen_lan:
            print(f"Harrier LAN token: {token}")
    from terminal_app import HarrierTerminal
    app = HarrierTerminal(url, token, local=not bool(args.remote))
    try:
        await app.run_async()
    finally:
        if process and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 8)
            except TimeoutError:
                process.kill()
                await process.wait()
        if bot_process and bot_process.returncode is None:
            bot_process.terminate()
            try:
                await asyncio.wait_for(bot_process.wait(), 5)
            except TimeoutError:
                bot_process.kill()
                await bot_process.wait()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Harrier terminal interface")
    parser.add_argument("--remote", help="Remote Harrier API URL")
    parser.add_argument("--token", default=os.getenv("API_TOKEN", ""), help="Remote API token")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--listen-lan", action="store_true", help="Expose the backend to the LAN with a token")
    return parser


def main() -> int:
    return asyncio.run(main_async(build_parser().parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
