import base64
import io
import random
from telethon.tl.functions.users import GetFullUserRequest
from telethon.tl.functions.contacts import ImportContactsRequest, DeleteContactsRequest
from telethon.tl.types import InputPhoneContact
from auth import get_authenticated_client


def _status_str(status) -> str:
    name = type(status).__name__ if status else ""
    return {
        "UserStatusOnline": "online",
        "UserStatusOffline": "offline",
        "UserStatusRecently": "recently",
        "UserStatusLastWeek": "last week",
        "UserStatusLastMonth": "last month",
    }.get(name, "unknown")


def _is_phone(query: str) -> bool:
    stripped = query.strip().lstrip("+")
    return stripped.isdigit() and 7 <= len(stripped) <= 15


async def _lookup_by_phone(client, phone_number: str):
    contact = InputPhoneContact(
        client_id=random.randint(0, 2**63),
        phone=phone_number,
        first_name="x",
        last_name="",
    )
    result = await client(ImportContactsRequest([contact]))
    if not result.users:
        raise ValueError("No Telegram account found for that phone number")
    entity = result.users[0]
    try:
        await client(DeleteContactsRequest([entity]))
    except Exception:
        pass
    return entity


async def lookup_user(query: str, phone: str) -> dict:
    client = await get_authenticated_client(phone)
    try:
        target = query.strip()

        if _is_phone(target):
            normalized = target if target.startswith("+") else "+" + target
            entity = await _lookup_by_phone(client, normalized)
        else:
            entity = await client.get_entity(target.lstrip("@"))

        full = await client(GetFullUserRequest(entity))
        bio = getattr(full.full_user, "about", None)

        photos = []
        async for photo in client.iter_profile_photos(entity, limit=10):
            buf = io.BytesIO()
            await client.download_media(photo, file=buf)
            buf.seek(0)
            photos.append("data:image/jpeg;base64," + base64.b64encode(buf.read()).decode())

        return {
            "id": entity.id,
            "username": getattr(entity, "username", None),
            "first_name": getattr(entity, "first_name", None),
            "last_name": getattr(entity, "last_name", None),
            "phone": getattr(entity, "phone", None),
            "bio": bio,
            "is_verified": bool(getattr(entity, "verified", False)),
            "is_bot": bool(getattr(entity, "bot", False)),
            "is_premium": bool(getattr(entity, "premium", False)),
            "is_fake": bool(getattr(entity, "fake", False)),
            "is_scam": bool(getattr(entity, "scam", False)),
            "last_seen": _status_str(getattr(entity, "status", None)),
            "photos": photos,
        }
    finally:
        await client.disconnect()
