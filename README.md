# 3D-печать ННГУ

MVP внутреннего сервиса заявок на 3D-печать для студентов и сотрудников ННГУ.
Пользователь загружает модель (`.stl`, `.obj`, `.3mf`), видит её в 3D, получает
расчёт пластика и стоимости и отправляет заявку. Администратор ведёт очередь,
назначает принтеры, выдаёт роли и кредиты.

![Главная страница](docs/images/landing.png)

![Новая заявка с 3D-просмотром](docs/images/order.png)

> Репозиторий — прототип, а не production-сервис. Перед публикацией включите HTTPS,
> выключите `DEMO_MODE`, смените `SECRET_KEY` и настройте резервное копирование.

## Что уже работает

- **Быстрый вход**: демо-роли, Google OAuth, Telegram Login Widget.
- **Файлы**: загрузка до 200 МБ, потоковая запись на диск, SHA-256, авторизованная выдача.
- **Анализ модели**: объём, площадь, габариты, число треугольников, проверка замкнутости.
- **3D-просмотр**: Three.js, STL/OBJ/3MF, вращение, каркас, полноэкранный режим.
- **Расчёт**: вес, время печати, кредиты, квота сотрудника, предупреждения о габаритах.
- **Заявка в один клик**: значения по умолчанию + кнопка «Оформить за 1 клик».
- **«Умная строка»**: текст → материал, цвет, качество, заполнение, количество.
- **Импорт по ссылке**: Printables, Thingiverse, MakerWorld, Cults3D, MyMiniFactory, Thangs.
- **Кабинет**: баланс кредитов, квота, история начислений, статусы заявок.
- **Админка**: сводка, очередь, роли, кредиты, корректировка квоты, принтеры.
- **Docker**: Postgres + backend + frontend (nginx), два именованных тома.

## Быстрый старт (Docker)

Нужен установленный и **запущенный** Docker Desktop / Docker Engine с Compose v2.

```powershell
Copy-Item .env.example .env
# откройте .env и задайте SECRET_KEY, при необходимости выключите DEMO_MODE
docker compose up --build
```

Linux/macOS:

```bash
cp .env.example .env
docker compose up --build
```

После старта:

| Что | Адрес |
| --- | --- |
| Сайт | http://localhost:8080 |
| API | http://localhost:8000/api |
| Swagger | http://localhost:8000/api/docs |
| Health | http://localhost:8000/api/health |

**Демо-вход** (при `DEMO_MODE=true`): на странице `/login` кнопки
«Студент», «Сотрудник», «Администратор». Первый вошедший пользователь также
получает роль `admin`.

Остановить и удалить данные:

```bash
docker compose down          # контейнеры
docker compose down -v       # + база и загруженные файлы
```

### Сервисы compose

- `db` — `postgres:16-alpine`, том `pgdata`, healthcheck.
- `backend` — FastAPI/uvicorn, том `uploads` → `/data/uploads`, healthcheck.
- `frontend` — сборка Vite + nginx, проксирует `/api/` в backend, порт `8080`.

Переменные БД (`POSTGRES_*`) и `DATABASE_URL` описаны в `.env`; compose сам
переопределяет `DATABASE_URL` на `db:5432`.

## Локальный запуск без Docker

### Backend

```powershell
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL = "sqlite+aiosqlite:///./print3d.db"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Можно и из корня:

```bash
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt
cd backend
DATABASE_URL="sqlite+aiosqlite:///./print3d.db" uvicorn app.main:app --reload
```

Схема создаётся автоматически при старте (`create_all`). Для полноценных
миграций в продакшене стоит добавить Alembic.

### Frontend

```powershell
cd frontend
pnpm install
pnpm dev
```

Vite поднимет http://localhost:5173 и проксирует `/api` на `localhost:8000`.
Если тестируете OAuth, задайте `PUBLIC_URL=http://localhost:5173` в `.env`
и добавьте этот адрес в настройки Google/Telegram.

Сборка: `pnpm build`, статика — `frontend/dist`.

## Архитектура

