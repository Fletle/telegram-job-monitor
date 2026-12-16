from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from telethon import TelegramClient

ROOT = Path(__file__).resolve().parent


def load_env() -> None:
    for raw in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if raw.strip() and not raw.lstrip().startswith("#") and "=" in raw:
            key, value = raw.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", required=True)
    parser.add_argument("--message-id", required=True, type=int)
    args = parser.parse_args()
    load_env()
    client = TelegramClient(
        str(ROOT / "state" / "telegram"),
        int(os.environ["TELEGRAM_API_ID"]),
        os.environ["TELEGRAM_API_HASH"],
    )
    await client.connect()
    dialogs = await client.get_dialogs(limit=None)
    dialog = next((d for d in dialogs if args.title.casefold() in str(d.name).casefold()), None)
    if dialog is None:
        raise SystemExit("source not found")
    message = await client.get_messages(dialog.entity, ids=args.message_id)
    chat_id = message.chat_id
    if str(chat_id).startswith("-100"):
        link = f"https://t.me/c/{str(chat_id)[4:]}/{message.id}"
    else:
        link = f"tg://openmessage?chat_id={abs(chat_id)}&message_id={message.id}"
    print(json.dumps({
        "source": dialog.name,
        "message_id": message.id,
        "date": message.date.isoformat() if message.date else None,
        "text": message.message,
        "link": link,
    }, ensure_ascii=False, indent=2))
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
