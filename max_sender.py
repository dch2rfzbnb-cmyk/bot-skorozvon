"""
Отправка уведомлений через Max messenger.
Аналог telegram_sender.py — та же логика, другой мессенджер.

API: https://platform-api.max.ru
Docs: https://dev.max.ru/docs-api
"""
import html
import io
import logging
from datetime import datetime

import httpx
from config import MAX_BOT_TOKEN
import db

logger = logging.getLogger(__name__)

MAX_API = "https://platform-api.max.ru"


def _headers() -> dict:
    return {"Authorization": MAX_BOT_TOKEN, "Content-Type": "application/json"}


def _format_duration(seconds: int) -> str:
    m, s = divmod(seconds, 60)
    return f"{m}:{s:02d}"


def _format_date(utc_str: str) -> str:
    try:
        dt = datetime.fromisoformat(utc_str.replace(" UTC", "+00:00"))
        return dt.strftime("%d.%m.%Y %H:%M")
    except Exception:
        return utc_str


def _build_text(call: dict) -> str:
    """Формирует текст карточки. Max поддерживает markdown."""
    project = call.get("call_project_title") or call.get("project_id", "—")
    contact = call.get("contact_name") or "—"
    phone = call.get("phone") or "—"
    date_str = _format_date(call.get("started_at") or "")
    duration = _format_duration(call.get("duration_sec") or 0)
    comment = (call.get("operator_comment") or "").strip()

    lines = [
        f"🏆 **Проект:** {project}",
        "",
        "✅ **Результат:** Успех",
        "",
        f"👤 **Контакт:** {contact}",
        f"📞 **Телефон:** {phone}",
        f"📅 **Дата:** {date_str}  |  ⏱️ **Длительность:** {duration}",
    ]
    if comment:
        lines.append(f"💬 **Комментарий:** {comment}")

    return "\n".join(lines)


async def _upload_audio(audio_bytes: bytes) -> str | None:
    """Загружает аудио в Max и возвращает token для прикрепления."""
    async with httpx.AsyncClient(timeout=60) as client:
        # Шаг 1: получить URL для загрузки
        r = await client.post(
            f"{MAX_API}/uploads",
            headers={"Authorization": MAX_BOT_TOKEN},
            params={"type": "audio"},
        )
        if r.status_code != 200:
            logger.warning("Max upload URL error: %s %s", r.status_code, r.text)
            return None
        upload_url = r.json().get("url")
        if not upload_url:
            return None

        # Шаг 2: загрузить файл
        r2 = await client.post(
            upload_url,
            files={"file": ("record.mp3", io.BytesIO(audio_bytes), "audio/mpeg")},
        )
        if r2.status_code != 200:
            logger.warning("Max audio upload error: %s %s", r2.status_code, r2.text)
            return None

        token = r2.json().get("token")
        return token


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


async def send_call_notification(call: dict) -> str | None:
    """
    Отправляет карточку звонка в Max-чат.
    Возвращает message_id или None при ошибке.
    """
    project_id = call.get("project_id", "")
    chat_id = await db.get_chat_for_project_platform(project_id, platform="max")
    if not chat_id:
        logger.debug("No Max mapping for project_id=%s", project_id)
        return None

    text = _build_text(call)
    recording_url = call.get("recording_url")

    async with httpx.AsyncClient(timeout=30) as client:
        # Пробуем отправить аудио
        if recording_url:
            audio_bytes = await _download_audio(recording_url)
            if audio_bytes:
                token = await _upload_audio(audio_bytes)
                if token:
                    payload = {
                        "chat_id": int(chat_id),
                        "text": text,
                        "format": "markdown",
                        "attachments": [{"type": "audio", "payload": {"token": token}}],
                    }
                    r = await client.post(
                        f"{MAX_API}/messages",
                        headers=_headers(),
                        json=payload,
                    )
                    if r.status_code == 200:
                        return str(r.json().get("message", {}).get("id", "ok"))
                    logger.warning("Max sendMessage with audio error: %s", r.text)

            # Fallback — текст со ссылкой
            fallback = text + f"\n\n🎧 [Запись разговора]({recording_url})"
            r = await client.post(
                f"{MAX_API}/messages",
                headers=_headers(),
                json={"chat_id": int(chat_id), "text": fallback, "format": "markdown"},
            )
        else:
            r = await client.post(
                f"{MAX_API}/messages",
                headers=_headers(),
                json={"chat_id": int(chat_id), "text": text, "format": "markdown"},
            )

        if r.status_code == 200:
            return str(r.json().get("message", {}).get("id", "ok"))

        logger.error("Max send error: %s %s", r.status_code, r.text)
        return None