```
project_3D/
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── requirement/base.txt
│   ├── ruff.toml
│   └── app/
│       ├── main.py              # сборка FastAPI, /api/rpc, health
│       ├── config.py            # pydantic-settings
│       ├── deps.py              # current_user / admin / db
│       ├── models.py            # RPC-конверты
│       ├── db/
│       │   ├── base.py          # DeclarativeBase
│       │   ├── connection.py    # async engine, SQLite WAL
│       │   ├── registry.py      # импорт всех ORM
│       │   └── init_db.py       # create_all + принтеры по умолчанию
│       ├── modules/
│       │   ├── auth/            # controller / models / service
│       │   ├── users/           # controller / models / orm / service
│       │   ├── files/           # controller / models / orm / service
│       │   ├── orders/          # controller / models / orm / service
│       │   ├── printers/        # controller / models / orm / service
│       │   ├── catalog/         # импорт по ссылке, справочник материалов
│       │   ├── assistant/       # «умная строка»: эвристики + LLM
│       │   └── admin/           # сводка, роли, кредиты, квота
│       ├── rpc/
│       │   ├── registry.py      # @registry.register("domain.method")
│       │   └── dispatcher.py    # JSON-RPC-подобный вызов
│       ├── security/            # cookie-сессии, Google, Telegram
│       └── services/
│           ├── mesh.py          # STL/OBJ/3MF, объём, watertight
│           ├── storage.py       # локальное хранилище
│           ├── pricing.py       # материалы, кредиты, качество
│           └── assistant.py     # LLM-клиент (опционально)
└── frontend/
    ├── Dockerfile
    ├── nginx.conf
    ├── src/
    │   ├── api/client.ts        # типизированный fetch/XHR
    │   ├── context/             # AuthProvider
    │   ├── components/          # layout, viewer, dropzone, ui
    │   ├── pages/               # Landing, Login, NewOrder, Orders, ...
    │   ├── types/               # контракты API
    │   ├── data/                # fallback-каталог, форматирование
    │   └── styles/              # токены + global.css
```

Слой `modules/<domain>` повторяет схему `tea-app`: `controller` — HTTP,
`models` — Pydantic, `orm` — SQLAlchemy, `service` — бизнес-логика. Общие
сервисы (меш, хранилище, цены, ИИ) вынесены в `app/services`, чтобы их могли
использовать разные модули без циклических импортов.

Подробнее: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) и
[docs/DECISIONS.md](docs/DECISIONS.md).

## Роли и оплата

| Роль | Возможности |
| --- | --- |
| `student` | заявки, оплата кредитами |
| `staff` | всё как студент + 200 г PLA/PETG в месяц бесплатно |
| `admin` | очередь, роли, принтеры, кредиты, квоты |

Одна внутренняя валюта — **кредит**. `1 кредит ≈ 1 г PLA`. Стоимость:

```
цена = вес × коэффициент_материала × коэффициент_качества + постобработка
```

Коэффициенты за грамм: PLA `1.0`, PETG `1.15`, ABS `1.2`, TPU `1.7`,
PA `2.0`, смола `2.8`. Поэтому смола и пластик живут в одном кошельке —
без второй валюты. Подписка сотрудника — отдельная **граммовая квота**,
она действует только на PLA/PETG и не смешивается с кредитами.

При создании заявки сервер сам выбирает оплату:

1. хватает квоты сотрудника и материал подписочный → `quota`, 0 кр.;
2. хватает кредитов → `credits`, списание при принятии заявки;
3. иначе → `manual`, оператор согласует оплату.

Отмена/отклонение оплаченной заявки возвращает кредиты. Начисления и
возвраты — это журнал `credit_transactions`, баланс всегда сумма проводок.

## Файлы и 3D-просмотр

- Принимаются `.stl`, `.obj`, `.3mf`, до 200 МБ.
- Файлы лежат в томе `uploads` (`/data/uploads`), ключ `YYYY/MM/<uuid>.<ext>`.
- Наружу — только `GET /api/files/{id}/content` после проверки владельца/админа.
- Анализ объёма выполняется в отдельном потоке; большие файлы принимаются,
  но объём может остаться `null` — тогда цену ставит оператор.
- 3MF читается как ZIP + XML, с проверкой распакованного размера.
- Просмотрщик ограничен 60 МБ / 1.5 млн треугольников, чтобы не вешать вкладку.
  Для больших моделей показывается карточка «скачайте файл».

## «Умная строка»

