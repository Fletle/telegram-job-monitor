# Telegram Job Monitor

Read-only Telegram collector and classifier for filtering job posts from configured chats and channels.

## Setup

1. Create a Telegram API app at https://my.telegram.org/apps.
2. Copy `.env.example` to `.env` and fill in `TELEGRAM_API_ID` and `TELEGRAM_API_HASH`.
3. Copy `sources.example.json` to `sources.json` and configure your target channels and location/pay filters.
4. Create a virtualenv and install `telethon` (and `python-dotenv` / `qrcode` if using QR login).
5. Authenticate locally:

```bash
python monitor.py --login
```

The session is stored locally in `state/telegram.session` (ignored by git).

## Commands

```bash
# Run classifier self-tests
python monitor.py --self-test

# Test public channel web previews without credentials
python monitor.py --public-test

# Poll new messages from configured chats
python monitor.py
```

The script is strictly read-only: it never sends Telegram messages and never joins groups automatically.

## License

[MIT](LICENSE)
