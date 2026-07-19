from __future__ import annotations

import os
import tempfile

from telegram_bot import create_application


def acquire_bot_lock():
    path = os.path.join(tempfile.gettempdir(), "harrier-telegram-bot.lock")
    handle = open(path, "a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            handle.write("1")
            handle.flush()
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, OSError) as exc:
        handle.close()
        raise RuntimeError("O bot Telegram do Harrier já está em execução") from exc
    return handle


def main() -> None:
    lock = acquire_bot_lock()
    application = create_application()
    try:
        application.run_polling(allowed_updates=None)
    finally:
        lock.close()


if __name__ == "__main__":
    main()