Без ключа LLM работает локальный разбор: материалы, цвета, «2 шт», «25%»,
«прочный», «срочно», «покрасить». С `LLM_API_KEY` (OpenRouter-совместимый API)
поля уточняет модель; ответ валидируется по тем же справочникам. Если LLM
недоступна, форма всё равно заполняется эвристиками.

## Импорт по ссылке

`POST /api/catalog/extract` читает OpenGraph/HTML и ищет прямые ссылки на
`.stl/.obj/.3mf`; `POST /api/catalog/import` скачивает файл в хранилище.

Поддерживаются домены Printables, Thingiverse, MakerWorld, Cults3D,
MyMiniFactory, Thangs, GitHub и прямые ссылки на файлы.

**Printables** закрыт Cloudflare для обычных страниц, поэтому сервис читает
его публичный GraphQL API: по любой ссылке вида
`printables.com/model/<id>/…` возвращает название, описание и список файлов
проекта (`.3mf`, `.stl`, …). Скачивание по ссылке `/api/files/<id>` требует
входа на Printables — если сервис получит 401/403, он честно скажет об этом
и предложит загрузить файл вручную.

Из **Thingiverse** дополнительно читается JSON-LD (`contentUrl`), где обычно
лежат прямые ссылки на STL.

Крупные площадки часто отдают файлы только авторизованным пользователям —
сервис честно сообщает об этом и предлагает загрузить файл вручную.

Для защиты от SSRF проверяются схема, домен и адреса DNS. Если рабочая сеть
подменяет DNS площадки служебным адресом (VPN/прокси-фильтр, например
`198.18.x.x`), импорт с сервера не пройдёт — это осознанно, чтобы сервер не
ходил во внутреннюю сеть. В таком случае файл загружают вручную.

## Основные API-методы

| Метод | Назначение |
| --- | --- |
| `POST /api/auth/demo` | демо-вход (`student`, `staff`, `admin`) |
| `GET /api/auth/me` | текущий пользователь, баланс, квота |
| `GET /api/materials` | справочник материалов/цветов/качества |
| `POST /api/files` | загрузка модели (multipart) |
| `GET /api/files/{id}/content` | скачивание/просмотр |
| `POST /api/orders/quote` | расчёт без создания |
| `POST /api/orders` | создание заявки |
| `GET /api/orders` | список (`scope=mine\|all` для админа) |
| `POST /api/orders/{id}/cancel` | отмена новой заявки |
| `GET /api/printers` | активный парк |
| `POST /api/catalog/extract` | разбор ссылки |
| `POST /api/catalog/import` | импорт файла по ссылке |
| `POST /api/assistant/suggest` | «умная строка» |
| `GET /api/admin/stats` | сводка |
| `PATCH /api/admin/orders/{id}` | статус, принтер, цена, заметка |
| `GET/PATCH /api/admin/users` | роли, блокировка, кредиты, квота |
| `POST /api/admin/printers` | CRUD принтеров |
| `POST /api/rpc` | пакетные вызовы `materials.catalog`, `orders.statuses` |

## Безопасность и эксплуатация

- Сессии — подписанные `httponly` cookie, `SameSite=Lax`; в проде нужен HTTPS
  (тогда включится `Secure` автоматически по `PUBLIC_URL=https://...`).
- `DEMO_MODE=true` позволяет любому получить роль администратора — выключите
  на публичном стенде.
- Загруженные файлы не отдаются статикой: только через проверку доступа.
- LLM получает только текст запроса и имена файлов, не сами модели.
- Ограничьте входящий трафик университетской сетью/VPN.
- Резервные копии: том `pgdata` + том `uploads` (файлы и метаданные должны
  бэкапиться вместе).
- `create_all` удобен для MVP, но не заменяет миграции. Перед изменением схемы
  в проде добавьте Alembic.

## Дорожная карта

1. **Моделирование**: заявки без файла, роли `modeler` (CAD/Blender), эскроу
   кредитов, рейтинг и портфолио.
2. **Оператор**: отдельная роль для печати, чтобы `staff` оставался заказчиком.
3. **Уведомления**: Telegram-бот/email о смене статуса.
4. **Склад пластика**: партии, остатки, автоматическое списание.
5. **S3/MinIO** как альтернатива локальному тому, превью-миниатюры.
6. **PWA** и офлайн-доступ к своим заявкам.
