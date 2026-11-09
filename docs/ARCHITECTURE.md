# Архитектура

## 1. Принцип

Проект разделён на три независимых слоя:

1. **Postgres** — единственный источник истины (пользователи, кредиты, заявки, файлы, принтеры).
2. **FastAPI** — доменные модули, доступ к БД, файловое хранилище, расчёты.
3. **React SPA** — интерфейс; в Docker раздаётся nginx, который проксирует `/api/` в backend.

Frontend не знает паролей и не хранит JWT: аутентификация — подписанная
cookie-сессия, браузер отправляет её автоматически.

## 2. Backend

### 2.1 Слои модуля

Каждый домен в `app/modules/<domain>/` состоит из четырёх файлов:

| Файл | Ответственность |
| --- | --- |
| `controller.py` | FastAPI-роутер, валидация запроса, HTTP-коды |
| `models.py` | Pydantic-схемы входа/выхода |
| `orm.py` | SQLAlchemy-модели |
| `service.py` | транзакции, правила, расчёты |

Контроллер не работает с ORM напрямую: он вызывает `service`, а `service`
возвращает ORM-объекты, которые Pydantic сериализует через `from_attributes`.
Такое разделение позволяет тестировать бизнес-логику без HTTP и повторно
использовать её из RPC.

### 2.2 Зависимости запроса

```
HTTP request
  └─ CORS middleware
      └─ get_optional_user  (cookie → подпись → db.get(User))
          └─ get_current_user / require_admin
              └─ endpoint(controller)
                  └─ service(db, user, payload)
                      └─ SQLAlchemy async session → Postgres
```

`get_db` — генератор `AsyncSession`; FastAPI кэширует зависимость в пределах
запроса, поэтому `get_current_user` и endpoint используют одну сессию.
Сессия закрывается после ответа, незавершённая транзакция откатывается.

### 2.3 Домены

| Модуль | Что делает |
| --- | --- |
| `auth` | demo/Google/Telegram вход, `/auth/me`, logout |
| `users` | профиль, баланс, квота, транзакции |
| `files` | приём, анализ, выдача, удаление staged-файлов |
| `orders` | quote, создание, список, статусы, оплата/возврат |
| `printers` | парк принтеров, публичный список и CRUD |
| `catalog` | материалы + импорт по ссылке |
| `assistant` | эвристики и LLM |
| `admin` | сводка, роли, кредиты, квоты, очередь |

`admin` не дублирует логику: он вызывает `orders.service` и `users.service`.

### 2.4 Модель данных

```
users 1 ─── * credit_transactions
  │ 1
  ├── * quota_adjustments
  └── * orders 1 ─── * files
             │ 1
             ├── * order_events
             └── 1 printers
```

- `users` — роль `student|staff|admin`, внешние идентификаторы Google/Telegram.
- `credit_transactions` — неизменяемый журнал: `+` бонус/начисление, `−` оплата.
- `quota_adjustments` — ручные корректировки месячной квоты.
- `orders` — параметры печати, вес, цена, `billing`, `charged`, дедлайн.
- `files` — метаданные и результаты анализа; `order_id = NULL` означает staged.
- `order_events` — аудит смены статусов.
- `printers` — габариты, материалы, часы в день, активность.

Баланс кредитов не хранится в `users`: он вычисляется как `SUM(delta)`.
Это исключает расхождение баланса и истории; для больших объёмов можно
добавить материализованный кэш.

### 2.5 Статусы заявки

```
new ──accept──► accepted ──start──► printing ──finish──► done
 │                 │                   │
 ├──cancel────────┴──reject───────────┴──► rejected/cancelled
```

- `new` — заявка создана, ждёт проверки.
- `accepted` — оператор принял; для `credits` именно здесь списываются кредиты.
- `printing` — печать.
- `done` — готово.
- `rejected` / `cancelled` — закрытие; если было списание, делается возврат.

Пользователь может отменить только `new`. Оператор меняет статусы через
`PATCH /api/admin/orders/{id}`; каждое изменение пишет `order_event`.

### 2.6 Расчёт

1. `files` отдают объём каждой модели (мм³).
2. `pricing.compute_quote`:
   - `weight = Σ volume / 1000 × density × (shell + (1-shell) × infill) × qty`;
   - цена = `weight × price_per_g × quality_mult + postprocessing`;
   - минимальная цена — 5 кредитов;
   - время печати оценивается по пропускной способности материала.
3. `orders.service.build_quote` добавляет:
   - проверку габаритов против принтеров (с учётом поворота на 90°);
   - предупреждения о незамкнутом меше, единицах, крупном заказе;
   - остаток квоты и баланс кредитов;
   - выбор `billing`: `quota → credits → manual`.

Расчёт всегда выполняется на сервере; клиентский `quote` — только предпросмотр.
При создании заявки цена пересчитывается заново.

### 2.7 Файловый конвейер

