from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import qrcode
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

ROOT = Path(__file__).resolve().parent
STATE_DIR = ROOT / "state"
SESSION_PATH = STATE_DIR / "telegram"
QR_PATH = ROOT / "telegram-login-qr.png"
ENV_PATH = ROOT / ".env"


def load_env() -> None:
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


async def main() -> None:
    load_env()
    api_id = int(os.environ["TELEGRAM_API_ID"])
    api_hash = os.environ["TELEGRAM_API_HASH"]
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    client = TelegramClient(str(SESSION_PATH), api_id, api_hash)
    await client.connect()
    if await client.is_user_authorized():
        me = await client.get_me()
        print(json.dumps({"status": "already_authorized", "user_id": me.id}), flush=True)
        await client.disconnect()
        return

    qr_login = await client.qr_login()
    qrcode.make(qr_login.url).save(QR_PATH)
    print(f"QR_READY:{QR_PATH}", flush=True)
    print("Scan in Telegram: Settings > Devices > Link Desktop Device", flush=True)
    try:
        await qr_login.wait(timeout=120)
    except SessionPasswordNeededError:
        print("TWO_FACTOR_REQUIRED", flush=True)
        await client.disconnect()
        raise SystemExit(3)
    except asyncio.TimeoutError:
        print("QR_EXPIRED", flush=True)
        await client.disconnect()
        raise SystemExit(2)

    me = await client.get_me()
    print(json.dumps({"status": "authorized", "user_id": me.id, "read_only_monitor": True}), flush=True)
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
