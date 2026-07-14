# bot-skorozvon

Telegram bot integration with Skorozvon.ru auto-dialer API. Manages call campaigns, tracks results, and sends notifications via Telegram and Max messenger.

## Features

- Skorozvon API client (create campaigns, get call results)
- Telegram admin bot for campaign management
- Max messenger bot integration
- Auto-mapping of call results to CRM actions

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # fill credentials
python admin_bot.py
```

## Environment

```env
SKOROZVON_USERNAME=...
SKOROZVON_API_KEY=...
SKOROZVON_APP_ID=...
SKOROZVON_APP_SECRET=...
TELEGRAM_BOT_TOKEN=...
ADMIN_USER_IDS=...
MAX_BOT_TOKEN=...
```
