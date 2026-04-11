import asyncio
import io
import base64
import qrcode
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError
from config import settings
from database import upsert_session, get_session


_pending_clients: dict[str, TelegramClient] = {}
_phone_code_hashes: dict[str, str] = {}
_qr_clients: dict[str, TelegramClient] = {}
_qr_login_objects: dict[str, object] = {}


def _make_lean_client(session: str = "", api_id: int = 0, api_hash: str = "") -> TelegramClient:
    return TelegramClient(
        StringSession(session),
        api_id,
        api_hash,
        receive_updates=False,
        flood_sleep_threshold=0,
    )


async def _get_api_id() -> int:
    from database import get_setting
    stored = await get_setting("api_id")
    return int(stored) if stored else settings.api_id


async def _get_api_hash() -> str:
    from database import get_setting
    stored = await get_setting("api_hash")
    return stored if stored else settings.api_hash


async def _validated_credentials() -> tuple[int, str]:
    api_id = await _get_api_id()
    api_hash = await _get_api_hash()
    if not api_id or not api_hash:
        raise ValueError("API_ID and API_HASH must be configured in Settings before authenticating")
    return api_id, api_hash


async def _disconnect_safely(client: TelegramClient):
    try:
        await client.disconnect()
    except Exception:
        pass


async def request_code(phone: str) -> str:
    api_id, api_hash = await _validated_credentials()
    old = _pending_clients.pop(phone, None)
    if old:
        await _disconnect_safely(old)
    client = _make_lean_client(api_id=api_id, api_hash=api_hash)
    await client.connect()
    result = await client.send_code_request(phone)
    _pending_clients[phone] = client
    _phone_code_hashes[phone] = result.phone_code_hash
    return result.phone_code_hash


async def verify_code(phone: str, code: str, password: str | None = None) -> dict:
    client = _pending_clients.get(phone)
    if not client:
        raise ValueError("No pending auth session for this phone number")
    phone_code_hash = _phone_code_hashes.get(phone)
    try:
        await client.sign_in(phone, code, phone_code_hash=phone_code_hash)
    except SessionPasswordNeededError:
        if not password:
            raise ValueError("Two-factor authentication password required")
        await client.sign_in(password=password)

    me = await client.get_me()
    session_string = client.session.save()
    display_name = f"{me.first_name or ''} {me.last_name or ''}".strip()
    await upsert_session(phone, session_string, display_name, me.username or "")

    _pending_clients.pop(phone, None)
    _phone_code_hashes.pop(phone, None)
    await _disconnect_safely(client)

    return {"phone": phone, "display_name": display_name, "username": me.username}


async def generate_qr(session_id: str) -> str:
    api_id, api_hash = await _validated_credentials()

    old_client = _qr_clients.pop(session_id, None)
    _qr_login_objects.pop(session_id, None)
    if old_client:
        await _disconnect_safely(old_client)

    client = TelegramClient(
        StringSession(""),
        api_id,
        api_hash,
        flood_sleep_threshold=0,
    )
    await client.connect()
    _qr_clients[session_id] = client

    qr_login = await client.qr_login()
    _qr_login_objects[session_id] = qr_login

    img = qrcode.make(qr_login.url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return f"data:image/png;base64,{base64.b64encode(buf.read()).decode()}"


async def poll_qr(session_id: str) -> dict | None:
    client = _qr_clients.get(session_id)
    qr_login = _qr_login_objects.get(session_id)
    if not client or not qr_login:
        return None

    try:
        await qr_login.wait(timeout=3)
    except asyncio.TimeoutError:
        return None
    except SessionPasswordNeededError:
        raise
    except Exception:
        return None

    me = await client.get_me()
    if not me:
        return None

    session_string = client.session.save()
    display_name = f"{me.first_name or ''} {me.last_name or ''}".strip()
    effective_phone = str(getattr(me, "phone", None) or me.id)
    await upsert_session(effective_phone, session_string, display_name, me.username or "")

    _qr_clients.pop(session_id, None)
    _qr_login_objects.pop(session_id, None)
    await _disconnect_safely(client)

    return {"phone": effective_phone, "display_name": display_name, "username": me.username}


async def get_authenticated_client(phone: str, receive_updates: bool = False) -> TelegramClient:
    session_row = await get_session(phone)
    if not session_row:
        raise ValueError(f"No session found for {phone}")
    api_id, api_hash = await _validated_credentials()
    if receive_updates:
        client = TelegramClient(
            StringSession(session_row["session_string"]),
            api_id,
            api_hash,
            flood_sleep_threshold=60,
        )
    else:
        client = _make_lean_client(session=session_row["session_string"], api_id=api_id, api_hash=api_hash)
    await client.connect()
    if not await client.is_user_authorized():
        await _disconnect_safely(client)
        raise ValueError(f"Session for {phone} is no longer valid")
    return client


async def logout(phone: str):
    session_row = await get_session(phone)
    if session_row:
        try:
            api_id, api_hash = await _validated_credentials()
            client = _make_lean_client(session=session_row["session_string"], api_id=api_id, api_hash=api_hash)
            await client.connect()
            await client.log_out()
            await _disconnect_safely(client)
        except Exception:
            pass
    from database import delete_session
    await delete_session(phone)
