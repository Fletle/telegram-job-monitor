from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import json
import os
import re
import sys
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
STATE_DIR = ROOT / "state"
SESSION_PATH = STATE_DIR / "telegram"
SEEN_PATH = STATE_DIR / "seen.json"
SOURCES_PATH = ROOT / "sources.json"
ENV_PATH = ROOT / ".env"

JOB_TERMS = (
    "praca", "pracę", "pracy", "zatrudni", "zatrudnię", "zatrudnimy",
    "szukamy", "szukamy osoby", "szukam osoby", "szukamy studenta", "dorywcza", "zlecenie", "staż",
    "praktyki", "hostessa", "promotor", "magazyn", "sprzedawca", "kasjer",
    "obsługa klienta", "inwentaryzacja", "pomocnik", "roznoszenie ulotek", "zarabiaj",
    "ваканси", "вакансі", "вакансия", "вакансія", "вакансии", "вакансію",
    "работа", "работу", "работы", "работе", "работать", "робота", "роботу", "подработка", "підробіток",
    "ищем сотруд", "шукаємо", "требуется", "требується", "стажировка", "зарабатывай", "заработок",
    "монтаж", "контент", "content creator", "video editor", "freelance",
)

FOOD_TERMS = (
    "restaurac", "kuchni", "kuchar", "kelner", "barista", "pizzeria",
    "gastronom", "zmywak", "доставка еды", "ресторан", "кухн", "официант",
    "бариста", "кафе", "ресторац", "кухар", "kelnerka",
)

SERVICE_EXCLUDE_TERMS = (
    "диплом", "реферат", "курсач", "эссе", "таролог", "расклад на картах",
    "недвижимость", "аренду", "помощь с документами", "sprzedam", "продам",
    "библиотек", "где можно поработать", "пишу работы", "опросы сделала",
    "падатков", "дэкларац", "pit-37", "pit-28", "pit-36",
)

SCAM_TERMS = (
    "wpłata wstępna", "opłata rejestracyjna", "zapłać najpierw", "przelewy na konto",
    "udostępnij konto", "kryptowalut", "crypto", "bitcoin", "usdt", "paczki na swój adres",
    "переводы через вашу карту", "предоплата за обучение", "оплата регистрации",
    "криптовалют", "usdt", "bitcoin", "принимать платежи", "ваш банковский счет",
    "пересылка посылок", "выкуп товара", "легкие деньги", "без усилий",
)

PAY_PATTERNS = (
    re.compile(r"(?P<amount>\d{2,4}(?:[.,]\d{1,2})?)\s*(?:zł|pln|зл)\s*(?:/|za\s*)?(?:h|godz|godzinę|godzina|час|год)", re.I),
    re.compile(r"(?P<amount>\d{2,4}(?:[.,]\d{1,2})?)\s*(?:zł|pln)\s*brutto\s*/?\s*h", re.I),
    re.compile(r"stawka[^\d]{0,20}(?P<amount>\d{2,3}(?:[.,]\d{1,2})?)\s*(?:zł|pln)?\s*(?:brutto|netto)?(?:\s*/?\s*h)?", re.I),
)

ABSURD_PAY = re.compile(r"(?:\$\s*(?:1\d{2}|[2-9]\d{2,})|(?:1\d{2}|[2-9]\d{2,})\s*(?:usd|eur|dolar))\s*(?:/|za\s*)?(?:h|godz|час)", re.I)
VAGUE_DOLLAR_JOB = re.compile(
    r"(?:от|до|from)?\s*\$?\s*\d{2,4}\s*(?:доллар|usd|\$).{0,40}(?:день|дня|смен|утро|ночь)"
    r"|\$\s*\d{2,4}\s*(?:до|—|-)\s*\$?\d{2,4}\s*(?:в день|день)",
    re.I,
)


@dataclass
class Candidate:
    source: str
    message_id: str
    date: str
    text: str
    link: str | None
    hourly_pln: float | None
    score: int
    risk: str
    reasons: list[str]


def load_env() -> None:
    if not ENV_PATH.exists():
        return
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config() -> dict[str, Any]:
    return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))


def load_seen() -> set[str]:
    if not SEEN_PATH.exists():
        return set()
    try:
        data = json.loads(SEEN_PATH.read_text(encoding="utf-8"))
        return set(data.get("seen", []))
    except (json.JSONDecodeError, OSError):
        return set()


