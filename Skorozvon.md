# Бот интеграции Скорозвон → Telegram

## Краткое описание

Сервис автоматически отслеживает завершённые звонки в системе «Скорозвон» по ~20 проектам. Когда оператор ставит результат **«Успех»** и появляется запись разговора, бот отправляет карточку клиента в соответствующий Telegram-чат заказчика.

---

## 1. Используемые внешние сервисы

|Сервис|Что используется|
|---|---|
|Скорозвон REST API|Авторизация, список звонков, карточка клиента, ссылка на запись|
|Telegram Bot API|Отправка сообщений и файлов в групповые чаты / каналы|

---

## 2. Архитектура сервиса

### Компоненты

```
Скорозвон API
      │
      ▼
  [Poller]  ──── каждые N секунд GET /calls?result=success&since=...
      │
      │  только новые «Успех»
      ▼
[Очередь ожидания записи]  (таблица pending_calls в БД)
      │
      ▼
[Record Checker]  ──── каждые M секунд опрашивает /calls/{id}/record
      │                пока запись не появилась (retry ≤ MAX_RETRIES)
      │  запись готова
      ▼
[Telegram Sender]  ──── смотрит mapping: project_id → chat_id
      │                 формирует сообщение, отправляет через Bot API
      ▼
[База данных]  ──── хранит состояние каждого звонка
```

### State-машина по каждому звонку

```
COMPLETED_NO_RECORD  →  CHECKING  →  RECORD_READY  →  SENT
                              ↑_______________|
                           (retry через M секунд, макс. MAX_RETRIES раз)
                                            ↓
                                        FAILED  (если запись так и не появилась)
```

---

## 3. Схема базы данных

### Таблица `calls`

sql

```sql
CREATE TABLE calls (
    id              TEXT PRIMARY KEY,   -- ID звонка в Скорозвоне
    project_id      TEXT NOT NULL,      -- ID проекта / кампании
    contact_name    TEXT,               -- ФИО клиента
    phone           TEXT,               -- Номер телефона
    operator_comment TEXT,              -- Комментарий оператора
    call_result     TEXT,               -- Результат (нас интересует «Успех»)
    call_date       TEXT,               -- Дата и время звонка (ISO 8601)
    duration_sec    INTEGER,            -- Длительность в секундах
    record_url      TEXT,               -- Ссылка на запись (NULL пока не готова)
    status          TEXT NOT NULL DEFAULT 'COMPLETED_NO_RECORD',
                                        -- COMPLETED_NO_RECORD | CHECKING |
                                        -- RECORD_READY | SENT | FAILED
    retry_count     INTEGER DEFAULT 0,  -- Сколько раз проверяли запись
    last_checked_at TEXT,               -- Время последней проверки (ISO 8601)
    sent_at         TEXT,               -- Время отправки в Telegram
    tg_message_id   INTEGER             -- ID сообщения в Telegram (для дедупликации)
);
```

### Таблица `project_mapping`

sql

```sql
CREATE TABLE project_mapping (
    project_id      TEXT PRIMARY KEY,   -- ID проекта в Скорозвоне
    project_name    TEXT NOT NULL,      -- Человекочитаемое название
    tg_chat_id      TEXT NOT NULL       -- ID чата / канала в Telegram (например, -100123456789)
);
```

---

## 4. Эндпоинты Скорозвона (опорные)

> ⚠️ Базовый URL и точные пути уточняются по документации. Ниже — типичная структура.

### 4.1 Авторизация

Скорозвон использует API-ключ в заголовке или query-параметре:

```
Authorization: Bearer <API_KEY>
```

или

```
GET /calls?api_key=<API_KEY>
```

### 4.2 Получение списка звонков с результатом «Успех»

http

```http
GET /calls?result=success&from=2024-01-01T00:00:00&project_id=<ID>
```

Пример ответа:

json

```json
{
  "calls": [
    {
      "id": "call_abc123",
      "project_id": "proj_42",
      "contact": {
        "name": "Иванова Мария Сергеевна",
        "phone": "+7 995 146-12-29"
      },
      "result": "Успех",
      "comment": "Клиент заинтересован, перезвонит в среду",
      "date": "2024-04-15T10:40:00",
      "duration": 103,
      "record_url": null
    }
  ]
}
```

### 4.3 Получение записи разговора

http

```http
GET /calls/{call_id}/record
```

Пример ответа (запись готова):

json

```json
{
  "call_id": "call_abc123",
  "record_url": "https://cdn.skorozvon.ru/records/call_abc123.mp3",
  "ready": true
}
```

Пример ответа (запись ещё не готова):

json

```json
{
  "call_id": "call_abc123",
  "record_url": null,
  "ready": false
}
```

---

## 5. Примеры запросов (Python)

python

```python
import httpx

BASE_URL = "https://api.skorozvon.ru"  # уточнить по документации
API_KEY = "d2b01c8d4ceff211..."

headers = {"Authorization": f"Bearer {API_KEY}"}

# 5.1 Получить успешные звонки по проекту за период
def fetch_successful_calls(project_id: str, since: str) -> list:
    resp = httpx.get(
        f"{BASE_URL}/calls",
        headers=headers,
        params={
            "result": "success",
            "project_id": project_id,
            "from": since,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("calls", [])


# 5.2 Проверить готовность записи
def get_record_url(call_id: str) -> str | None:
    resp = httpx.get(
        f"{BASE_URL}/calls/{call_id}/record",
        headers=headers,
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return data.get("record_url") if data.get("ready") else None
```

---

## 6. Пример сообщения в Telegram

