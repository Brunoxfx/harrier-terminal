from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    api_id: int = 0
    api_hash: str = ""
    download_dir: str = str(Path.home() / "Downloads" / "Harrier")  # fallback only
    db_path: str = "harrier.db"
    host: str = "0.0.0.0"
    port: int = 8000
    secret_key: str = "harrier-secret-change-me"
    webhook_url: str = ""
    webhook_keywords: str = ""

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
