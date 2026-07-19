import pytest

from terminal_app import HarrierTerminal


@pytest.mark.asyncio
async def test_terminal_renders_on_desktop_and_android_sizes(monkeypatch):
    channel_requests = 0

    async def fake_request(method, path, **kwargs):
        nonlocal channel_requests
        if path == "/jobs":
            return [{
                "id": "job-1", "status": "completed", "channel_target": "source",
                "progress_messages": 4, "progress_media": 2, "watermark": 99,
            }]
        if path == "/auth/sessions":
            return [{"phone": "+5511", "display_name": "Test"}]
        if path == "/channels":
            channel_requests += 1
            return [
                {"id": 123, "name": "Updates", "username": "updates", "type": "channel", "is_forum": False},
                {"id": 456, "name": "Selected", "username": "selected", "type": "channel", "is_forum": False},
            ]
        if path == "/automation/tasks":
            return []
        if path == "/jobs/job-1":
            return {"id": "job-1", "status": "completed", "channel_target": "source", "watermark": 99}
        if path == "/jobs/job-1/repost-tasks":
            return []
        return {}

    for size in ((100, 35), (50, 20)):
        app = HarrierTerminal("http://test")
        monkeypatch.setattr(app.api, "request", fake_request)
        async with app.run_test(size=size) as pilot:
            await pilot.pause(0.2)
            assert app.query_one("#jobs-table").row_count == 1
            assert len(app.query("TabPane")) == 6
            await app.load_channels()
            assert app.query_one("#new-channel-select").value == "@updates"
            app.query_one("#new-channel-select").value = "@selected"
            app.query_one("#new-destination-select").value = "@updates"
            requests_before_refresh = channel_requests
            await app.refresh_all()
            assert channel_requests == requests_before_refresh
            assert app.query_one("#new-channel-select").value == "@selected"
            assert app.query_one("#new-destination-select").value == "@updates"
