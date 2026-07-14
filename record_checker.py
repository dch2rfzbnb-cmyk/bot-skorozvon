import asyncio
import logging
from config import RECORD_CHECK_INTERVAL_SEC, RECORD_MAX_RETRIES
import db
import skorozvon_client as sk
import telegram_sender as tg

logger = logging.getLogger(__name__)


async def check_once() -> None:
    pending = await db.get_pending_calls()
    if pending:
        logger.info("Checking recordings for %d pending calls", len(pending))

    for call in pending:
        call_id = int(call["id"])
        try:
            url = await sk.get_call_recording_url(call_id)
        except Exception as e:
            logger.error("Error checking recording for call %s: %s", call_id, e)
            continue

        if url:
            await db.update_recording(call_id, url)
            call["recording_url"] = url
            await _send(call)
        else:
            await db.increment_retry(call_id, RECORD_MAX_RETRIES)

    # Also send calls that became RECORD_READY (e.g. had recording at poll time)
    ready = await db.get_ready_calls()
    for call in ready:
        await _send(call)


async def _send(call: dict) -> None:
    # Pick up comment from webhook buffer if not already set
    if not call.get("operator_comment"):
        comment = await db.pop_webhook_comment(int(call["id"]))
        if comment:
            call["operator_comment"] = comment
            await db.update_operator_comment(int(call["id"]), comment)

    msg_id = await tg.send_call_notification(call)
    if msg_id is not None:
        await db.mark_sent(int(call["id"]), msg_id)
        logger.info("Sent call %s to Telegram (msg_id=%s)", call["id"], msg_id)
    else:
        logger.warning("Could not send call %s (no mapping or error)", call["id"])
        # Still mark as sent to avoid infinite retries when no mapping
        await db.mark_sent(int(call["id"]), 0)


async def run_record_checker() -> None:
    logger.info("Record checker started (interval=%ds)", RECORD_CHECK_INTERVAL_SEC)
    while True:
        await check_once()
        await asyncio.sleep(RECORD_CHECK_INTERVAL_SEC)
