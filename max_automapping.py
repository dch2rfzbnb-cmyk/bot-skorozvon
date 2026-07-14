"""
Авто-маппинг для Max messenger.

Запускается один раз после того как бот добавлен во все нужные группы.
Слушает входящие сообщения через long polling, показывает все чаты
в которые бот был добавлен — чтобы сопоставить их с проектами.

Запуск: python max_automapping.py
"""
import asyncio
import sys
import httpx

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()
from config import MAX_BOT_TOKEN

MAX_API = "https://platform-api.max.ru"
HEADERS = {"Authorization": MAX_BOT_TOKEN}


async def get_me() -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"{MAX_API}/me", headers=HEADERS)
        r.raise_for_status()
        return r.json()


async def poll_chats() -> dict[int, str]:
    """Опрашивает апдейты и собирает уникальные чаты."""
    seen: dict[int, str] = {}
    marker = None

    print("Опрашиваю апдейты Max...")
    async with httpx.AsyncClient(timeout=40) as client:
        params = {"limit": 100, "timeout": 30, "types": "message_created,bot_added"}
        if marker:
            params["marker"] = marker

        r = await client.get(f"{MAX_API}/updates", headers=HEADERS, params=params)
        if r.status_code != 200:
            print(f"Ошибка: {r.status_code} {r.text}")
            return seen

        data = r.json()
        updates = data.get("updates", [])
        marker = data.get("marker")

        for u in updates:
            chat = u.get("message", {}).get("recipient", {}) or u.get("chat", {})
            chat_id = chat.get("chat_id") or chat.get("id")
            chat_title = chat.get("title") or chat.get("name") or "—"
            chat_type = chat.get("type", "")
            if chat_id and chat_type in ("chat", "group", "channel"):
                seen[chat_id] = chat_title

    return seen


async def main():
    print("=" * 60)
    print("MAX АВТО-МАППИНГ")
    print("=" * 60)

    # Проверяем бота
    try:
        me = await get_me()
        print(f"Бот: {me.get('name')} (id={me.get('user_id')})")
    except Exception as e:
        print(f"Ошибка авторизации: {e}")
        print("Проверьте MAX_BOT_TOKEN в .env")
        return

    print("\nЖду сообщений из групп (30 сек)...")
    print("Попросите написать что-нибудь в каждой группе где есть бот.\n")

    chats = await poll_chats()

    if not chats:
        print("Чатов не найдено. Убедитесь что:")
        print("  1. Бот добавлен в группы")
        print("  2. В группах написали хотя бы одно сообщение после добавления")
        return

    print(f"Найдено чатов: {len(chats)}\n")
    print(f"{'chat_id':<20} {'название'}")
    print("-" * 60)
    for chat_id, title in sorted(chats.items(), key=lambda x: x[1]):
        print(f"{chat_id:<20} {title}")

    print("\nСкопируйте chat_id в seed_mapping.py (укажите platform='max')")
    print("Затем запустите: python seed_mapping.py")


if __name__ == "__main__":
    asyncio.run(main())
