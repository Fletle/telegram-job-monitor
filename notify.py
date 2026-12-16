from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
MONITOR = ROOT / "monitor.py"
ERROR_STATE = ROOT / "state" / "last-notify-error.json"

HIRING_MARKERS = (
    "poszukujemy", "szukamy pracownika", "szukamy osoby", "zatrudnimy", "zatrudnię",
    "zapraszamy pracowników", "praca w ", "praca na ", "вакансия", "вакансія",
    "вакансии", "запрошує працівників", "срочно нужны", "ищем людей", "ищем сотруд",
    "требуется", "требуются", "шукаємо праців", "потрібні праців", "асистента маркетолога",
)
SEEKER_MARKERS = (
    "ищу работу", "ищет работу", "шукаю роботу", "szukam pracy dla siebie",
    "помогу подобрать", "расскажу о доступных вариантах",
)


def emit_error_once(message: str) -> None:
    ERROR_STATE.parent.mkdir(parents=True, exist_ok=True)
    previous = ""
    if ERROR_STATE.exists():
        try:
            previous = json.loads(ERROR_STATE.read_text(encoding="utf-8")).get("error", "")
        except Exception:
            pass
    if message != previous:
        ERROR_STATE.write_text(json.dumps({"error": message}, ensure_ascii=False), encoding="utf-8")
        print(f"⚠️ Монитор вакансий временно не работает: {message}")


def clear_error() -> None:
    if ERROR_STATE.exists():
        ERROR_STATE.unlink()


def main() -> int:
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    result = subprocess.run(
        [str(PYTHON), str(MONITOR)], cwd=ROOT, env=env,
        stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=150,
    )
    if result.returncode != 0:
        emit_error_once((result.stderr or result.stdout or f"exit {result.returncode}").strip()[:500])
        return 0

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        emit_error_once("скрипт вернул некорректный результат")
        return 0

    errors = payload.get("errors") or []
    if errors:
        emit_error_once("; ".join(errors)[:500])
    else:
        clear_error()

    selected = []
    for item in payload.get("candidates") or []:
        if item.get("risk") == "high":
            continue
        text = " ".join(str(item.get("text", "")).lower().split())
        if any(marker in text for marker in SEEKER_MARKERS):
            continue
        if not any(marker in text for marker in HIRING_MARKERS):
            continue
        selected.append(item)

    if not selected:
        return 0

    lines = ["🔎 **Новые варианты работы из Telegram**"]
    for item in selected[:5]:
        pay = f"{item['hourly_pln']:g} PLN/ч" if item.get("hourly_pln") is not None else "не указана"
        risk = "низкий" if item.get("risk") == "low" else "нужна проверка"
        excerpt = " ".join(str(item.get("text", "")).split())
        if len(excerpt) > 320:
            excerpt = excerpt[:317].rstrip() + "…"
        lines.extend([
            "",
            f"**{item.get('source', 'Telegram')}**",
            f"Оплата: **{pay}** · Риск: {risk}",
            excerpt,
            f"[Открыть сообщение]({item['link']})" if item.get("link") else "Ссылка недоступна",
        ])
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
