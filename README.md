# Periods Catalog API

REST API каталога периодов (месяцы и кварталы). Услуга это период с порядковым номером и количеством дней. Бэкенд на FastAPI, данные в PostgreSQL (ORM SQLAlchemy, миграции Alembic), фото и видео в MinIO, сессии и лента в Redis.

## Запуск

1. Поднять сервисы (PostgreSQL, Adminer, MinIO, Redis): `docker compose up -d`
2. Создать файл `.env` (имена переменных):
   `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET`, `MINIO_SECURE`; для Redis по умолчанию `REDIS_HOST=localhost`, `REDIS_PORT=6379`, время жизни сессии `SESSION_TTL_SECONDS=3600`, имя куки `SESSION_COOKIE_NAME=session_id`
3. Применить миграции: `alembic upgrade head`
4. Запустить сервер: `python main.py` (слушает `0.0.0.0:8000`, локально http://127.0.0.1:8000). Описание методов в Swagger: http://127.0.0.1:8000/docs

## Методы API

Все адреса начинаются с `/api`. Ответы в формате JSON без обёртки `status` и `message`: результат определяет код ответа. Авторизация построена на сессиях: после входа сервер создаёт сессию в Redis и выставляет HttpOnly-куку `session_id` (время жизни 3600 секунд). Методы 3-7 и 10 доступны только после входа, без сессии они возвращают `401`. Список и лента (методы 1, 2, 11-13) доступны и гостю. Куку session_id берут из F12 → Application → Cookies и добавляют в заголовок Cookie каждого запроса создателя.

Системные поля (`id`, статус, создатель, даты создания и формирования) вычисляет сервер. Если клиент пришлёт их в теле запроса, ответ будет `422`.

### Домен periods (услуги)

| № | Метод | Адрес | Что делает | Тело запроса | Успех | Ошибки |
|---|---|---|---|---|---|---|
| 1 | GET | `/api/periods?min_days=&page=&limit=` | Список опубликованных периодов с фильтром по минимальному количеству дней и пагинацией: `page` с 1, `limit` от 1 до 100 (по умолчанию 20). В ответе `items`, `total`, `page`, `limit`, `pages` и `query_ms` (время запроса к БД, мс) | нет | 200 | 422 |
| 2 | GET | `/api/periods/feed` и `/api/periods/feed/{id}?next=true` | Лента: одна опубликованная услуга. Без id первая, с id эта, с id и `next=true` следующая по порядку (после последней первая) | нет | 200 | 404 |
| 3 | GET | `/api/periods/draft` | Черновик текущего пользователя (не более одного), id не указывается | нет | 200 | 401, 404 |
| 4 | POST | `/api/periods` | Создание черновика: название, фото и короткое видео как файлы | form-data: `title`, `image`, `video` | 201 | 400, 401, 409, 422 |
| 5 | PUT | `/api/periods/{id}` | Публикация черновика (статус `draft` → `published`) | JSON: `description`, `order_number`, `days_count` | 200 | 401, 403, 404, 409, 422 |
| 6 | DELETE | `/api/periods/{id}` | Мягкое удаление своего периода (строка остаётся в БД, статус `deleted`) | нет | 204 | 401, 403, 404 |
| 7 | POST | `/api/periods/{id}/like` | Лайк от текущего пользователя: `like` 1 ставит, 0 отменяет | JSON: `like` | 200 | 401, 404, 422 |

### Домен feed (лента в Redis)

| № | Метод | Адрес | Что делает | Тело запроса | Успех | Ошибки |
|---|---|---|---|---|---|---|
| 11 | POST | `/api/feed` | Формирует ленту при загрузке приложения: если ленты в Redis нет, создаёт 100 случайных неповторяющихся карточек. Возвращает текущую карточку | нет | 200 | 404 |
| 12 | GET | `/api/feed/current` | Текущая карточка ленты (`number` от 1 до 100) | нет | 200 | 404 |
| 13 | POST | `/api/feed/next` | Следующая карточка. После сотой формируется новый набор из 100 карточек | нет | 200 | 404 |

Гость определяется случайной кукой `feed_sid`, авторизованный пользователь по id.

### Домен users (пользователи)

| № | Метод | Адрес | Что делает | Тело запроса | Успех | Ошибки |
|---|---|---|---|---|---|---|
| 8 | POST | `/api/users` | Регистрация. Пароль сохраняется только в виде хэша | JSON: `login`, `password` | 201 | 409, 422 |
| 9 | POST | `/api/users/login` | Аутентификация: проверяет пароль, создаёт сессию в Redis и выставляет куку `session_id` | JSON: `login`, `password` | 200 | 401, 422 |
| 10 | POST | `/api/users/logout` | Деавторизация: удаляет сессию из Redis и куку | нет (кука `session_id`) | 204 | 401 |

### Коды ответов

| Код | Когда |
|---|---|
| 200 | чтение, публикация, лайк |
| 201 | черновик или пользователь создан |
| 204 | удаление, выход (тела нет) |
| 400 | неверный тип или пустой файл |
| 401 | нет сессии или она истекла (требуется вход) |
| 403 | чужая услуга |
| 404 | не найдено или уже удалено (удалённые клиенту не передаются) |
| 409 | второй черновик, повторная публикация, занятый логин |
| 422 | ошибка данных: лишнее поле, значение вне диапазона, нет файла |

### Ограничения полей запроса

| Поле | Ограничение |
|---|---|
| `title` | 1-100 символов |
| `image` | файл `image/jpeg`, `image/png` или `image/webp` |
| `video` | файл `video/mp4` или `video/webm` |
| `description` | 1-500 символов |
| `order_number` | целое, не меньше 1 |
| `days_count` | целое, от 1 до 366 |
| `like` | только 0 или 1 |
| `login` | 3-50 символов, уникальный |
| `password` | 6-64 символа |

### Поля ответов

Список (метод 1):

```json
{
  "items": [
    {
      "id": 1,
      "title": "Октябрь",
      "days_count": 31,
      "image_url": "http://192.168.1.71:9000/forecasts/forecast_oct_2026.png",
      "description_en": "Golden autumn forest by a calm lake at sunset with orange maple leaves",
      "likes_count": 5,
      "is_mine": 0
    }
  ],
  "total": 100016,
  "page": 1,
  "limit": 10,
  "pages": 10002,
  "query_ms": 1.2
}
```

Лента (метод 2):

```json
{
  "id": 1,
  "title": "Октябрь",
  "description": "Отчётный период — октябрь 2026 года",
  "order_number": 10,
  "days_count": 31,
  "video_url": "http://localhost:9000/periods/8b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e.mp4",
  "likes_count": 5,
  "is_liked": 0
}
```

Черновик, результат создания и публикации (методы 3, 4, 5): `id`, `title`, `description`, `order_number`, `days_count`, `image_url`, `video_url`. Пока поля не заполнены (до публикации), `description`, `order_number` и `days_count` приходят как `null`.

| Поле | Значение |
|---|---|
| `is_mine` | 1, если создатель услуги это текущий пользователь. По нему интерфейс решает, показывать ли кнопку «Удалить» |
| `is_liked` | 1, если текущий пользователь уже поставил лайк. По нему интерфейс рисует нажатое сердце, а при нажатии отправляет `like: 0` или `like: 1` |
| `likes_count` | количество лайков услуги |
| `image_url`, `video_url` | полный адрес файла в MinIO |

## Статусы услуги

| Статус | Значение |
|---|---|
| `draft` | черновик, у пользователя не более одного |
| `published` | опубликована, видна всем |
| `deleted` | удалена (мягкое удаление), клиенту не передаётся |

Переходы: `draft` → `published` (метод 5), `draft` или `published` → `deleted` (метод 6). Возврат в черновик невозможен.

## Файлы

Фото и видео загружаются в MinIO (бакет задаётся в `MINIO_BUCKET`, в проекте `forecasts`). Имя файла генерируется на латинице, вида `<uuid>.<расширение>`. В полях `image_url` и `video_url` БД хранится это имя, полный адрес собирается при формировании ответа.

## Таблицы БД

### users

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| `id` | INTEGER, PK | да | идентификатор |
| `login` | VARCHAR(50), уникальное | да | логин |
| `password` | VARCHAR(128) | да | хэш пароля (`соль$хэш`) |

### periods

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| `id` | INTEGER, PK | да | идентификатор |
| `title` | VARCHAR(100) | да | название периода |
| `description` | VARCHAR(500) | нет | краткое описание, заполняется при публикации |
| `description_en` | VARCHAR(120) | нет | краткое описание на английском (50-100 символов) для поиска по картинке |
| `status` | VARCHAR(20) | да | `draft`, `published` или `deleted` |
| `image_url` | VARCHAR(255) | да | имя файла фото |
| `video_url` | VARCHAR(255) | да | имя файла видео |
| `order_number` | INTEGER | нет | порядковый номер периода, заполняется при публикации |
| `days_count` | INTEGER | нет | количество дней в периоде, заполняется при публикации |
| `created_at` | TIMESTAMP | да | дата создания |
| `published_at` | TIMESTAMP | нет | дата формирования (публикации), пустая у черновика |
| `creator_id` | INTEGER, FK → `users.id` | да | создатель |

Индекс `ix_periods_days_count` по полю `days_count` ускоряет фильтр `min_days` (подробнее в разделе про доп. 1).

### likes

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| `id` | INTEGER, PK | да | идентификатор |
| `user_id` | INTEGER, FK → `users.id` | да | кто поставил лайк |
| `period_id` | INTEGER, FK → `periods.id` | да | какой услуге |

Связь многие-ко-многим между пользователями и услугами.

## Сессии и Redis

Сессия хранится в Redis как хэш по ключу `session:<идентификатор>` с полями `user_id` и `login`. Идентификатор непредсказуемый (`secrets.token_urlsafe(32)`), он же значение куки `session_id`. Через `SESSION_TTL_SECONDS` (3600 секунд) ключ удаляется автоматически.

Скрипт `logins.lua` возвращает логины пользователей всех активных сессий. Запуск: скопировать скрипт в контейнер `docker cp logins.lua periods_redis:/logins.lua`, затем `docker exec periods_redis redis-cli --eval /logins.lua`.

### Лента

Лента хранится в Redis отдельно для каждого гостя (`g...`, из куки `feed_sid`) или пользователя (`u<id>`):

| Ключ | Тип | Что хранит |
|---|---|---|
| `feed:<ident>:cards` | список | 100 карточек в JSON |
| `feed:<ident>:seen` | множество | id уже показанных периодов |
| `feed:<ident>:pos` | строка | позиция в ленте |
| `feed:<ident>:batch` | строка | номер набора |

Время жизни ключей `FEED_TTL_SECONDS` (3600 секунд), размер набора `FEED_SIZE` (100).

## Postman

Коллекция методов лежит в файле `Periods api.postman collection.json`. Импорт: Postman → Import → выбрать файл. Куку `session_id` после запроса входа Postman подставляет в следующие запросы сам.

## Доп. 1. Индексы, пагинация и лента (ветка `feature/indexes-pagination`)

В таблице `periods` более 100 000 услуг (основные карточки: 12 месяцев и 4 квартала, остальные сгенерированы как «Период №N»).

### Индекс

В `models/period.py` описан индекс по `days_count`:

```python
__table_args__ = (Index("ix_periods_days_count", "days_count"),)
```

Проверка и сравнение времени (Adminer, SQL-консоль):

```sql
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'periods';
EXPLAIN ANALYZE SELECT count(*) FROM periods WHERE status = 'published' AND days_count >= 366;
DROP INDEX ix_periods_days_count;
EXPLAIN ANALYZE SELECT count(*) FROM periods WHERE status = 'published' AND days_count >= 366;
CREATE INDEX ix_periods_days_count ON periods (days_count);
ANALYZE periods;
```

С индексом в плане `Index Scan` или `Bitmap Index Scan`, без него `Seq Scan`. Каждый запрос `GET /api/periods` возвращает время запроса к БД в поле `query_ms`. Для замеров запрос повторяют 4-5 раз (первый прогревает кеш).

### Пагинация

`GET /api/periods?min_days=&page=&limit=`: размер страницы ограничен (`limit` не больше 100), ответ содержит `total` и `pages`.

### Лента в Redis

Лента формируется при загрузке приложения (`POST /api/feed`): 100 случайных неповторяющихся опубликованных карточек с порядковыми номерами. После просмотра 100 карточек формируется новый набор (`POST /api/feed/next`). Просмотр в Redis:

```bash
docker exec -it periods_redis redis-cli
KEYS feed:*
LLEN feed:<ident>:cards
```

## Доп. 2. Бэкенд для нативного приложения Tauri (ветка `feature/tauri-native`)

- Поле `description_en` (VARCHAR(120), краткое описание на английском для поиска по картинке) добавлено миграцией Alembic `add description_en to periods` и возвращается в `GET /api/periods` и подробной карточке.
- CORS (`CORSMiddleware` в `main.py`): разрешены источники `http://tauri.localhost`, `https://tauri.localhost`, `tauri://localhost`, `http://localhost:1420`, `http://localhost:3000`.
- Сервер слушает `0.0.0.0:8000` и доступен по IP компьютера в локальной сети. Разрешить порты в брандмауэре Windows (PowerShell от администратора):

```powershell
New-NetFirewallRule -DisplayName "periods-api" -Direction Inbound -Protocol TCP -LocalPort 8000,9000 -Action Allow
```

- В `.env` `MINIO_ENDPOINT` указан как `<IP компьютера>:9000` (например, `192.168.1.71:9000`), поэтому ссылки на картинки в ответах содержат IP, а не `localhost`. В БД хранятся только имена файлов.
- IP компьютера в локальной сети: `ipconfig` (IPv4-адрес). После смены IP обновить `MINIO_ENDPOINT` и `.env.tauri` во фронтенде.
