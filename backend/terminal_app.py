from __future__ import annotations

import json
from typing import Any

import httpx
from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, VerticalScroll
from textual.widgets import (
    Button, Checkbox, DataTable, Footer, Header, Input, Label, Log,
    Select, Static, TabbedContent, TabPane,
)


class HarrierApi:
    def __init__(self, base_url: str, token: str = "") -> None:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.client = httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers, timeout=30)

    async def request(self, method: str, path: str, **kwargs) -> Any:
        response = await self.client.request(method, path, **kwargs)
        response.raise_for_status()
        if not response.content:
            return None
        return response.json()

    async def close(self) -> None:
        await self.client.aclose()

    async def download(self, path: str, target: str) -> None:
        async with self.client.stream("GET", path) as response:
            response.raise_for_status()
            with open(target, "wb") as handle:
                async for chunk in response.aiter_bytes():
                    handle.write(chunk)


class HarrierTerminal(App):
    TITLE = "Harrier Terminal"
    SUB_TITLE = "Telegram scraping and repost pipeline"
    CSS = """
    Screen { background: $surface; }
    TabPane { padding: 1 2; }
    .form { height: auto; max-width: 100; }
    .row { height: auto; margin-bottom: 1; }
    .grow { width: 1fr; }
    Input, Select { margin: 0 1 1 0; }
    Button { margin: 0 1 1 0; }
    DataTable { height: 1fr; min-height: 8; }
    #job-info, #status, #lookup-result { padding: 1; height: auto; }
    #job-log { height: 12; border: solid $primary; }
    #settings-scroll, #new-scroll, #tools-scroll, #auth-scroll { height: 1fr; }
    """
    BINDINGS = [
        ("r", "refresh", "Refresh"), ("n", "new_job", "New job"),
        ("c", "continue_job", "Continue"), ("p", "pause_resume", "Pause/Resume"),
        ("s", "stop_job", "Stop"), ("q", "quit", "Quit"),
    ]

    def __init__(self, base_url: str, token: str = "", local: bool = False) -> None:
        super().__init__()
        self.api = HarrierApi(base_url, token)
        self.base_url = base_url
        self.token = token
        self.local = local
        self.selected_job_id: str | None = None
        self.jobs: list[dict] = []
        self.loaded_channel_phone: str | None = None
        self.session_options: tuple[tuple[str, str], ...] = ()

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(initial="jobs"):
            with TabPane("Jobs", id="jobs"):
                connection = f"Connected to {self.base_url}"
                if self.local and self.token:
                    connection += f"  |  LAN token: {self.token}"
                yield Static(connection, id="status")
                with Horizontal(classes="row"):
                    yield Button("Refresh", id="refresh", variant="primary")
                    yield Button("Open selected", id="open-job")
                    yield Button("Pause/Resume", id="pause-resume")
                    yield Button("Stop", id="stop-job", variant="warning")
                    yield Button("Continue", id="continue-job", variant="success")
                    yield Button("Export JSON", id="export-json")
                    yield Button("Export ZIP", id="export-zip")
                yield DataTable(id="jobs-table", cursor_type="row", zebra_stripes=True)
            with TabPane("New scrape", id="new"):
                with VerticalScroll(id="new-scroll"):
                    yield Label("Telegram session")
                    yield Select([], id="new-session", prompt="Authenticate an account first")
                    with Horizontal(classes="row"):
                        yield Label("Channels and groups already available to this account", classes="grow")
                        yield Button("Refresh channels", id="refresh-channels")
                    yield Select([], id="new-channel-select", prompt="Select a channel or group")
                    yield Label("Or enter a channel / username / link manually")
                    yield Input(placeholder="@source, t.me/source, or channel ID", id="new-channel")
                    yield Checkbox("Download media", value=True, id="new-download")
                    yield Checkbox("Save message text", value=True, id="new-text")
                    yield Checkbox("Automatically repost downloaded media", id="new-repost")
                    yield Label("Destination channel (when automatic repost is enabled)")
                    yield Select([], id="new-destination-select", prompt="Select the destination channel")
                    yield Input(placeholder="Or enter @destination manually", id="new-destination")
                    yield Input(placeholder="Message limit (0 = unlimited)", id="new-message-limit", type="integer")
                    yield Input(placeholder="Media limit (0 = unlimited)", id="new-media-limit", type="integer")
                    yield Checkbox("Continuous scraping — keep checking for new messages", id="new-continuous")
                    yield Static(
                        "After one scraping cycle finishes, Harrier waits and checks the same channel again. "
                        "Use this only when you want ongoing monitoring.",
                    )
                    yield Label("Wait between checks (minutes)")
                    yield Input(value="5", placeholder="5 minutes", id="new-interval", type="integer")
                    yield Button("Start scraping", id="create-job", variant="success")
            with TabPane("Job detail", id="detail"):
                yield Static("Select a job from the Jobs tab.", id="job-info")
                with Horizontal(classes="row"):
                    yield Button("Refresh", id="refresh-detail")
                    yield Button("Continue", id="detail-continue", variant="success")
                    yield Button("Stop", id="detail-stop", variant="warning")
                yield DataTable(id="repost-table", cursor_type="row", zebra_stripes=True)
                yield Log(id="job-log", highlight=True)
            with TabPane("Authentication", id="auth"):
                with VerticalScroll(id="auth-scroll"):
                    yield Label("Phone number with country code")
                    yield Input(placeholder="+5511999999999", id="auth-phone")
                    yield Button("Request code", id="request-code", variant="primary")
                    yield Label("Telegram code")
                    yield Input(placeholder="12345", id="auth-code")
                    yield Label("2FA password, if enabled")
                    yield Input(password=True, id="auth-password")
                    yield Button("Verify and save session", id="verify-code", variant="success")
                    yield Static("", id="auth-status")
            with TabPane("Tools", id="tools"):
                with VerticalScroll(id="tools-scroll"):
                    yield Label("User lookup")
                    yield Input(placeholder="@username or phone", id="lookup-query")
                    yield Select([], id="lookup-session", prompt="Telegram session")
                    yield Button("Lookup", id="lookup", variant="primary")
                    yield Static("", id="lookup-result")
                    yield Label("Download direct/Bunkr URLs (one per line)")
                    yield Input(placeholder="https://...", id="automation-url")
                    yield Button("Queue URL", id="queue-url", variant="success")
                    yield Label("Monitor a Bunkr album")
                    yield Input(placeholder="https://bunkr...", id="monitor-url")
                    yield Input(value="60", placeholder="Interval in minutes", id="monitor-interval", type="integer")
                    yield Button("Create monitor", id="create-monitor")
                    yield Label("Repost saved albums (comma-separated album IDs)")
                    yield Input(placeholder="job:grouped-id, ...", id="album-ids")
                    yield Input(placeholder="@destination", id="album-destination")
                    yield Button("Repost albums", id="repost-albums")
                    yield DataTable(id="automation-table", cursor_type="row", zebra_stripes=True)
            with TabPane("Settings", id="settings"):
                with VerticalScroll(id="settings-scroll"):
                    yield Label("Telegram API ID")
                    yield Input(id="settings-api-id", type="integer")
                    yield Label("Telegram API Hash")
                    yield Input(id="settings-api-hash")
                    yield Label("Download directories (one per line or separated by semicolon)")
                    yield Input(id="settings-download-dirs")
                    yield Label("Webhook URL")
                    yield Input(id="settings-webhook")
                    yield Label("Webhook keywords, comma separated")
                    yield Input(id="settings-keywords")
                    yield Button("Save settings", id="save-settings", variant="success")
        yield Footer()

    async def on_mount(self) -> None:
        jobs_table = self.query_one("#jobs-table", DataTable)
        jobs_table.add_columns("Status", "Channel", "Messages", "Media", "Checkpoint", "Job ID")
        repost = self.query_one("#repost-table", DataTable)
        repost.add_columns("State", "Items", "Attempts", "Destination", "Error")
        automation = self.query_one("#automation-table", DataTable)
        automation.add_columns("State", "File", "Album", "Error")
        await self.refresh_all()
        self.set_interval(3, self.refresh_all)

    def _notice(self, message: str, severity: str = "information") -> None:
        self.notify(message, severity=severity, timeout=5)

    async def _safe(self, coro, success: str | None = None):
        try:
            result = await coro
            if success:
                self._notice(success)
            return result
        except httpx.HTTPStatusError as exc:
            try:
                detail = exc.response.json().get("detail", exc.response.text)
            except Exception:
                detail = exc.response.text
            self._notice(str(detail), "error")
        except Exception as exc:
            self._notice(str(exc), "error")
        return None

    async def refresh_all(self) -> None:
        await self.refresh_jobs()
        await self.refresh_sessions()
        await self.refresh_automation()
        if self.selected_job_id:
            await self.refresh_detail()

    async def refresh_jobs(self) -> None:
        rows = await self._safe(self.api.request("GET", "/jobs"))
        if rows is None:
            return
        self.jobs = rows
        table = self.query_one("#jobs-table", DataTable)
        table.clear()
        for job in rows:
            table.add_row(
                job.get("status", ""), job.get("channel_title") or job.get("channel_target", ""),
                str(job.get("progress_messages", 0)), str(job.get("progress_media", 0)),
                str(job.get("watermark", 0)), job.get("id", ""), key=job.get("id"),
            )

    async def refresh_sessions(self) -> None:
        sessions = await self._safe(self.api.request("GET", "/auth/sessions"))
        if sessions is None:
            return
        options = [((item.get("display_name") or item["phone"]), item["phone"]) for item in sessions]
        signature = tuple((str(label), str(value)) for label, value in options)
        if signature == self.session_options:
            return
        self.session_options = signature
        for selector in ("#new-session", "#lookup-session"):
            widget = self.query_one(selector, Select)
            current = widget.value
            widget.set_options(options)
            if current in {value for _, value in options}:
                widget.value = current
            elif options:
                widget.value = options[0][1]

    async def load_channels(self, refresh: bool = False) -> None:
        session = self.query_one("#new-session", Select).value
        if session is Select.BLANK:
            self.query_one("#new-channel-select", Select).set_options([])
            return
        channels = await self._safe(self.api.request(
            "GET", "/channels", params={"phone": session, "refresh": str(refresh).lower()},
        ))
        if channels is None or not isinstance(channels, list):
            return
        options = []
        for channel in channels:
            target = f"@{channel['username']}" if channel.get("username") else f"-100{channel['id']}"
            kind = "forum" if channel.get("is_forum") else channel.get("type", "channel")
            options.append((f"{channel.get('name') or target}  [{kind}]", target))
        selector = self.query_one("#new-channel-select", Select)
        current_source = selector.value
        destination_selector = self.query_one("#new-destination-select", Select)
        current_destination = destination_selector.value
        available_values = {value for _, value in options}
        phone_changed = self.loaded_channel_phone != str(session)
        selector.set_options(options)
        destination_selector.set_options(options)
        if current_source in available_values:
            selector.value = current_source
        elif options:
            selector.value = options[0][1]
        if current_destination in available_values:
            destination_selector.value = current_destination
        self.loaded_channel_phone = str(session)
        if refresh or phone_changed:
            self._notice(f"Loaded {len(options)} channels and groups")

    async def refresh_detail(self) -> None:
        job = await self._safe(self.api.request("GET", f"/jobs/{self.selected_job_id}"))
        tasks = await self._safe(self.api.request("GET", f"/jobs/{self.selected_job_id}/repost-tasks"))
        if job:
            self.query_one("#job-info", Static).update(
                f"[b]{job.get('channel_title') or job.get('channel_target')}[/b]  "
                f"status={job.get('status')}  checkpoint={job.get('watermark', 0)}  "
                f"messages={job.get('progress_messages', 0)}  media={job.get('progress_media', 0)}"
            )
        if tasks is not None:
            table = self.query_one("#repost-table", DataTable)
            table.clear()
            for task in tasks:
                table.add_row(task["status"], str(task.get("item_count", 0)), str(task.get("attempts", 0)), task["destination"], task.get("last_error") or "")

    async def refresh_automation(self) -> None:
        tasks = await self._safe(self.api.request("GET", "/automation/tasks", params={"limit": 50}))
        if tasks is None:
            return
        table = self.query_one("#automation-table", DataTable)
        table.clear()
        for task in tasks:
            table.add_row(task.get("status", ""), task.get("file_name", ""), task.get("album_name", ""), task.get("error_message") or "")

    async def action_refresh(self) -> None:
        await self.refresh_all()

    async def action_new_job(self) -> None:
        self.query_one(TabbedContent).active = "new"

    async def action_continue_job(self) -> None:
        await self._job_action("continue")

    async def action_pause_resume(self) -> None:
        job = next((item for item in self.jobs if item["id"] == self.selected_job_id), None)
        await self._job_action("resume" if job and job.get("status") == "paused" else "pause")

    async def action_stop_job(self) -> None:
        await self._job_action("stop")

    async def _job_action(self, action: str) -> None:
        if not self.selected_job_id:
            self._notice("Select a job first", "warning")
            return
        await self._safe(self.api.request("PATCH", f"/jobs/{self.selected_job_id}", json={"action": action}), f"Job action: {action}")
        await self.refresh_all()

    async def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "jobs-table":
            self.selected_job_id = str(event.row_key.value)
            await self.refresh_detail()
            self.query_one(TabbedContent).active = "detail"

    def _value(self, selector: str) -> str:
        return self.query_one(selector, Input).value.strip()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id in {"refresh", "refresh-detail"}:
            await self.refresh_all()
        elif button_id == "open-job":
            table = self.query_one("#jobs-table", DataTable)
            if table.row_count:
                self.selected_job_id = str(table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value)
                await self.refresh_detail()
                self.query_one(TabbedContent).active = "detail"
        elif button_id in {"continue-job", "detail-continue"}:
            await self._job_action("continue")
        elif button_id in {"stop-job", "detail-stop"}:
            await self._job_action("stop")
        elif button_id == "pause-resume":
            await self.action_pause_resume()
        elif button_id == "create-job":
            await self.create_job()
        elif button_id == "refresh-channels":
            await self.load_channels(refresh=True)
        elif button_id == "request-code":
            await self._safe(self.api.request("POST", "/auth/request-code", json={"phone": self._value("#auth-phone")}), "Code requested")
        elif button_id == "verify-code":
            result = await self._safe(self.api.request("POST", "/auth/verify-code", json={
                "phone": self._value("#auth-phone"), "code": self._value("#auth-code"),
                "password": self._value("#auth-password") or None,
            }), "Telegram session saved")
            if result:
                self.query_one("#auth-status", Static).update(json.dumps(result, ensure_ascii=False, indent=2))
                await self.refresh_sessions()
        elif button_id == "lookup":
            session = self.query_one("#lookup-session", Select).value
            result = await self._safe(self.api.request("GET", "/lookup", params={"query": self._value("#lookup-query"), "phone": session}))
            if result:
                self.query_one("#lookup-result", Static).update(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        elif button_id == "queue-url":
            url = self._value("#automation-url")
            await self._safe(self.api.request("POST", "/automation/enqueue", json={"urls": [url]}), "URL queued")
            await self.refresh_automation()
        elif button_id == "create-monitor":
            minutes = int(self._value("#monitor-interval") or 60)
            await self._safe(self.api.request("POST", "/automation/monitors", json={
                "url": self._value("#monitor-url"), "interval_seconds": max(60, minutes * 60),
            }), "Monitor created")
        elif button_id == "repost-albums":
            album_ids = [item.strip() for item in self._value("#album-ids").split(",") if item.strip()]
            session = self.query_one("#lookup-session", Select).value
            await self._safe(self.api.request("POST", "/repost/albums", json={
                "selected_albums": album_ids, "destination": self._value("#album-destination"),
                "session_phone": None if session is Select.BLANK else session,
                "skip_duplicates": True,
            }), "Album repost queued")
        elif button_id in {"export-json", "export-zip"}:
            if not self.selected_job_id:
                self._notice("Select a job first", "warning")
            else:
                kind = button_id.removeprefix("export-")
                target = f"harrier-{self.selected_job_id}.{kind}"
                await self._safe(self.api.download(f"/export/{self.selected_job_id}/{kind}", target), f"Saved {target}")
        elif button_id == "save-settings":
            await self.save_settings()

    async def create_job(self) -> None:
        repost = self.query_one("#new-repost", Checkbox).value
        selected_destination = self.query_one("#new-destination-select", Select).value
        destination = self._value("#new-destination") or (
            "" if selected_destination is Select.BLANK else str(selected_destination)
        )
        session = self.query_one("#new-session", Select).value
        if session is Select.BLANK:
            self._notice("Authenticate a Telegram account first", "error")
            return
        selected_channel = self.query_one("#new-channel-select", Select).value
        manual_channel = self._value("#new-channel")
        channel_target = manual_channel or ("" if selected_channel is Select.BLANK else str(selected_channel))
        if not channel_target:
            self._notice("Select a channel or enter one manually", "error")
            return
        if repost and not destination:
            self._notice("Select or enter a destination channel", "error")
            return
        interval_minutes = max(1, int(self._value("#new-interval") or 5))
        payload = {
            "channel_target": channel_target, "session_phone": session,
            "options": {
                "download_media": self.query_one("#new-download", Checkbox).value,
                "scrape_text": self.query_one("#new-text", Checkbox).value,
                "send_to_destination": repost,
                "destination_channel": destination if repost else "",
                "message_limit": int(self._value("#new-message-limit") or 0),
                "media_limit": int(self._value("#new-media-limit") or 0),
                "continuous": self.query_one("#new-continuous", Checkbox).value,
                "continuous_interval": interval_minutes * 60,
            },
        }
        result = await self._safe(self.api.request("POST", "/jobs", json=payload), "Scraping started")
        if result:
            self.selected_job_id = result["job_id"]
            await self.refresh_all()
            self.query_one(TabbedContent).active = "detail"

    async def save_settings(self) -> None:
        dirs = [item.strip() for item in self._value("#settings-download-dirs").replace(";", "\n").splitlines() if item.strip()]
        payload = {
            "api_id": int(self._value("#settings-api-id") or 0),
            "api_hash": self._value("#settings-api-hash"), "download_dirs": dirs,
            "webhook_url": self._value("#settings-webhook"),
            "webhook_keywords": self._value("#settings-keywords"),
        }
        await self._safe(self.api.request("POST", "/settings", json=payload), "Settings saved")

    async def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        if event.pane.id == "settings":
            data = await self._safe(self.api.request("GET", "/settings"))
            if data:
                self.query_one("#settings-api-id", Input).value = str(data.get("api_id") or "")
                self.query_one("#settings-api-hash", Input).value = str(data.get("api_hash") or "")
                self.query_one("#settings-download-dirs", Input).value = "; ".join(data.get("download_dirs") or [])
                self.query_one("#settings-webhook", Input).value = data.get("webhook_url") or ""
                self.query_one("#settings-keywords", Input).value = data.get("webhook_keywords") or ""

    async def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "new-session" and event.value is not Select.BLANK:
            if str(event.value) != self.loaded_channel_phone:
                await self.load_channels()

    async def on_unmount(self) -> None:
        await self.api.close()
