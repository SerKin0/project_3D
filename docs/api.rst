API
===

Базовый префикс — ``/api``. Аутентификация — cookie-сессия; браузер отправляет
её автоматически. Swagger: ``/api/docs``. Ошибки приходят в виде
``{"detail": "..."}``; коды — обычные HTTP.

Авторизация
-----------

.. list-table::
   :header-rows: 1
   :widths: 34 12 54

   * - Метод
     - Доступ
     - Назначение
   * - ``GET /auth/config``
     - публично
     - демо-режим, OAuth, стартовые кредиты, курс.
   * - ``POST /auth/demo``
     - публично
     - демо-вход ``{"role": "student|staff|modeler|printer|admin"}``.
   * - ``GET /auth/google/start``
     - публично
     - редирект в Google.
   * - ``GET /auth/google/callback``
     - публично
     - обмен кода, cookie-сессия.
   * - ``POST /auth/telegram``
     - публично
     - проверка подписи Telegram, cookie-сессия.
   * - ``GET /auth/me``
     - вход
     - текущий пользователь, баланс, роли.
   * - ``POST /auth/logout``
     - вход
     - удалить cookie.

Пользователи и моделисты
------------------------

.. list-table::
   :header-rows: 1
   :widths: 34 12 54

   * - Метод
     - Доступ
     - Назначение
   * - ``GET /users/me``
     - вход
     - профиль, ``balance_credits``, ``balance_rub``, ``credit_rub_rate``,
       статистика.
   * - ``PATCH /users/me``
     - вход
     - имя, контакты, поля моделиста.
   * - ``GET /users/me/transactions``
     - вход
     - история кредитов.
   * - ``GET /modelers``
     - публично
     - активные моделисты с контактами.

Пример ``PATCH /users/me``:

.. code-block:: json

   {
     "full_name": "Демо-моделист",
     "contact_email": "modeler@demo.local",
     "contact_telegram": "demo_modeler",
     "modeler_bio": "CAD и Blender, печать прототипов.",
     "modeler_specialties": ["CAD", "Blender", "Реверс-инжиниринг"],
     "portfolio_url": "https://example.com/portfolio"
   }

Файлы
-----

.. list-table::
   :header-rows: 1
   :widths: 34 12 54

   * - Метод
     - Доступ
     - Назначение
   * - ``POST /files``
     - вход
     - multipart-загрузка ``file``; до 200 МБ; анализ меша.
   * - ``GET /files/staged``
     - вход
     - неприкреплённые файлы пользователя.
   * - ``GET /files/{id}``
     - владелец/админ
     - метаданные.
   * - ``GET /files/{id}/content``
     - владелец/админ/печатник
     - содержимое файла.
   * - ``DELETE /files/{id}``
     - владелец
     - удалить staged-файл.

Материалы и склад
-----------------

.. list-table::
   :header-rows: 1
   :widths: 38 16 46

   * - Метод
     - Доступ
     - Назначение
   * - ``GET /materials``
     - публично
     - каталог, остатки, производители, общая палитра ``palettes``.
   * - ``GET /workshop/materials``
     - печатник/админ
     - личная библиотека «тип + цвет» печатника.
   * - ``POST /workshop/materials``
     - печатник/админ
     - добавить цвет: ``{"material": "PLA", "color_code": "green"}``.
   * - ``DELETE /workshop/materials/{id}``
     - печатник/админ
     - убрать цвет из своей библиотеки.
   * - ``PATCH /admin/materials/{code}``
     - админ
     - остаток, цена, производитель, температуры, сушка.
   * - ``POST /admin/materials/{code}/stock``
     - админ
     - быстрая корректировка ``delta_g``.

Заявки
------

.. list-table::
   :header-rows: 1
   :widths: 40 14 46

   * - Метод
     - Доступ
     - Назначение
   * - ``POST /orders/quote``
     - вход
     - расчёт без создания; ``spool_id`` включает свою катушку.
   * - ``POST /orders``
     - вход
     - создать заявку.
   * - ``GET /orders?scope=mine|all|queue``
     - вход
     - список; ``all`` — админ, ``queue`` — печатник.
   * - ``GET /orders/{id}``
     - владелец/админ/печатник
     - детали, события, принтер, катушка.
   * - ``GET /orders/{id}/archive``
     - владелец/админ/печатник
     - ZIP с моделями и ``order.txt``.
   * - ``POST /orders/{id}/cancel``
     - владелец/сотрудник
     - отмена только ``new``.

Пример ``POST /orders/quote``:

.. code-block:: json

   {
     "file_ids": [1, 2],
     "material": "PLA",
     "color": "black",
     "quality": "standard",
     "infill_pct": 20,
     "quantity": 1,
     "postprocessing": [],
     "printer_id": null,
     "spool_id": null
   }

