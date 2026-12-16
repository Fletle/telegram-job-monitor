from __future__ import annotations

import getpass
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"

print("Telegram Job Monitor — local setup")
print("Create credentials first at: https://my.telegram.org/apps")
print("Values entered here stay in the local .env file and are never shared externally.\n")

api_id = input("TELEGRAM_API_ID: ").strip()
api_hash = getpass.getpass("TELEGRAM_API_HASH (hidden): ").strip()
phone = input("Phone with country code, e.g. +1...: ").strip()

if not api_id.isdigit() or not api_hash or not phone.startswith("+"):
    raise SystemExit("Invalid values. API ID must be numeric, API hash non-empty, and phone must start with +.")

ENV_FILE.write_text(
    f"TELEGRAM_API_ID={api_id}\nTELEGRAM_API_HASH={api_hash}\nTELEGRAM_PHONE={phone}\n",
    encoding="utf-8",
)
print("\nCredentials saved locally. Telegram will now send a login code.")
result = subprocess.run([str(PYTHON), "monitor.py", "--login"], cwd=ROOT)
if result.returncode == 0:
    print("\nAuthorization completed. You can close this window and run monitor.py.")
else:
    print("\nAuthorization failed. Check the values and run this setup again.")
input("Press Enter to close...")
