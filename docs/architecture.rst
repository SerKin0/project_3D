Архитектура
===========

Принцип
-------

Проект разделён на три независимых слоя:

1. **Postgres** (или SQLite для локальной разработки) — единственный источник
   истины: пользователи, роли, кредиты, заявки, файлы, принтеры, склад,
   катушки.
2. **FastAPI** — доменные модули, доступ к БД, файловое хранилище, расчёты.
3. **React SPA** — интерфейс; в Docker раздаётся nginx, который проксирует
   ``/api/`` в backend.

Frontend не хранит JWT: аутентификация — подписанная cookie-сессия, браузер
отправляет её автоматически.

Backend
-------

Слои модуля
~~~~~~~~~~~

Каждый домен в ``app/modules/<domain>/`` состоит из четырёх файлов:

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - Файл
     - Ответственность
   * - ``controller.py``
     - FastAPI-роутер, валидация запроса, HTTP-коды.
   * - ``models.py``
     - Pydantic-схемы входа/выхода.
   * - ``orm.py``
     - SQLAlchemy-модели.
   * - ``service.py``
     - транзакции, правила, расчёты.

Контроллер не работает с ORM напрямую: он вызывает ``service``, а ``service``
возвращает ORM-объекты, которые Pydantic сериализует через
``from_attributes``. Это позволяет тестировать бизнес-логику без HTTP и
повторно использовать её из RPC.

Домены
~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Модуль
     - Что делает
   * - ``auth``
     - demo/Google/Telegram вход, ``/auth/me``, logout.
   * - ``users``
     - профиль, роли, контакты моделиста, баланс, транзакции, ``/modelers``.
   * - ``files``
     - приём, анализ, выдача и удаление staged-файлов.
   * - ``orders``
     - quote, создание, список, статусы, оплата/возврат, ZIP-архив.
   * - ``printers``
     - парк принтеров, публичный список и CRUD.
   * - ``materials``
     - каталог, склад, производитель и параметры филамента.
   * - ``spools``
     - катушки заказчика: предложение, приём, обмен на кредиты, списание.
   * - ``workshop``
     - рабочее место печатника: очередь, принять/начать/завершить/отказаться,
       комментарии.
   * - ``admin``
     - сводка, заявки, пользователи и роли, кредиты.

Модуль ``admin`` не дублирует логику: он вызывает ``orders.service`` и
``users.service``. ``workshop`` делает то же самое, но с ограниченными
правами печатника.

Зависимости запроса
~~~~~~~~~~~~~~~~~~~

.. code-block:: text

   HTTP request
     └─ CORS middleware
         └─ get_optional_user  (cookie → подпись → db.get(User))
             └─ get_current_user / require_admin / require_workshop
                 └─ endpoint(controller)
                     └─ service(db, user, payload)
                         └─ SQLAlchemy async session → БД

``get_db`` — генератор ``AsyncSession``; FastAPI кэширует зависимость в
пределах запроса. Сессия закрывается после ответа, незавершённая транзакция
откатывается.

Модель данных
-------------

.. code-block:: text

   users 1 ─── * credit_transactions
     │ 1
     ├── * orders 1 ─── * files
     │      │ 1
     │      ├── * order_events
     │      ├── 1 printers
     │      └── 1 spools
     ├── * spools (владелец катушки)
     └── * orders (заказчик)

   material_stock — справочник остатков и профилей материалов

- ``users`` — основная роль ``role``, полный набор ``roles`` (JSON), контакты
  моделиста и Telegram-username.
- ``credit_transactions`` — неизменяемый журнал: ``+`` бонус/начисление,
  ``−`` оплата. Баланс — это ``SUM(delta)``, а не отдельное поле.
- ``orders`` — параметры печати, вес, цена в кредитах и рублях,
  ``billing``, ``charged``, ссылка на катушку, причина отказа.
- ``files`` — метаданные и результаты анализа; ``order_id = NULL`` означает
  staged-файл.
- ``order_events`` — аудит смены статусов и комментарии.
- ``printers`` — габариты, материалы, часы в день, активность.
- ``material_stock`` — остаток, производитель, цена за кг, температуры, сушка.
- ``spools`` — катушка, режим, статус, остаток граммов, начисленные кредиты.

Статусы заявки
--------------

.. code-block:: text

   new ──accept──► accepted ──start──► printing ──finish──► done
    │                 │                   │
    ├──cancel─────────┴──decline──────────┴──► rejected/cancelled

- ``new`` — заявка создана, ждёт проверки.
- ``accepted`` — печатник принял; для ``credits`` и ``spool`` именно здесь
  списывается стоимость работы.
