import pytest

from config import settings
from config import load_existing_bot_env
from telegram_bot import HarrierApi, allowed_user_ids, create_application


def test_allowed_user_ids_are_parsed(monkeypatch):
    monkeypatch.setattr(settings, "telegram_allowed_user_ids", "12, 34;bad")
    assert allowed_user_ids() == {12, 34}


def test_bot_can_be_created_when_token_is_configured(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "123456:fake")
    app = create_application(HarrierApi("http://127.0.0.1:9"))
    assert len(app.handlers.get(0, [])) >= 10


def test_bot_requires_token(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    with pytest.raises(RuntimeError):
        create_application()


def test_existing_bot_env_can_be_reused(monkeypatch, tmp_path):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_IDS", raising=False)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=external-token\nTELEGRAM_ALLOWED_USER_IDS=123\n", encoding="utf-8")
    monkeypatch.setenv("HARRIER_BOT_ENV_FILE", str(env_path))
    load_existing_bot_env()
    assert __import__("os").environ["TELEGRAM_BOT_TOKEN"] == "external-token"
    assert __import__("os").environ["TELEGRAM_ALLOWED_USER_IDS"] == "123"
