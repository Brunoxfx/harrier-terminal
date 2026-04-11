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


class UpdateSettingsRequest(BaseModel):
    api_id: int | None = None
    api_hash: str | None = None
    download_dir: str | None = None
    webhook_url: str | None = None
    webhook_keywords: str | None = None
