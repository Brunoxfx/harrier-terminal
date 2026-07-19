import httpx
import pytest

import main


@pytest.mark.asyncio
async def test_remote_api_requires_bearer_token(monkeypatch):
    monkeypatch.setattr(main.settings, "api_token", "secret-token")
    monkeypatch.setattr(main, "_is_loopback", lambda host: False)
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://harrier") as client:
        denied = await client.get("/openapi.json")
        allowed = await client.get("/openapi.json", headers={"Authorization": "Bearer secret-token"})
    assert denied.status_code == 401
    assert allowed.status_code == 200
