# Harrier

**Telegram Scraping & Intelligence Platform**

Harrier is a web-based tool for scraping Telegram channels and groups, looking up user profiles, and alerting on keyword matches - built as a spiritual successor to [telegram-scraper](https://github.com/unnohwn/telegram-scraper).

![Showcase](docs/Showcase.png)

## What it does

- Scrapes messages, media, and reactions from any Telegram channel or group you have access to
- Supports forum channels with automatic topic separation
- Continuous scraping mode - re-checks for new messages at a configurable interval
- User lookup by phone number or username - pulls profile info, bio, badges, and historic profile photos
- Keyword-based webhook alerts to Discord, Slack, or any custom endpoint
- Exports scraped data as CSV, JSON, or ZIP archive
- Live dashboard with real-time progress via WebSocket

## Stack

- **Backend:** Python, FastAPI, Telethon, SQLite
- **Frontend:** React, Vite

## Requirements

- Python 3.11–3.13 (3.14+ not supported - will auto-install via pyenv if needed)
- Node.js 18+

## Getting started

### Terminal interface (recommended)

Harrier now starts as a keyboard-driven terminal application. Node.js is not required.

Windows PowerShell:

```powershell
.\harrier.ps1
```

Linux:

```bash
chmod +x harrier.sh
./harrier.sh
```

The terminal includes Telegram authentication, jobs, live checkpoints, automatic repost status,
lookup, automation and settings. Press `n` to create a job, `r` to refresh and `q` to exit.

To control a PC from Android on the same trusted network, start the PC with:

```powershell
.\harrier.ps1 -ListenLan
```

Copy the generated token and connect from Termux:

```bash
./harrier.sh --remote http://PC-IP:8000 --token GENERATED_TOKEN
```

For Android/Termux, install the lightweight remote client (it avoids native Rust
build dependencies such as `watchfiles`) and run:

```bash
chmod +x setup-termux.sh harrier.sh
./setup-termux.sh
./harrier.sh --remote http://PC-IP:8000 --token GENERATED_TOKEN
```

Android may stop long background processes. Remote control is recommended for long jobs.

### Optional web interface

The React interface remains available. Use `.\harrier.ps1 -Web` on Windows or the legacy
`./start.sh` flow on Linux when Node.js is installed.

### Legacy web setup

```bash
git clone https://github.com/skuggrev/harrier.git
cd harrier
./start.sh
```

On first run `start.sh` will install Python and frontend dependencies automatically, then start the app.

Opens at `http://localhost:3000`

## Configuration

Everything is configured from the Settings page in the UI - API credentials, download directory, webhook URL, and keywords. Get your API credentials from [my.telegram.org/apps](https://my.telegram.org/apps).

## Local automation and Telegram control bot

Harrier can queue direct URLs and authorized Bunkr albums, organize completed downloads by album, and monitor Bunkr albums without uploading anything automatically to Google Drive. Files are staged first and the final local path is shown in the Automation page.

Set these values in `backend/.env` to enable mobile control:

```env
TELEGRAM_BOT_TOKEN=token-from-botfather
TELEGRAM_ALLOWED_USER_IDS=your-telegram-user-id
HARRIER_INTERNAL_API=http://127.0.0.1:8000
```

If the bot was already configured in `C:\Users\ansel\Documents\Codex\2026-07-12\us\work\media_automation_bot\.env`, Harrier reuses only its Telegram token and authorized user IDs automatically. No token is copied into this repository. Use `HARRIER_BOT_ENV_FILE` when the existing bot `.env` is stored elsewhere.

The bot supports `/baixar`, `/fila`, `/status`, `/monitorar`, `/monitoramentos`, `/albuns`, `/album`, `/renomear_album`, `/jobs`, `/raspar`, `/job`, `/pausar`, `/retomar`, `/parar`, `/reiniciar`, `/cancelar`, `/erros` and `/ajuda`. Unknown Telegram users are rejected.

On Windows, the bot can be started separately with `backend\start_bot.ps1`; the normal `start.sh` flow starts it automatically when `TELEGRAM_BOT_TOKEN` is present.

Once your API ID and API Hash are saved, you need to authenticate your Telegram account. The recommended way is QR code - open Telegram on your phone, go to Settings > Devices > Link Desktop Device, and scan the code shown in the UI. Alternatively you can log in with your phone number and the SMS code Telegram sends you.

## License

MIT - see [LICENSE](LICENSE)

## Support

If you find this useful: [ko-fi.com/skuggrev](https://ko-fi.com/skuggrev)
