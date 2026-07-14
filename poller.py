import asyncio
import logging
import time
from config import POLL_INTERVAL_SEC
import db
import skorozvon_client as sk

logger = logging.getLogger(__name__)


async def poll_once() -> None:
    last_ts = await db.get_last_poll_time()
    if last_ts == 0:
        # First run: start from 24 hours ago
        last_ts = int(time.time()) - 86400

    now = int(time.time())
    logger.info("Polling calls since %s...", last_ts)

    try:
        calls = await sk.fetch_successful_calls(since_ts=last_ts)
    except Exception as e:
        logger.error("Error fetching calls: %s", e)
        return

    new_count = 0
    for call in calls:
        project_id = str(call.call_project_id)
        if not await db.get_chat_for_project(project_id):
            continue  # no mapping — skip

        if await db.call_exists(call.id):
            continue

        await db.save_call(
            call_id=call.id,
            project_id=project_id,
            contact_name=call.contact_name,
            phone=call.phone,
            result_name=call.result_name,
            started_at=call.started_at_utc,
            duration_sec=call.duration_sec,
            recording_url=call.recording_url,
            operator_comment=call.operator_comment,
        )
        new_count += 1

    if new_count:
        logger.info("Saved %d new successful calls", new_count)

    await db.set_last_poll_time(now)


async def run_poller() -> None:
    logger.info("Poller started (interval=%ds)", POLL_INTERVAL_SEC)
    while True:
        await poll_once()
        await asyncio.sleep(POLL_INTERVAL_SEC)
