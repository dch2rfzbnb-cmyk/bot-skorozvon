import os
from dotenv import load_dotenv

load_dotenv()

SKOROZVON_USERNAME = os.environ["SKOROZVON_USERNAME"]
SKOROZVON_API_KEY = os.environ["SKOROZVON_API_KEY"]
SKOROZVON_APP_ID = os.environ["SKOROZVON_APP_ID"]
SKOROZVON_APP_SECRET = os.environ["SKOROZVON_APP_SECRET"]

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
MAX_BOT_TOKEN = os.getenv("MAX_BOT_TOKEN", "")

_admin_ids_raw = os.getenv("ADMIN_USER_IDS", "")
ADMIN_USER_IDS: set[int] = {int(x.strip()) for x in _admin_ids_raw.split(",") if x.strip()}

POLL_INTERVAL_SEC = int(os.getenv("POLL_INTERVAL_SEC", "60"))
RECORD_CHECK_INTERVAL_SEC = int(os.getenv("RECORD_CHECK_INTERVAL_SEC", "90"))
RECORD_MAX_RETRIES = int(os.getenv("RECORD_MAX_RETRIES", "20"))

DATABASE_PATH = os.getenv("DATABASE_PATH", "./data/bot.db")

SKOROZVON_BASE_URL = "https://api.skorozvon.ru"
SKOROZVON_API_BASE = f"{SKOROZVON_BASE_URL}/api/v2"
SKOROZVON_OAUTH_URL = f"{SKOROZVON_BASE_URL}/oauth/token"

SUCCESS_GROUP = "Успешные"