- ``printing`` — печать.
- ``done`` — готово.
- ``rejected`` — отказ печатника или оператора; причина сохраняется в
  ``decline_reason`` и в событии.
- ``cancelled`` — отмена заказчиком до принятия.

Пользователь может отменить только ``new``. Печатник меняет статусы через
``/api/workshop/orders/{id}/…``; каждое изменение пишет ``order_event``.

Расчёт
------

1. ``files`` отдают объём каждой модели (мм³).
2. ``pricing.compute_quote``:
   - ``weight = Σ volume / 1000 × density × (shell + (1-shell) × infill) × qty``;
   - материал = вес × цена за кг / 1000;
   - машинное время = минуты / 60 × цена часа;
   - качество умножает сумму материала и времени;
   - постобработка — фиксированные рубли за штуку;
   - итог в рублях, затем ``ceil(рубли / курс кредита)``.
3. ``orders.service.build_quote`` добавляет:
   - проверку габаритов и материала по каждому принтеру;
   - предупреждения о незамкнутом меше, единицах, крупном заказе;
   - баланс кредитов;
   - выбор ``billing``: ``credits``, ``spool`` или ``manual``.

Расчёт всегда выполняется на сервере; клиентский ``quote`` — только
предпросмотр. При создании заявки цена пересчитывается заново.

Файловый конвейер
-----------------

.. code-block:: text

   UploadFile ──stream 1 MiB──► .part ──sha256──► rename
        │                                         │
        └─ size limit 200 MiB                     ▼
                                          volume/key
                                                 │
                                 thread: parse_mesh (STL/OBJ/3MF)
                                                 │
                                          files row (staged)

- До 200 МБ; анализ до 80 МБ (иначе ``parse_error`` и ручная оценка).
- 3MF: ZIP + XML, лимит распакованного размера 400 МБ, трансформации build
  item.
- Watertight считается по рёбрам, только до 120k треугольников.
- Отдача — ``FileResponse`` после проверки владельца, администратора или
  печатника.
- ZIP-архив заказа собирается на лету в памяти и содержит ``order.txt`` с
  параметрами печати.

Аутентификация
--------------

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Способ
     - Как проверяется
   * - demo
     - ``DEMO_MODE``, фиксированные email персон; роли выдаются персоне.
   * - Google
     - OAuth code → token → userinfo (``sub``, ``email_verified``).
   * - Telegram
     - HMAC-SHA256 по ``bot_token``, проверка ``auth_date``.

Cookie: ``URLSafeTimedSerializer`` с ``SECRET_KEY``, срок 30 дней,
``httponly``, ``SameSite=Lax``, ``Secure`` при ``https://`` в ``PUBLIC_URL``.

Bootstrap первого администратора: в пустой БД первый пользователь получает
``admin``. В демо-режиме это правило отключено, чтобы демо-студент не получал
права администратора.

RPC
---

``/api/rpc`` — небольшой JSON-RPC-слой для пакетных вызовов:

.. code-block:: json

   {"calls": [
     {"id": "m", "method": "materials.catalog", "params": {}},
     {"id": "s", "method": "orders.statuses", "params": {}}
   ]}

Методы регистрируются декоратором в контроллерах. Основной API — REST;
RPC оставлен для совместимости и справочных вызовов.

Frontend
--------

Карта:

.. code-block:: text

   src/
   ├── api/client.ts          типизированные вызовы, ошибки, XHR-прогресс
   ├── context/AuthContext    me / loading / loginDemo / logout / refresh
   ├── components/
   │   ├── layout             Sidebar, Header, AppLayout
   │   ├── model-viewer       Three.js STL/OBJ/3MF
   │   ├── file-dropzone      drag&drop
   │   └── ui                 badges, toast, spinner, иконки
   ├── pages/                 Landing, Login, NewOrder, Orders, OrderDetail,
   │                          Workshop, Modelers, Profile, Admin, NotFound
   ├── types/index.ts         контракты API
   ├── data/                  fallback-каталог, форматирование, fit принтеров
   └── styles/                variables.css + global.css

Глобального store нет: ``AuthContext`` хранит пользователя, страницы —
локальное состояние. Для MVP это меньше кода и предсказуемее, чем
Redux/Zustand.

Ограничения текущего этапа
--------------------------

- ``create_all`` и небольшие SQL-патчи вместо Alembic.
- Локальный диск вместо S3; нет дедупликации и превью-миниатюр.
- Нет уведомлений: статус виден при обновлении страницы.
- Приблизительная оценка времени печати; точный слайсинг — отдельный этап
  (:doc:`slicer`).
