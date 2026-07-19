from pydantic import BaseModel
from typing import Any


class RequestCodeRequest(BaseModel):
    phone: str


class VerifyCodeRequest(BaseModel):
    phone: str
    code: str
    password: str | None = None


class CreateJobRequest(BaseModel):
    channel_target: str
    session_phone: str
    options: dict[str, Any] = {}


class PatchJobRequest(BaseModel):
    action: str
    options: dict[str, Any] | None = None


class UpdateSettingsRequest(BaseModel):
    api_id: int | None = None
    api_hash: str | None = None
    download_dir: str | None = None
    download_dirs: list[str] | None = None
    webhook_url: str | None = None
    webhook_keywords: str | None = None


class RepostAlbumsRequest(BaseModel):
    selected_albums: list[str]
    destination: str
    session_phone: str | None = None
    interval_seconds: int = 0
    skip_duplicates: bool = True


class RepostJobMediaRequest(BaseModel):
    destination: str | None = None
    session_phone: str | None = None
    interval_seconds: int = 0
    skip_duplicates: bool = True


class AutomationEnqueueRequest(BaseModel):
    urls: list[str]


class AutomationMonitorRequest(BaseModel):
    url: str
    interval_seconds: int = 3600


class AutomationRenameRequest(BaseModel):
    name: str
