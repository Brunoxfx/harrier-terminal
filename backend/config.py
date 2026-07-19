from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
import os


def load_existing_bot_env() -> None:
    """Reuse the configured bot credentials without copying secrets into Harrier."""
    required = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USER_IDS")
    if all(os.getenv(key) for key in required):
        return
    configured = os.getenv("HARRIER_BOT_ENV_FILE", "")
    candidates = [Path(configured)] if configured else []
    candidates.append(
        Path.home()
        / "Documents"
        / "Codex"
        / "2026-07-12"
        / "us"
        / "work"
        / "media_automation_bot"
        / ".env"
    )
    for env_path in candidates:
        if not env_path or not env_path.exists():
            continue
        try:
            for line in env_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                key = key.strip()
                if key in required and not os.getenv(key):
                    os.environ[key] = value.strip().strip("\"'")
        except OSError:
            continue
        if all(os.getenv(key) for key in required):
            return


load_existing_bot_env()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    api_id: int = 0
    api_hash: str = ""
    download_dir: str = str(Path.home() / "Downloads" / "Harrier")  # fallback only
    db_path: str = "harrier.db"
    host: str = "0.0.0.0"
    port: int = 8000
    secret_key: str = "harrier-secret-change-me"
    api_token: str = ""
    webhook_url: str = ""
    webhook_keywords: str = ""
    telegram_bot_token: str = ""
    telegram_allowed_user_ids: str = ""
    internal_api: str = "http://127.0.0.1:8000"
    automation_poll_seconds: int = 5
    automation_monitor_seconds: int = 60

settings = Settings()