def save_seen(seen: set[str]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    # Bound the local state; newest insertion order is not required for hashes.
    values = sorted(seen)[-20000:]
    SEEN_PATH.write_text(json.dumps({"seen": values}, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_hourly_pay(text: str) -> float | None:
    for pattern in PAY_PATTERNS:
        match = pattern.search(text)
        if match:
            return float(match.group("amount").replace(",", "."))
    return None


def classify(source: str, message_id: str, date: str, text: str, link: str | None, config: dict[str, Any]) -> Candidate | None:
    normalized = " ".join(text.lower().split())
    if len(normalized) < 20:
        return None

    job_hits = sorted({
        term for term in JOB_TERMS
        if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", normalized, re.I)
    })
    if not job_hits:
        return None

    service_hits = sorted({term for term in SERVICE_EXCLUDE_TERMS if term in normalized})
    if service_hits:
        return None

    reasons: list[str] = [f"job terms: {', '.join(job_hits[:4])}"]
    risk_hits = sorted({term for term in SCAM_TERMS if term in normalized})
    absurd = bool(ABSURD_PAY.search(normalized))
    vague_dollars = bool(VAGUE_DOLLAR_JOB.search(normalized)) or (
        "$" in normalized
        and any(term in normalized for term in ("в день", "часа в день", "утро", "ночь"))
        and any(term in normalized for term in ("личные сообщения", "напишите", "доход"))
    )
    food_hits = sorted({term for term in FOOD_TERMS if term in normalized})
    hourly = extract_hourly_pay(normalized)
    filters = config["filters"]

    if filters.get("skip_food_sector") and food_hits:
        return None
    if hourly is not None and hourly < float(filters.get("minimum_hourly_pln", 0)):
        return None

    location_hits = [term for term in filters.get("location", []) if term.lower() in normalized]
    score = 5
    if location_hits:
        score += 1
        reasons.append(f"location: {location_hits[0]}")
    if hourly is not None:
        score += 1
        reasons.append(f"pay: {hourly:g} PLN/h")
    else:
        reasons.append("pay not specified")

    if absurd:
        risk_hits.append("unrealistic hourly pay")
    if vague_dollars:
        risk_hits.append("vague high dollar income")
    if (
        ("личные сообщения" in normalized or "напишите мне" in normalized)
        and not any(term in normalized for term in ("обязанност", "что делать", "wymagania", "obowiązki", "график", "stawka"))
        and hourly is None
    ):
        risk_hits.append("no employer, duties or rate")
    if risk_hits:
        score -= min(4, len(risk_hits) + 2)
        risk = "high" if absurd or vague_dollars or len(risk_hits) >= 2 else "medium"
        reasons.append(f"risk: {', '.join(risk_hits[:3])}")
    else:
        risk = "low"

    score = max(1, min(10, score))
    return Candidate(source, message_id, date, text.strip(), link, hourly, score, risk, reasons)


def fetch_public_messages(username: str) -> list[dict[str, str]]:
    url = f"https://t.me/s/{username}"
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 TelegramJobMonitor/1.0"})
    page = urllib.request.urlopen(request, timeout=30).read().decode("utf-8", "replace")
    soup = BeautifulSoup(page, "html.parser")
    messages: list[dict[str, str]] = []
    for node in soup.select(".tgme_widget_message"):
        post = node.get("data-post", "")
        text_node = node.select_one(".tgme_widget_message_text")
        if not text_node or not post:
            continue
        time_node = node.select_one("time")
        text = text_node.get_text(" ", strip=True)
        messages.append({
            "id": f"web:{post}",
            "date": time_node.get("datetime", "") if time_node else "",
            "text": html.unescape(text),
            "link": f"https://t.me/{post}",
        })
    return messages


def public_test(config: dict[str, Any]) -> int:
    inspected = 0
    candidates: list[Candidate] = []
    errors: list[str] = []
    for source in config["sources"]:
        if not source.get("web_preview") or not source.get("username"):
            continue
        try:
            messages = fetch_public_messages(source["username"])
            inspected += len(messages)
            for message in messages:
                candidate = classify(source["name"], message["id"], message["date"], message["text"], message["link"], config)
                if candidate:
                    candidates.append(candidate)
        except Exception as exc:
            errors.append(f"{source['name']}: {type(exc).__name__}: {exc}")

    print(json.dumps({
        "mode": "public-test",
        "messages_inspected": inspected,
        "candidates": [asdict(item) for item in candidates],
        "errors": errors,
    }, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def self_test(config: dict[str, Any]) -> int:
    cases = [
        ("Szukamy studenta do inwentaryzacji w Warszawa, 35 zł/h, sobota.", True, "good job"),
        ("Praca w restauracji, kelner, 40 zł/h w Łodzi.", False, "food excluded"),
        ("Zarabiaj 300 USD/h bez wysiłku, przelewy przez twoje konto.", True, "scam surfaced with risk"),
        ("Sprzedam używany rower, odbiór Warszawa.", False, "not a job"),
        ("Подработка на складе в Варшаве, оплата по договоренности.", True, "unknown pay allowed"),
        ("Praca magazynowa Warszawa 28 zł/h.", False, "below minimum"),
        ("Ну вот сегодня уже сработал, всё хорошо.", False, "word fragment is not a job"),
        ("Где в Варшаве есть библиотека с WiFi, чтобы поработать?", False, "workspace request excluded"),
        ("Удалённая работа 1-2 часа в день, доход от $80 до $190, пишите в личные сообщения.", True, "vague dollar scam"),
        ("Робота на аптечному складі, Варшава. Заробітна плата 31,40 зл/год брутто.", True, "cyrillic hourly pay"),
    ]
    failures: list[str] = []
    results: list[dict[str, Any]] = []
    for index, (text, expected, label) in enumerate(cases, 1):
        candidate = classify("self-test", str(index), "", text, None, config)
        actual = candidate is not None
        if actual != expected:
            failures.append(label)
        if label in {"scam surfaced with risk", "vague dollar scam"} and candidate and candidate.risk != "high":
            failures.append(f"{label} risk rating")
        if label == "cyrillic hourly pay" and candidate and candidate.hourly_pln != 31.4:
            failures.append("cyrillic hourly pay parsing")
        results.append({"label": label, "passed": actual == expected, "risk": candidate.risk if candidate else None})
    print(json.dumps({"self_test": "passed" if not failures else "failed", "results": results, "failures": failures}, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


async def telegram_run(config: dict[str, Any], login_only: bool = False) -> int:
    from telethon import TelegramClient

    api_id = os.getenv("TELEGRAM_API_ID") or os.getenv("TG_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH") or os.getenv("TG_API_HASH")
    phone = os.getenv("TELEGRAM_PHONE") or None
    if not api_id or not api_hash:
        print(json.dumps({"error": "missing_credentials", "instruction": "Create .env from .env.example and fill TELEGRAM_API_ID and TELEGRAM_API_HASH locally."}, ensure_ascii=False))
        return 2

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    client = TelegramClient(str(SESSION_PATH), int(api_id), api_hash)
    await client.connect()
    if not await client.is_user_authorized():
        # Never request a login code from an unattended monitor. Authorization
        # must only happen through the separate, explicitly launched QR setup.
        print(json.dumps({
            "error": "telegram_session_unauthorized",
            "instruction": "Run qr_login.py manually if this monitor is intentionally re-enabled.",
        }, ensure_ascii=False))
        await client.disconnect()
        return 3
    if login_only:
        me = await client.get_me()
        print(json.dumps({"authorized": True, "user_id": me.id, "read_only": True}, ensure_ascii=False))
        await client.disconnect()
        return 0

    dialogs = await client.get_dialogs(limit=None)
    title_map = {str(dialog.name).casefold(): dialog.entity for dialog in dialogs}
    seen = load_seen()
    new_seen = set(seen)
    candidates: list[Candidate] = []
    errors: list[str] = []
    inspected = 0

    for source in config["sources"]:
        entity = None
        try:
            if source.get("username"):
                entity = await client.get_entity(source["username"])
            elif source.get("match_title"):
                wanted = source["match_title"].casefold()
                entity = next((dialog.entity for dialog in dialogs if wanted in str(dialog.name).casefold()), None)
            if entity is None:
                errors.append(f"{source['name']}: not found; join the group in Telegram first")
                continue

            async for message in client.iter_messages(entity, limit=100):
                if not message.message:
                    continue
                key = hashlib.sha256(f"{message.chat_id}:{message.id}".encode()).hexdigest()
                if key in seen:
                    continue
                new_seen.add(key)
                inspected += 1
                username = source.get("username")
                if username:
                    link = f"https://t.me/{username}/{message.id}"
                elif str(message.chat_id).startswith("-100"):
                    link = f"https://t.me/c/{str(message.chat_id)[4:]}/{message.id}"
                else:
                    link = f"tg://openmessage?chat_id={abs(message.chat_id)}&message_id={message.id}"
                candidate = classify(
                    source["name"], str(message.id), message.date.isoformat() if message.date else "",
                    message.message, link, config,
                )
                if candidate:
                    candidates.append(candidate)
        except Exception as exc:
            errors.append(f"{source['name']}: {type(exc).__name__}: {exc}")

    save_seen(new_seen)
    await client.disconnect()
    print(json.dumps({
        "mode": "telegram",
        "messages_inspected": inspected,
        "candidates": [asdict(item) for item in sorted(candidates, key=lambda item: (item.risk != "low", -item.score))],
        "errors": errors,
    }, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Telegram job monitor")
    parser.add_argument("--login", action="store_true", help="Authorize Telegram and exit")
    parser.add_argument("--public-test", action="store_true", help="Test public channel previews without Telegram credentials")
    parser.add_argument("--self-test", action="store_true", help="Run classifier checks")
    args = parser.parse_args()

    load_env()
    config = load_config()
    if args.self_test:
        return self_test(config)
    if args.public_test:
        return public_test(config)
    return asyncio.run(telegram_run(config, login_only=args.login))


if __name__ == "__main__":
    sys.exit(main())
