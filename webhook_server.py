"""
HTTP-сервер для приёма webhook-событий от Скорозвона.
Принимает событие call_result и сохраняет комментарий оператора в БД.

Скорозвон шлёт POST-запрос при каждом сохранении результата звонка:
{
  "type": "call_result",
  "call": { "id": 987654321, ... },
  "call_result": {
    "result_id": 54321,
    "result_name": "Успех",
    "comment": "Комментарий оператора"
  }
}
"""
import logging
from aiohttp import web
import db

logger = logging.getLogger(__name__)


async def handle_webhook(request: web.Request) -> web.Response:
    try:
        data = await request.json()
    except Exception:
        return web.Response(status=400, text="Invalid JSON")

    event_type = data.get("type")

    if event_type == "call_result":
        call = data.get("call", {})
        call_result = data.get("call_result", {})

        call_id = call.get("id")
        comment = (call_result.get("comment") or "").strip()

        if call_id and comment:
            await db.update_operator_comment(int(call_id), comment)
            logger.info("Webhook call_result: call_id=%s comment=%r", call_id, comment[:80])
        else:
            logger.debug("Webhook call_result: no comment, call_id=%s", call_id)

    else:
        logger.debug("Webhook event ignored: type=%s", event_type)

    return web.Response(status=200, text="ok")


async def handle_healthcheck(request: web.Request) -> web.Response:
    return web.Response(status=200, text="ok")


def build_webhook_app() -> web.Application:
    app = web.Application()
    app.router.add_post("/webhook/skorozvon", handle_webhook)
    app.router.add_get("/health", handle_healthcheck)
    return app


async def run_webhook_server(host: str = "0.0.0.0", port: int = 8080) -> None:
    app = build_webhook_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    logger.info("Webhook server listening on %s:%d", host, port)

    # Держим сервер запущенным (asyncio.gather в main.py)
    import asyncio
    while True:
        await asyncio.sleep(3600)
