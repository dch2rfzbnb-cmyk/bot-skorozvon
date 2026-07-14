# Подбор эндпоинтов Скорозвон API

## Данные для авторизации

```
Логин:           nadinaleksandr1@gmail.com
API-ключ:        d2b01c8d4ceff211a0bac3cc0c7f69939f882464f914dc8d3b65d01cccb16247
ID приложения:   29055bf486467ffb99159edf3c21881d8ec4349ee1eb61c0b172364bbcc623b7
Ключ приложения: 172f48c27f7eb1c2322526b8f92d5b25dcc9cbc8785f137a428795b3f4a4cb2a
```

> ⚠️ После завершения разработки сменить API-ключ в настройках Скорозвона.

---

## Шаг 1 — Найти документацию

Проверить эти URL по очереди:

```
https://api.skorozvon.ru/docs
https://api.skorozvon.ru/swagger
https://skorozvon.ru/api/docs
https://skorozvon.ru/help/api
https://app.skorozvon.ru/api/docs
```

Также поискать в браузере: `skorozvon api документация site:skorozvon.ru`

---

## Шаг 2 — Проверить базовые варианты авторизации

Скорозвон, судя по скрину, использует связку `api_key` + опционально `app_id` / `app_secret`.
Проверить три варианта:

### Вариант A — api_key в query-параметре
```bash
curl "https://api.skorozvon.ru/calls?api_key=d2b01c8d4ceff211a0bac3cc0c7f69939f882464f914dc8d3b65d01cccb16247"
```

### Вариант B — Bearer-токен в заголовке
```bash
curl -H "Authorization: Bearer d2b01c8d4ceff211a0bac3cc0c7f69939f882464f914dc8d3b65d01cccb16247" \
     "https://api.skorozvon.ru/calls"
```

### Вариант C — OAuth через app_id + app_secret (получить access_token)
```bash
curl -X POST "https://api.skorozvon.ru/oauth/token" \
  -d "grant_type=client_credentials" \
  -d "client_id=29055bf486467ffb99159edf3c21881d8ec4349ee1eb61c0b172364bbcc623b7" \
  -d "client_secret=172f48c27f7eb1c2322526b8f92d5b25dcc9cbc8785f137a428795b3f4a4cb2a"
```

**Критерий успеха:** ответ 200 с JSON-данными (не 401/403).

---

## Шаг 3 — Подобрать эндпоинты

Для каждого варианта проверить пути ниже. Подставлять рабочую авторизацию из Шага 2.

### 3.1 Список звонков

```bash
# Вариант 1
curl "https://api.skorozvon.ru/calls?api_key=KEY"

# Вариант 2
curl "https://api.skorozvon.ru/api/calls?api_key=KEY"

# Вариант 3
curl "https://api.skorozvon.ru/api/v1/calls?api_key=KEY"

# Вариант 4
curl "https://api.skorozvon.ru/api/v2/calls?api_key=KEY"

# Вариант 5 — отчёт по результатам
curl "https://api.skorozvon.ru/reports/calls?api_key=KEY"
```

### 3.2 Фильтрация по результату «Успех»

Когда найден рабочий эндпоинт звонков, проверить фильтры:

```bash
# По названию результата
curl "https://api.skorozvon.ru/calls?result=success&api_key=KEY"
curl "https://api.skorozvon.ru/calls?result=Успех&api_key=KEY"
curl "https://api.skorozvon.ru/calls?status=success&api_key=KEY"

# По ID результата (ID нужно узнать из справочника — см. Шаг 4)
curl "https://api.skorozvon.ru/calls?result_id=1&api_key=KEY"
```

### 3.3 Запись разговора

```bash
# Подставить реальный ID звонка из ответа на Шаг 3.1
CALL_ID="<id из ответа>"

curl "https://api.skorozvon.ru/calls/$CALL_ID/record?api_key=KEY"
curl "https://api.skorozvon.ru/calls/$CALL_ID/audio?api_key=KEY"
curl "https://api.skorozvon.ru/records/$CALL_ID?api_key=KEY"

# Или запись может быть полем внутри карточки звонка:
curl "https://api.skorozvon.ru/calls/$CALL_ID?api_key=KEY"
# ищем поля: record_url, audio_url, recording, file_url
```

### 3.4 Список проектов / кампаний / сценариев

```bash
curl "https://api.skorozvon.ru/projects?api_key=KEY"
curl "https://api.skorozvon.ru/campaigns?api_key=KEY"
curl "https://api.skorozvon.ru/scenarios?api_key=KEY"
curl "https://api.skorozvon.ru/scripts?api_key=KEY"
```

### 3.5 Справочник результатов (чтобы найти ID «Успеха»)

```bash
curl "https://api.skorozvon.ru/results?api_key=KEY"
curl "https://api.skorozvon.ru/call_results?api_key=KEY"
curl "https://api.skorozvon.ru/statuses?api_key=KEY"
```

---

## Шаг 4 — Перехват через браузер (самый надёжный способ)

1. Открыть Скорозвон в браузере, войти в аккаунт.
2. Нажать **F12** → вкладка **Network**.
3. В фильтре вверху написать **`api`** или **`xhr`**.
4. Кликнуть по любому звонку с результатом «Успех».
5. Посмотреть, какие запросы улетают — там будут точные URL и структура ответа.
6. Скопировать запрос как cURL: правой кнопкой на запрос → **Copy → Copy as cURL**.

Это даст 100% рабочие эндпоинты без какого-либо подбора.

---

## Шаг 5 — Что зафиксировать по итогу

Когда эндпоинты найдены, заполнить этот блок и передать в основное ТЗ:

```env
# Заполнить после проверки:
SKOROZVON_BASE_URL=https://???

# Схема авторизации (выбрать одно):
# query:   ?api_key=KEY
# header:  Authorization: Bearer KEY
# oauth:   POST /oauth/token → access_token

# Эндпоинты:
ENDPOINT_CALLS=???           # GET /??? — список звонков
ENDPOINT_RECORD=???          # GET /???/{id}/??? — запись разговора
ENDPOINT_PROJECTS=???        # GET /??? — список проектов
ENDPOINT_RESULTS=???         # GET /??? — справочник результатов

# Поле результата «Успех»:
RESULT_FIELD=???             # название поля (result / status / ...)
RESULT_VALUE_SUCCESS=???     # значение (Успех / success / 1 / ...)

# Поле ссылки на запись:
RECORD_URL_FIELD=???         # record_url / audio_url / file / ...
```

---

## Задача для Claude Code

```
1. Последовательно выполни все curl-запросы из Шага 2 (авторизация).
2. Как только найдёшь рабочий вариант авторизации — проверь эндпоинты из Шага 3.
3. Для каждого успешного ответа выведи: URL, статус код, первые 500 символов тела ответа.
4. Заполни блок из Шага 5 на основе найденных данных.
5. Сохрани результат в файл api_discovery_result.md.
```