```
🏆 Проект: Логистика Метеор

✅ Результат: Успех

👤 ФИО: Иванова Мария Сергеевна
📞 Телефон: +7 (995) 146-12-29
📅 Дата: 15.04.2024, 10:40  |  ⏱ Длительность: 1:43

💬 Комментарий оператора:
Клиент заинтересован, перезвонит в среду. Уточнить условия доставки.

🎧 Запись разговора: [слушать](https://cdn.skorozvon.ru/records/call_abc123.mp3)
```

Или — если API позволяет скачать файл — отправить аудиофайл `.mp3` напрямую через `sendAudio`, а текстовую карточку — как `caption`.

---

## 7. Структура проекта (Python / asyncio)

```
skorozvon-bot/
├── main.py                 # Точка входа, запуск планировщика
├── config.py               # Переменные окружения, маппинг проектов
├── db.py                   # Работа с SQLite/Postgres (aiosqlite / asyncpg)
├── skorozvon_client.py     # HTTP-клиент к Скорозвону
├── telegram_sender.py      # Отправка сообщений через Bot API
├── poller.py               # Задача: опрос новых успешных звонков
├── record_checker.py       # Задача: ожидание и проверка записи
├── models.py               # Dataclass/Pydantic-модели
├── mapping.json            # Маппинг project_id → tg_chat_id (или в .env)
├── requirements.txt
└── README.md
```

---

## 8. Переменные окружения (.env)

env

```env
# Скорозвон
SKOROZVON_BASE_URL=https://api.skorozvon.ru
SKOROZVON_API_KEY=d2b01c8d4ceff211a0bac3cc0c7f69939f882464...
SKOROZVON_APP_ID=29055bf486467ffb99159edf3c21881d8ec4349e...
SKOROZVON_APP_SECRET=172f48c27f7eb1c2322526b8f92d5b25dcc9cbc...

# Telegram
TELEGRAM_BOT_TOKEN=123456789:AAxxxxxxxxxxxxxxxxxxxxxxxx

# Polling
POLL_INTERVAL_SEC=60          # Как часто опрашиваем новые звонки
RECORD_CHECK_INTERVAL_SEC=90  # Как часто проверяем, появилась ли запись
RECORD_MAX_RETRIES=20         # Макс. попыток ожидания записи (~30 минут)

# База данных
DATABASE_URL=sqlite+aiosqlite:///./data/bot.db
# или DATABASE_URL=postgresql+asyncpg://user:pass@localhost/botdb
```

---

## 9. Маппинг проектов (`mapping.json`)

json

```json
[
  { "project_id": "proj_42", "project_name": "Логистика Метеор", "tg_chat_id": "-1001234567890" },
  { "project_id": "proj_17", "project_name": "Авто Сервис Плюс",  "tg_chat_id": "-1009876543210" }
]
```

Можно хранить в `.env` (через запятую), в `mapping.json`, или в таблице БД `project_mapping` — выбор за разработчиком.

---

## 10. Шаги развёртывания

1. Клонировать репозиторий, создать и активировать виртуальное окружение.
2. Установить зависимости: `pip install -r requirements.txt`.
3. Скопировать `.env.example` → `.env`, заполнить все переменные.
4. Заполнить `mapping.json` (или таблицу `project_mapping`) актуальными данными.
5. Инициализировать БД: `python -c "from db import init_db; import asyncio; asyncio.run(init_db())"`.
6. Запустить сервис: `python main.py`.
7. Опционально — завернуть в Docker или systemd-сервис для автозапуска.

---

## 11. Логика обработки звонка (псевдокод)

python

```python
# poller.py — каждые POLL_INTERVAL_SEC секунд
async def poll_new_calls():
    for project in get_all_projects():
        calls = await skorozvon.fetch_successful_calls(
            project_id=project.project_id,
            since=get_last_poll_time(project.project_id)
        )
        for call in calls:
            if not await db.call_exists(call.id):
                await db.save_call(call, status="COMPLETED_NO_RECORD")

# record_checker.py — каждые RECORD_CHECK_INTERVAL_SEC секунд
async def check_pending_records():
    pending = await db.get_calls_by_status("COMPLETED_NO_RECORD")
    for call in pending:
        if call.retry_count >= RECORD_MAX_RETRIES:
            await db.update_status(call.id, "FAILED")
            continue
        record_url = await skorozvon.get_record_url(call.id)
        if record_url:
            await db.update_record_url(call.id, record_url)
            await db.update_status(call.id, "RECORD_READY")
            await send_to_telegram(call)
        else:
            await db.increment_retry(call.id)

# telegram_sender.py
async def send_to_telegram(call):
    project = get_project(call.project_id)
    text = format_message(call, project.project_name)
    await bot.send_message(chat_id=project.tg_chat_id, text=text)
    await db.update_status(call.id, "SENT")
```

---

## 12. Вопросы, которые нужно уточнить по документации Скорозвона

- Точный базовый URL API.
- Как именно передаётся авторизация: Bearer-токен, `api_key` в query, или пара `app_id` + `app_secret` (OAuth).
- Точное название поля для результата звонка и значение «Успех» (строка или числовой ID).
- Доступен ли фильтр по `project_id` и `result` в эндпоинте списка звонков.
- Как именно возвращается ссылка на запись: отдельный эндпоинт или поле в карточке звонка.
- Есть ли поддержка Webhook-нотификаций (тогда Poller можно заменить на обработчик событий).
- Лимиты запросов (rate limits).
---
## Связи
- [[AI-инструменты и советы по Claude Code]] — инструменты разработки