Ответ (сокращённо):

.. code-block:: json

   {
     "weight_g": 20.0,
     "price_rub": 43,
     "price_credits": 22,
     "credit_rub_rate": 2.0,
     "billing": "credits",
     "amount_due_credits": 22,
     "amount_due_rub": 44,
     "balance_credits": 100,
     "balance_rub": 200,
     "own_material": false,
     "warnings": [],
     "breakdown": [
       {"label": "Материал", "rub": 20.0, "credits": 10},
       {"label": "Печать и оборудование", "rub": 22.8, "credits": 12},
       {"label": "Качество печати", "rub": 0, "credits": 0},
       {"label": "Итого", "rub": 43, "credits": 22}
     ],
     "printer_fits": [
       {"id": 1, "fits": true, "material_ok": true, "reasons": []}
     ],
     "files_count": 2,
     "can_place": true
   }

Катушки
-------

.. list-table::
   :header-rows: 1
   :widths: 38 14 48

   * - Метод
     - Доступ
     - Назначение
   * - ``GET /spools``
     - вход
     - мои катушки.
   * - ``POST /spools``
     - вход
     - предложить катушку.
   * - ``DELETE /spools/{id}``
     - владелец
     - отменить непринятую катушку.
   * - ``GET /workshop/spools?status=offered``
     - печатник/админ
     - очередь катушек.
   * - ``POST /workshop/spools/{id}/accept``
     - печатник/админ
     - принять; для ``credits`` начислить кредиты и пополнить склад.
   * - ``POST /workshop/spools/{id}/decline``
     - печатник/админ
     - отклонить с причиной.

Пример ``POST /spools``:

.. code-block:: json

   {"material": "PLA", "weight_g": 1000, "mode": "credits", "note": "Bestfilament, чёрный"}

``mode``:

- ``credits`` — обмен на кредиты, пластик уходит на склад;
- ``print`` — оставить для своих заказов, граммы учитываются отдельно.

Мастерская
----------

.. list-table::
   :header-rows: 1
   :widths: 44 16 40

   * - Метод
     - Доступ
     - Назначение
   * - ``GET /workshop/orders?status=queue&q=...``
     - печатник/админ
     - очередь и поиск.
   * - ``GET /workshop/decline-reasons``
     - печатник/админ
     - справочник причин отказа.
   * - ``POST /workshop/orders/{id}/accept``
     - печатник/админ
     - ``{"printer_id": 1, "comment": "..."}``.
   * - ``POST /workshop/orders/{id}/start``
     - печатник/админ
     - ``accepted → printing``.
   * - ``POST /workshop/orders/{id}/finish``
     - печатник/админ
     - ``printing → done``, комментарий.
   * - ``POST /workshop/orders/{id}/decline``
     - печатник/админ
     - ``{"reason": "too_complex", "comment": "..."}``.
   * - ``POST /workshop/orders/{id}/comment``
     - печатник/админ
     - сообщение клиенту.

Пример отказа:

.. code-block:: json

   {"reason": "too_large", "comment": "300×300×300 мм не проходит ни на один стол"}

Коды причин: ``too_large``, ``too_complex``, ``material_missing``,
``queue_full``, ``equipment``, ``other``.

Админка
-------

.. list-table::
   :header-rows: 1
   :widths: 40 16 44

   * - Метод
     - Доступ
     - Назначение
   * - ``GET /admin/stats``
     - админ
     - сводка и последние заявки.
   * - ``GET /admin/orders``
     - админ
     - все заявки.
   * - ``PATCH /admin/orders/{id}``
     - админ
     - статус, принтер, цена, комментарий.
   * - ``GET /admin/users?q=...``
     - админ
     - пользователи, баланс, число заявок.
   * - ``PATCH /admin/users/{id}``
     - админ
     - ``{"roles": [...]}`` и/или ``{"is_active": false}``.
   * - ``POST /admin/users/{id}/credits``
     - админ
     - начислить/списать кредиты.

Пример смены ролей:

.. code-block:: json

   {"roles": ["student", "modeler", "staff"]}

RPC
---

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Метод
     - Назначение
   * - ``GET /rpc/methods``
     - список зарегистрированных методов.
   * - ``POST /rpc``
     - одиночный вызов или пакет ``calls``.

.. code-block:: json

   {
     "calls": [
       {"id": "m", "method": "materials.catalog", "params": {}},
       {"id": "s", "method": "orders.statuses", "params": {}}
     ]
   }

Ограничения API
---------------

- Нет версионирования: прототип, контракты могут меняться.
- Нет rate limit: рассчитан на внутреннюю сеть.
- Загрузка и скачивание файлов — через backend, без прямых ссылок на диск.
- ``create_all`` вместо миграций; при обновлении существующей БД ``init_db``
  добавляет новые колонки и заполняет JSON-поля.