```
UploadFile ──stream 1 MiB──► .part ──sha256──► rename
     │                                         │
     └─ size limit 200 MiB                     ▼
                                       volume/key
                                              │
                              thread: parse_mesh (STL/OBJ/3MF)
                                              │
                                       files row (staged)
```

- До 200 МБ; анализ до 80 МБ (иначе `parse_error` и ручная оценка).
- 3MF: ZIP + XML, лимит распакованного размера 400 МБ, трансформации build item.
- Watertight считается по рёбрам, только до 120k треугольников (иначе `null`).
- Отдача — `FileResponse` после `can_view`.

### 2.8 Аутентификация

| Способ | Как проверяется |
| --- | --- |
| demo | `DEMO_MODE`, фиксированные email персон |
| Google | OAuth code → token → userinfo (`sub`, `email_verified`) |
| Telegram | HMAC-SHA256 по `bot_token`, проверка `auth_date` |

Cookie: `URLSafeTimedSerializer` с `SECRET_KEY`, срок 30 дней, `httponly`,
`SameSite=Lax`, `Secure` при `https://` в `PUBLIC_URL`.

Первый пользователь в пустой БД получает `admin`; email из `ADMIN_EMAILS`
получает `admin` при входе. Это bootstrap, а не постоянная авторизация.

### 2.9 RPC

`/api/rpc` — небольшой JSON-RPC-слой для пакетных вызовов:

```json
{"calls": [
  {"id": "m", "method": "materials.catalog", "params": {}},
  {"id": "s", "method": "orders.statuses", "params": {}}
]}
```

Методы регистрируются декоратором в контроллерах:

```python
@registry.register("orders.statuses")
def rpc_order_statuses(): ...
```

Это повторяет паттерн `tea-app` и даёт фронтенду возможность делать
несколько справочных вызовов одним запросом. Основной API — REST.

## 3. Frontend

### 3.1 Карта

```
src/
├── api/client.ts          типизированные вызовы, ошибки, XHR-прогресс
├── context/AuthContext    me / loading / loginDemo / logout / refresh
├── components/
│   ├── layout             Sidebar, Header, AppLayout
│   ├── model-viewer       Three.js STL/OBJ/3MF
│   ├── file-dropzone      drag&drop + импорт по ссылке
│   └── ui                 badges, toast, spinner, иконки, form-заголовки
├── pages/                 Landing, Login, NewOrder, Orders, OrderDetail,
│                          Profile, Admin, NotFound
├── types/index.ts         контракты API
├── data/                  fallback-каталог, форматирование, подписи
└── styles/                variables.css + global.css
```

### 3.2 Состояние

Глобального store нет: `AuthContext` хранит пользователя, страницы — локальное
состояние. Для MVP это меньше кода и предсказуемее, чем Redux/Zustand.
Запросы идут напрямую в `api/client.ts`; `credentials: 'include'` включает cookie.

### 3.3 3D-просмотрщик

- Three.js + `OrbitControls`.
- Ленивые `import()` для `STLLoader`, `OBJLoader`, `3MFLoader` — отдельные чанки.
- Геометрия центрируется, ставится на сетку, камера подбирается по bounding box.
- Цвет берётся из выбранного пластика; для очень тёмных цветов слегка
  осветляется, чтобы форма читалась.
- Ограничения: 60 МБ / 1.5 млн треугольников; иначе — карточка скачивания.
- `ResizeObserver`, `requestAnimationFrame`, полная очистка геометрий и WebGL.

### 3.4 Быстрый сценарий

1. `GET /files/staged` при открытии — восстановление незавершённых загрузок.
2. Drag&drop → XHR с прогрессом → анализ → автоподстановка названия.
3. Параметры по умолчанию: PLA, чёрный, 0.2 мм, 15%, 1 шт.
4. Debounce 350 мс → `POST /orders/quote` → цена/квота/предупреждения.
5. «Оформить за 1 клик» или обычная кнопка → `POST /orders`.
6. «Умная строка» заполняет поля до расчёта; примеры запускаются одним кликом.

На мобильных появляется нижняя панель с ценой и кнопкой оформления, чтобы
не искать её в конце длинной формы.

## 4. Развёртывание

```
browser ──:8080──► nginx (SPA + /api proxy) ──► uvicorn:8000 ──► postgres:5432
                                                   │
                                                   └── volume uploads:/data/uploads
```

- nginx: `client_max_body_size 220m`, таймауты 300 с, отключена буферизация
  для загрузок/скачиваний.
- backend: healthcheck `/api/health` (SELECT 1), старт после `db` healthy.
- frontend: собирается в `node:22-alpine`, раздаётся `nginx:1.27-alpine`.

## 5. Ограничения MVP

- `create_all` вместо миграций.
- Локальный диск вместо S3; нет дедупликации и превью-миниатюр.
- Нет роли `modeler` и заявок на моделирование.
- Нет уведомлений (статус виден при обновлении страницы).
- Импорт с площадок зависит от их HTML/авторизации.
- Один сервер, без очереди задач: анализ меша выполняется в пуле потоков.
