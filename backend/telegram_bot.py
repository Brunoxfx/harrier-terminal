from __future__ import annotations

import os
from typing import Awaitable, Callable

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from config import settings


def allowed_user_ids() -> set[int]:
    raw = settings.telegram_allowed_user_ids or os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")
    result: set[int] = set()
    for value in raw.replace(";", ",").split(","):
        try:
            result.add(int(value.strip()))
        except ValueError:
            continue
    return result


class HarrierApi:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.internal_api).rstrip("/")

    async def request(self, method: str, path: str, **kwargs):
        async with httpx.AsyncClient(base_url=self.base_url, timeout=60) as client:
            response = await client.request(method, path, **kwargs)
            if response.status_code >= 400:
                try:
                    detail = response.json().get("detail", response.text)
                except Exception:
                    detail = response.text
                raise RuntimeError(str(detail))
            return response.json()


def create_application(api: HarrierApi | None = None) -> Application:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN não configurado")
    client = api or HarrierApi()
    allowed = allowed_user_ids()

    async def guard(update: Update) -> bool:
        user_id = update.effective_user.id if update.effective_user else None
        if user_id in allowed:
            return True
        if update.effective_message:
            await update.effective_message.reply_text("Acesso não autorizado.")
        return False

    async def reply(update: Update, text: str) -> None:
        if update.effective_message:
            await update.effective_message.reply_text(text[:3900])

    async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        await reply(update, """Harrier mobile:
/baixar <url> [...]
/fila | /status | /erros
/monitorar <url> [minutos]
/monitoramentos
/pausar monitor <id> | /retomar monitor <id>
/cancelar tarefa <id>
/albuns [busca] | /album <id>
/renomear_album <id> <nome>
/pastas
/jobs | /raspar <canal> [telefone]
/job <id>
/pausar job <id> | /retomar job <id>
/parar job <id> | /reiniciar job <id>
/sessoes""")

    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await ajuda(update, context)

    async def baixar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        urls = context.args or []
        if not urls:
            await reply(update, "Uso: /baixar <url> [outras_urls]")
            return
        try:
            result = await client.request("POST", "/automation/enqueue", json={"urls": urls})
            await reply(update, f"{result['count']} tarefa(s) adicionada(s) à fila.")
        except Exception as exc:
            await reply(update, f"Falha ao adicionar download: {exc}")

    async def fila(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        try:
            tasks = await client.request("GET", "/automation/tasks", params={"limit": 20})
            if not tasks:
                await reply(update, "Fila vazia.")
                return
            await reply(update, "\n".join(f"#{row['id']} {row['status']} {row.get('album_name') or '-'} {row.get('file_name') or ''}" for row in tasks))
        except Exception as exc:
            await reply(update, f"Falha ao consultar fila: {exc}")

    async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        try:
            result = await client.request("GET", "/automation/status")
            task_text = ", ".join(f"{key}={value}" for key, value in result.get("tasks", {}).items()) or "vazia"
            active_jobs = sum(1 for job in result.get("jobs", []) if job.get("status") in {"running", "paused", "waiting", "pending"})
            await reply(update, f"Downloads: {task_text}\nÁlbuns: {result.get('albums', 0)}\nMonitores ativos: {result.get('active_monitors', 0)}\nScrapers ativos: {active_jobs}")
        except Exception as exc:
            await reply(update, f"Falha no status: {exc}")

    async def monitorar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        args = context.args or []
        if not args:
            await reply(update, "Uso: /monitorar <url_bunkr> [minutos]")
            return
        try:
            minutes = max(1, int(args[1])) if len(args) > 1 else 60
            result = await client.request("POST", "/automation/monitors", json={"url": args[0], "interval_seconds": minutes * 60})
            await reply(update, f"Monitor #{result['id']} ativo a cada {minutes} minuto(s).")
        except Exception as exc:
            await reply(update, f"Falha no monitoramento: {exc}")

    async def monitoramentos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        try:
            rows = await client.request("GET", "/automation/monitors")
            await reply(update, "\n".join(f"#{row['id']} {'ativo' if row['active'] else 'pausado'} novos={row['new_count']} {row['url']}" for row in rows) or "Nenhum monitoramento.")
        except Exception as exc:
            await reply(update, f"Falha ao consultar monitores: {exc}")

    async def albums(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        try:
            rows = await client.request("GET", "/automation/albums", params={"query": " ".join(context.args) if context.args else None, "limit": 30})
            await reply(update, "\n".join(f"#{row['id']} {row['album_name']} ({row['completed_count']}/{row['total_count']}) {'REVISAR' if row['review_required'] else ''}" for row in rows) or "Nenhum álbum.")
        except Exception as exc:
            await reply(update, f"Falha ao consultar álbuns: {exc}")

    async def album(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        if not context.args or not context.args[0].isdigit():
            await reply(update, "Uso: /album <id>")
            return
        try:
            row = await client.request("GET", f"/automation/albums/{int(context.args[0])}")
            await reply(update, f"#{row['id']} {row['album_name']}\nStatus: {row['status']}\nArquivos: {len(row.get('files', []))}\nPasta: {row.get('local_path') or 'ainda não definida'}\nNome: {row['name_source']}" + ("\nREVISAR NOME" if row['review_required'] else ""))
        except Exception as exc:
            await reply(update, f"Álbum não encontrado: {exc}")

    async def renomear_album(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        if len(context.args or []) < 2 or not context.args[0].isdigit():
            await reply(update, "Uso: /renomear_album <id> <novo nome>")
            return
        try:
            row = await client.request("PATCH", f"/automation/albums/{int(context.args[0])}", json={"name": " ".join(context.args[1:])})
            await reply(update, f"Álbum renomeado: {row.get('album_name')}\nPasta: {row.get('local_path')}")
        except Exception as exc:
            await reply(update, f"Falha ao renomear: {exc}")

    async def pastas(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        try:
            rows = await client.request("GET", "/automation/albums", params={"limit": 30})
            paths = [f"#{row['id']} {row.get('local_path') or 'aguardando download'}" for row in rows]
            await reply(update, "\n".join(paths) or "Nenhuma pasta criada.")
        except Exception as exc:
            await reply(update, f"Falha ao consultar pastas: {exc}")

    async def jobs(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        try:
            rows = await client.request("GET", "/jobs")
            await reply(update, "\n".join(f"{row['id']} {row['status']} {row.get('channel_title') or row['channel_target']}" for row in rows[:20]) or "Nenhum scraper.")
        except Exception as exc:
            await reply(update, f"Falha ao consultar scrapers: {exc}")

    async def raspar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        args = context.args or []
        if not args:
            await reply(update, "Uso: /raspar <canal> [telefone]")
            return
        try:
            sessions = await client.request("GET", "/auth/sessions")
            phone = args[1] if len(args) > 1 else (sessions[0]["phone"] if len(sessions) == 1 else None)
            if not phone:
                await reply(update, "Há várias sessões. Use /sessoes e informe o telefone: /raspar <canal> <telefone>")
                return
            result = await client.request("POST", "/jobs", json={"channel_target": args[0], "session_phone": phone, "options": {"download_media": True, "scrape_text": True}})
            await reply(update, f"Scraper iniciado: {result['job_id']}")
        except Exception as exc:
            await reply(update, f"Falha ao iniciar scraper: {exc}")

    async def job_detail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        if not context.args:
            await reply(update, "Uso: /job <id>")
            return
        try:
            row = await client.request("GET", f"/jobs/{context.args[0]}")
            await reply(update, f"{row['id']}\nCanal: {row.get('channel_title') or row['channel_target']}\nStatus: {row['status']}\nMensagens: {row.get('progress_messages', 0)}\nMídias: {row.get('progress_media', 0)}")
        except Exception as exc:
            await reply(update, f"Job não encontrado: {exc}")

    async def sessions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        rows = await client.request("GET", "/auth/sessions")
        await reply(update, "\n".join(f"{row['phone']} {row.get('display_name') or ''}" for row in rows) or "Nenhuma sessão.")

    async def action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        args = context.args or []
        if len(args) != 2 or not args[1].isdigit() or args[0] not in {"monitor", "job", "tarefa"}:
            await reply(update, "Uso: /pausar|retomar|parar|cancelar <monitor|job|tarefa> <id>")
            return
        command = update.effective_message.text.split()[0].lstrip("/").split("@")[0]
        kind, item_id = args[0], int(args[1])
        try:
            if kind == "monitor":
                active = command == "retomar"
                await client.request("PATCH", f"/automation/monitors/{item_id}", params={"active": active})
            elif kind == "tarefa":
                await client.request("POST", f"/automation/tasks/{item_id}/cancel")
            else:
                mapping = {"pausar": "pause", "retomar": "resume", "parar": "stop", "reiniciar": "restart", "cancelar": "stop"}
                await client.request("PATCH", f"/jobs/{item_id}", json={"action": mapping[command]})
            await reply(update, "Comando executado.")
        except Exception as exc:
            await reply(update, f"Falha ao executar comando: {exc}")

    async def erros(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await guard(update):
            return
        tasks = await client.request("GET", "/automation/tasks", params={"limit": 50})
        jobs = await client.request("GET", "/jobs")
        lines = [f"tarefa #{row['id']}: {row['error_message']}" for row in tasks if row.get("status") == "failed" and row.get("error_message")]
        lines.extend(f"job {row['id']}: {row['error_message']}" for row in jobs if row.get("status") == "failed" and row.get("error_message"))
        await reply(update, "\n".join(lines[-20:]) or "Nenhum erro registrado.")

    handlers: dict[str, Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]] = {
        "start": start, "ajuda": ajuda, "baixar": baixar, "fila": fila, "status": status,
        "monitorar": monitorar, "monitoramentos": monitoramentos, "albuns": albums, "album": album,
        "renomear_album": renomear_album, "pastas": pastas, "jobs": jobs, "raspar": raspar, "job": job_detail,
        "sessoes": sessions, "erros": erros,
    }
    application = Application.builder().token(settings.telegram_bot_token).build()
    for name, handler in handlers.items():
        application.add_handler(CommandHandler(name, handler))
    for name in ("pausar", "retomar", "parar", "reiniciar", "cancelar"):
        application.add_handler(CommandHandler(name, action))
    return application
