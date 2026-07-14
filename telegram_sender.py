import html
import io
import logging
from datetime import datetime, timezone, timedelta

MSK = timezone(timedelta(hours=3))

import httpx
from telegram import Bot
from telegram.constants import ParseMode
from config import TELEGRAM_BOT_TOKEN, ADMIN_USER_IDS
import db

OWNER_COPY_CHAT_ID = next(iter(ADMIN_USER_IDS), None)  # дублировать первому в списке

logger = logging.getLogger(__name__)

_bot = Bot(token=TELEGRAM_BOT_TOKEN)


def _format_duration(seconds: int) -> str:
    m, s = divmod(seconds, 60)
    return f"{m}:{s:02d}"


def _format_date(utc_str: str) -> str:
    try:
        dt = datetime.fromisoformat(utc_str.replace(" UTC", "+00:00"))
        return dt.astimezone(MSK).strftime("%d.%m.%Y %H:%M МСК")
    except Exception:
        return utc_str


def _e(text: str) -> str:
    return html.escape(text)


def _build_caption(call: dict) -> str:
    project_name = _e(call.get("call_project_title") or call.get("project_id", "—"))
    contact = _e(call.get("contact_name") or "—")
    phone = _e(call.get("phone") or "—")
    date_str = _e(_format_date(call.get("started_at") or ""))
    duration = _format_duration(call.get("duration_sec") or 0)
    comment = (call.get("operator_comment") or "").strip()

    lines = [
        f"🏆 <b>Проект:</b> {project_name}",
        "",
        f"✅ <b>Результат:</b> Успех",
        "",
        f"👤 <b>Контакт:</b> {contact}",
        f"📞 <b>Телефон:</b> {phone}",
        f"📅 <b>Дата:</b> {date_str}  |  ⏱️ <b>Длительность:</b> {duration}",
    ]

    if comment:
        lines.append(f"💬 <b>Комментарий:</b> {_e(comment)}")

    return "\n".join(lines)


async def _download_audio(url: str) -> bytes | None:
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            resp = await client.get(url)
            if resp.status_code == 200 and len(resp.content) > 1024:
                return resp.content
            logger.warning("Audio download: status=%s size=%s", resp.status_code, len(resp.content))
    except Exception as e:
        logger.warning("Audio download failed: %s", e)
    return None


async def send_call_notification(call: dict) -> int | None:
    project_id = call.get("project_id", "")
    chat_id = await db.get_chat_for_project(project_id)
    if not chat_id:
        logger.warning("No Telegram mapping for project_id=%s", project_id)
        return None
    caption = _build_caption(call)
    recording_url = call.get("recording_url")

    # Try to send audio as attachment
    if recording_url:
        audio_bytes = await _download_audio(recording_url)
        if audio_bytes:
            try:
                msg = await _bot.send_audio(
                    chat_id=chat_id,
                    audio=io.BytesIO(audio_bytes),
                    filename="record.mp3",
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                )
                await _send_owner_copy(call, caption, audio_bytes, recording_url)
                return msg.message_id
            except Exception as e:
                logger.warning("send_audio failed, falling back to text: %s", e)

        # Fallback: text message with link
        fallback = caption + f'\n\n🎧 <a href="{recording_url}">Запись разговора</a>'
        try:
            msg = await _bot.send_message(
                chat_id=chat_id,
                text=fallback,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
            await _send_owner_copy(call, caption, None, recording_url)
            return msg.message_id
        except Exception as e:
            logger.error("Failed to send fallback message to chat %s: %s", chat_id, e)
            return None

    # No recording yet — send text card only
    try:
        msg = await _bot.send_message(
            chat_id=chat_id,
            text=caption,
            parse_mode=ParseMode.HTML,
        )
        await _send_owner_copy(call, caption, None, None)
        return msg.message_id
    except Exception as e:
        logger.error("Failed to send message to chat %s: %s", chat_id, e)
        return None


async def _send_owner_copy(call: dict, caption: str, audio_bytes: bytes | None, recording_url: str | None) -> None:
    if not OWNER_COPY_CHAT_ID or OWNER_COPY_CHAT_ID == await db.get_chat_for_project(call.get("project_id", "")):
        return
    try:
        if audio_bytes:
            await _bot.send_audio(
                chat_id=OWNER_COPY_CHAT_ID,
                audio=io.BytesIO(audio_bytes),
                filename="record.mp3",
                caption=caption,
                parse_mode=ParseMode.HTML,
            )
        elif recording_url:
            await _bot.send_message(
                chat_id=OWNER_COPY_CHAT_ID,
                text=caption + f'\n\n🎧 <a href="{recording_url}">Запись разговора</a>',
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        else:
            await _bot.send_message(
                chat_id=OWNER_COPY_CHAT_ID,
                text=caption,
                parse_mode=ParseMode.HTML,
            )
    except Exception as e:
        logger.warning("Owner copy failed: %s", e)
