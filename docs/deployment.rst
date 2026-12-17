Развёртывание
=============

Docker
------

.. code-block:: powershell

   Copy-Item .env.example .env
   # SECRET_KEY, PUBLIC_URL (для production — https://)
   docker compose up --build

Сервисы:

.. list-table::
   :header-rows: 1
   :widths: 18 82

   * - Сервис
     - Что делает
   * - ``db``
     - ``postgres:16-alpine``, том ``pgdata``, healthcheck.
   * - ``backend``
     - FastAPI/uvicorn, том ``uploads`` → ``/data/uploads``, healthcheck.
   * - ``frontend``
     - сборка Vite + nginx, проксирует ``/api/``, порт 8080.

После старта: сайт http://localhost:8080, API http://localhost:8000/api,
Swagger http://localhost:8000/api/docs.

Переменные окружения
--------------------

.. list-table::
   :header-rows: 1
   :widths: 32 18 50

   * - Переменная
     - По умолчанию
     - Смысл
   * - ``SECRET_KEY``
     - dev-secret
     - подпись CSRF/state; в проде — случайная строка от 32 символов.
   * - ``PUBLIC_URL``
     - http://localhost:8080
     - публичный адрес; от ``https://`` включается Secure cookie.
   * - ``CORS_ORIGINS``
     - localhost
     - список origin через запятую.
   * - ``DATABASE_URL``
     - sqlite
     - в compose переопределяется на Postgres.
   * - ``UPLOAD_DIR``
     - ./uploads
     - каталог файлов; в compose — том.
   * - ``MAX_UPLOAD_MB``
     - 200
     - лимит загрузки.
   * - ``MAX_ANALYZE_MB``
     - 80
     - лимит анализа меша; больше — ручная оценка.
   * - ``ENVIRONMENT``
     - development
     - ``production`` требует HTTPS в ``PUBLIC_URL`` и сильный ``SECRET_KEY``.
   * - ``REGISTRATION_ENABLED``
     - true
     - разрешить самостоятельную регистрацию по почте.
   * - ``SESSION_MAX_AGE``
     - 604800
     - срок жизни серверной сессии, секунд.
   * - ``LOGIN_MAX_ATTEMPTS``
     - 5
     - неудачных попыток входа на почту до блокировки.
   * - ``MACHINE_HOUR_RUB``
     - 15.0
     - стоимость часа оборудования.
   * - ``MIN_PRICE_RUB``
     - 20.0
     - минимальная цена.
   * - ``GOOGLE_CLIENT_ID`` / ``SECRET``
     - —
     - Google OAuth.
   * - ``TELEGRAM_BOT_TOKEN`` / ``USERNAME``
     - —
     - Telegram Login Widget.
   * - ``ADMIN_EMAILS``
     - —
     - почты администраторов через запятую; действует только для
       подтверждённой почты Google.

Локальный запуск
----------------

Короткая шпаргалка по запуску без Docker и подключению pgAdmin:
``docs/local-setup.md`` в корне документации.

Backend:

.. code-block:: powershell

   cd backend
   ..\.venv\Scripts\python.exe -m pip install -r requirements.txt
   $env:DATABASE_URL = "sqlite+aiosqlite:///./print3d.db"
   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

Frontend:

.. code-block:: powershell

   cd frontend
   pnpm install
   pnpm dev

Vite слушает http://localhost:5173 и проксирует ``/api`` на
``http://localhost:8000``. Если порт занят, укажите другой backend:

.. code-block:: powershell

   $env:VITE_PROXY_TARGET = "http://127.0.0.1:8010"
   pnpm dev

Сборка frontend:

.. code-block:: powershell

   pnpm build

Результат — ``frontend/dist``.

Схема БД и миграции
-------------------

При старте ``init_db``:

1. создаёт таблицы через ``create_all``;
2. добавляет недостающие колонки в ``users`` и ``orders`` (переход с v0.1);
3. заполняет ``roles``, ``modeler_specialties``, ``modeler_bio``;
4. создаёт принтеры по умолчанию, если парк пуст;
5. создаёт складские карточки материалов.

Это удобно для прототипа, но **не заменяет Alembic**. Перед изменением схемы
в продакшене:

.. code-block:: bash

   alembic revision --autogenerate -m "add ..."
   alembic upgrade head

Файлы и резервные копии
-----------------------

- Файлы лежат в томе ``uploads`` (``/data/uploads``), ключ
  ``YYYY/MM/<uuid>.<ext>``.
- Наружу — только ``GET /api/files/{id}/content`` после проверки доступа.
- Бэкапить нужно **вместе**: ``pgdata`` и ``uploads``. Файл без записи в БД
  бесполезен, запись без файла даёт 410.
- Для S3/MinIO есть абстракция ``LocalStorage``: ключ уже отделён от пути.

Безопасность
------------

- Пароли хранятся как scrypt-хеши, проверяются за постоянное время; перебор
  ограничен по почте и IP. Демо-входа нет.
- Сессии серверные: случайный токен в ``httponly`` cookie, в БД — SHA-256.
  ``SameSite=Lax``, ``Secure`` при HTTPS; выход и смена пароля отзывают сессии.
- Изменяющие запросы требуют ``X-CSRF-Token``. В production приложение не
  стартует со слабым ``SECRET_KEY`` или с ``PUBLIC_URL`` без ``https://``.
- Первый администратор создаётся явно:
  ``python scripts/create_admin.py --email admin@example.com``. Первый
  зарегистрировавшийся пользователь администратором не становится.
- Загруженные файлы не отдаются статикой.
- LLM/внешних API больше нет: меньше поверхностей атаки.
- Ограничьте входящий трафик сетью университета/VPN.
- Слайсер, если появится, запускать отдельным непривилегированным worker'ом
  без сети (см. :doc:`slicer`).

Сборка документации
-------------------

.. code-block:: powershell

   cd docs
   python -m pip install -r requirements.txt
   python -m sphinx -b html . _build/html

Готовая документация — ``docs/_build/html/index.html``. Тема — Shibuya,
настройки в ``docs/conf.py``.

Если тема уже лежит локально в ``docs/.theme`` (офлайн-кэш), ``conf.py``
добавит её в ``sys.path`` автоматически; отдельная установка не нужна.

На Windows без Docker удобно использовать системный Python с Sphinx и
локальный кэш темы:

.. code-block:: powershell

   $env:PYTHONPATH = "D:\IT\project_3D\docs\.theme"
   python -m sphinx -b html docs docs/_build/html

Диагностика
-----------

.. list-table::
   :header-rows: 1
   :widths: 32 68

   * - Симптом
     - Что проверить
   * - ``bind: address already in use``
     - Порт 8000 занят. Запустите backend на 8010 и задайте
       ``VITE_PROXY_TARGET``.
   * - ``Server unavailable`` на фронте
     - Backend не запущен или прокси смотрит не туда. ``/api/health`` должен
       возвращать ``{"status":"ok"}``.
   * - ``create_all`` не добавил колонку
     - Перезапустите backend: ``init_db`` добавит недостающие колонки. Для
       сложных изменений — Alembic.
   * - Файл не скачивается
     - Проверьте том ``uploads`` и права; запись без файла отдаёт 410.
   * - Не удаётся войти по паролю
     - Проверьте, что аккаунт зарегистрирован после удаления демо-входа.
       Войти можно через Google/Telegram или заново зарегистрироваться.
   * - Нет администратора
     - Создайте его скриптом ``scripts/create_admin.py``. Роль по
       ``ADMIN_EMAILS`` выдаётся только после Google-входа с подтверждённой
       почтой.
