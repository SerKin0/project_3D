# Локальный запуск и pgAdmin

Короткая шпаргалка для этого репозитория: как поднять проект без Docker и как
посмотреть базу через pgAdmin.

## 1. Запуск без Docker

Нужны Python 3.11+ (проверено на 3.12) и Node.js 20+ с pnpm.

### 1.1. Backend

Из корня репозитория:

```powershell
cd D:\IT\project_3D
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Запуск (по умолчанию используется SQLite, отдельная СУБД не нужна):

```powershell
cd D:\IT\project_3D\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8010
```

Почему 8010: порт 8000 на этой машине уже занят другим процессом. Если он
свободен, можно оставить `--port 8000`, тогда шаг с `VITE_PROXY_TARGET` ниже
не нужен.

Проверка:

- API: http://127.0.0.1:8010/api/health
- Swagger: http://127.0.0.1:8010/api/docs

Настройки backend читает из `.env` в корне проекта. Для SQLite там уже стоят
`DATABASE_URL=sqlite+aiosqlite:///./print3d.db` и `UPLOAD_DIR=./uploads`;
файл базы появится в `backend\print3d.db`.

### 1.2. Frontend

Во втором терминале:

```powershell
cd D:\IT\project_3D\frontend
pnpm install
$env:VITE_PROXY_TARGET = "http://127.0.0.1:8010"
pnpm dev
```

Откройте http://localhost:5173. Vite проксирует `/api` на backend.

Если backend на 8000, строку `$env:VITE_PROXY_TARGET` пропустите.

### 1.3. Вход

На http://localhost:5173/login зарегистрируйтесь по почте и паролю (от 12
символов: строчная и заглавная буквы, цифра и специальный символ). Демо-входа
нет.

Первый администратор создаётся после запуска backend:

```powershell
cd backend
$env:ADMIN_PASSWORD = "длинный-случайный-пароль"
..\.venv\Scripts\python.exe scripts\create_admin.py --email admin@example.com
```

Остановка — `Ctrl+C` в каждом терминале.

### Если pnpm не найден

Поставьте Node.js LTS, затем в новом терминале:

```powershell
npm install -g pnpm
pnpm --version
```

## 2. pgAdmin

pgAdmin **не умеет открывать SQLite**. Чтобы смотреть данные через pgAdmin,
нужен PostgreSQL — контейнер из `docker-compose.yml` или локальная установка.
Выберите один вариант.

### Вариант A. PostgreSQL из Docker (удобнее)

Поднять только базу:

```powershell
cd D:\IT\project_3D
docker compose up -d db
docker compose ps
```

В `docker-compose.yml` порт базы опубликован только на localhost:
`127.0.0.1:5433` (параметр `POSTGRES_PORT`, по умолчанию 5433, чтобы не
конфликтовать с локальным PostgreSQL на 5432).

Данные для входа в pgAdmin:

| Поле | Значение |
| --- | --- |
| Host | `127.0.0.1` |
| Port | `5433` |
| Maintenance database | `print3d` |
| Username | `print3d` |
| Password | `change-me` (из `POSTGRES_PASSWORD` в `.env`) |

Подключить к этой базе сам backend:

```powershell
cd D:\IT\project_3D\backend
$env:DATABASE_URL = "postgresql+asyncpg://print3d:change-me@127.0.0.1:5433/print3d"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8010
```

При первом старте backend сам создаст таблицы и стартовые данные.

Регистрация сервера в pgAdmin:

1. Правый клик по **Servers** → **Register** → **Server…**
2. Вкладка **General**: Name — `print3d local`.
3. Вкладка **Connection**: Host `127.0.0.1`, Port `5433`, Maintenance database
   `print3d`, Username `print3d`, Password `change-me`, включите **Save
   password**.
4. **Save** → откройте **print3d local → Databases → print3d → Schemas →
   public → Tables**.
5. Нужная таблица: правый клик → **View/Edit Data → First 100 Rows**; для SQL —
   **Tools → Query Tool**.

Если меняли `POSTGRES_PASSWORD` после первого запуска, контейнер продолжит
использовать старый пароль из тома. Для локального стенда проще пересоздать
данные: `docker compose down -v`, затем `docker compose up -d db`.

### Вариант B. Локальный PostgreSQL 17

На этой машине PostgreSQL 17 уже слушает `127.0.0.1:5432`. Создайте роль и
базу (введите пароль пользователя `postgres`):

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres
```

В консоли `psql`:

```sql
CREATE ROLE print3d LOGIN PASSWORD 'change-me';
CREATE DATABASE print3d OWNER print3d;
\q
```

В pgAdmin зарегистрируйте сервер: Host `127.0.0.1`, Port `5432`,
Maintenance database `print3d`, Username `print3d`, Password `change-me`.

Backend на локальный PostgreSQL:

```powershell
cd D:\IT\project_3D\backend
$env:DATABASE_URL = "postgresql+asyncpg://print3d:change-me@127.0.0.1:5432/print3d"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8010
```

## 3. Быстрая диагностика

| Симптом | Что проверить |
| --- | --- |
| `pnpm` не распознан | Node.js не в PATH: переустановите LTS и откройте новый терминал |
| `address already in use` на 8000 | Запустите backend на 8010 и задайте `VITE_PROXY_TARGET` |
| Frontend пишет «Сервер недоступен» | `http://127.0.0.1:8010/api/health` должен вернуть `{"status":"ok"}` |
| pgAdmin: connection refused | `docker compose ps` — контейнер `db` healthy; порт `5433` слушается |
| pgAdmin: password authentication failed | Пароль должен совпадать с `POSTGRES_PASSWORD`; после смены пароля нужен `down -v` |
| Нужно посмотреть SQLite | pgAdmin не подойдёт, используйте DB Browser for SQLite и файл `backend\print3d.db` |
