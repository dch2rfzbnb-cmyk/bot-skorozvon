import asyncio
import logging
import sys

import db
import skorozvon_client as sk
from poller import run_poller
from record_checker import run_record_checker
from admin_bot import build_application
from webhook_server import run_webhook_server

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot.log", encoding="utf-8"),
    ],
)

logger = logging.getLogger(__name__)


async def main() -> None:
    logger.info("Starting Skorozvon → Telegram bot")
    await db.init_db()

    # Load Skorozvon projects into cache on startup
    try:
        projects = await sk.fetch_all_projects()
        await db.save_sk_projects(projects)
        logger.info("Loaded %d projects from Skorozvon", len(projects))
    except Exception as e:
        logger.warning("Could not load projects at startup: %s", e)

    app = build_application()

    async with app:
        await app.start()
        await app.updater.start_polling(
            drop_pending_updates=True,
            allowed_updates=["message", "callback_query", "my_chat_member", "chat_member"],
        )
        logger.info("Telegram bot polling started")

        await asyncio.gather(
            run_poller(),
            run_record_checker(),
            run_webhook_server(),
        )

        await app.updater.stop()
        await app.stop()


if __name__ == "__main__":
    asyncio.run(main())
