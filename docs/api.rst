API
===

Базовый префикс — ``/api``. Аутентификация — серверная cookie-сессия; браузер
отправляет её автоматически. Любой изменяющий запрос (``POST``, ``PATCH``,
``DELETE``) требует заголовок ``X-CSRF-Token`` со значением cookie
``print3d_csrf``. Swagger: ``/api/docs``. Ошибки приходят в виде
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
     - доступность регистрации, OAuth и минимальная длина пароля.
   * - ``POST /auth/register``
     - публично
     - регистрация ``{"email", "password", "full_name"}``; cookie-сессия.
   * - ``POST /auth/login``
     - публично
     - вход ``{"email", "password"}``; cookie-сессия.
   * - ``POST /auth/password``
     - вход
     - смена пароля; остальные сессии отзываются.
   * - ``GET /auth/google/start``
     - публично
     - редирект в Google; state привязан к cookie браузера.
   * - ``GET /auth/google/callback``
     - публично
     - обмен кода, проверка ``email_verified``, cookie-сессия.
   * - ``POST /auth/telegram``
     - публично
     - проверка подписи Telegram, cookie-сессия.
   * - ``GET /auth/me``
     - вход
     - ``{ user, stats }``.
   * - ``POST /auth/logout``
     - вход
     - отозвать сессию в БД и удалить cookie.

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
     - ``{ user, stats }``.
   * - ``PATCH /users/me``
     - вход
     - имя, контакты, поля моделиста.
   * - ``GET /modelers``
     - публично
     - активные моделисты с контактами.

Пример ``PATCH /users/me``:

.. code-block:: json

   {
     "full_name": "Иван Моделист",
     "contact_email": "modeler@example.com",
     "contact_telegram": "modeler_nngu",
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
     - multipart-загрузка ``file``; до 200 МБ; анализ меша, палитра 3MF.
   * - ``GET /files/staged``
     - вход
     - неприкреплённые файлы пользователя.
   * - ``GET /files/{id}``
     - владелец/админ
     - метаданные.
   * - ``GET /files/{id}/content``
     - владелец/админ/печатник
     - содержимое файла.
   * - ``GET /files/{id}/preview``
     - владелец/админ/печатник
     - PNG-превью 140×110 из стартовой позиции модели.
   * - ``POST /files/{id}/preview``
     - владелец
     - сохранить PNG-превью (рисует браузер при загрузке).
   * - ``DELETE /files/{id}``
     - владелец
     - удалить staged-файл.

У многоцветного 3MF ответ содержит ``multicolor: true`` и ``colors``:

.. code-block:: json

   [
     {
       "hex": "#d64545",
       "name": "Красный",
       "share": 0.5,
       "triangles": 12,
       "area_mm2": 600.0,
       "volume_mm3": 1000.0
     },
     {
       "hex": "#f1f1ec",
       "name": "Белый",
       "share": 0.5,
       "triangles": 12,
       "area_mm2": 600.0,
       "volume_mm3": 1000.0
     }
   ]

``share``: доля цвета в модели, ``name`` берётся из имени базового материала.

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
     - каталог, остатки и общая палитра ``palettes``.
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
     - остаток, цена, температуры, сушка.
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
     "spool_id": null,
     "color_map": [
       {"file_id": 1, "hex": "#d64545", "color": "red"},
       {"file_id": 1, "hex": "#f1f1ec", "color": "white"}
     ]
   }

Ответ (сокращённо):

.. code-block:: json

   {
     "weight_g": 20.0,
     "price_rub": 43,
     "material_rub": 20.0,
     "machine_rub": 22.8,
     "postprocessing_rub": 0,
     "billing": "manual",
     "own_material": false,
     "warnings": [],
     "breakdown": [
       {"label": "Материал", "rub": 20.0},
       {"label": "Печать и оборудование", "rub": 22.8},
       {"label": "Качество печати", "rub": 0},
       {"label": "Итого", "rub": 43}
     ],
     "printer_fits": [
       {"id": 1, "fits": true, "material_ok": true, "reasons": []}
     ],
     "files_count": 2,
     "can_place": true,
     "color_map": [
       {"file_id": 1, "hex": "#d64545", "color": "red"},
       {"file_id": 1, "hex": "#f1f1ec", "color": "white"}
     ],
     "multicolor": true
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
     - принять; для ``exchange`` зафиксировать стоимость к выплате и пополнить склад.
   * - ``POST /workshop/spools/{id}/decline``
     - печатник/админ
     - отклонить с причиной.

Пример ``POST /spools``:

.. code-block:: json

   {"material": "PLA", "weight_g": 1000, "mode": "exchange", "note": "чёрный"}

``mode``:

- ``exchange``: сдать мастерской, стоимость фиксируется к выплате напрямую,
  пластик уходит на склад;
- ``print``: оставить для своих заказов, граммы учитываются отдельно.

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
     - пользователи и число заявок.
   * - ``PATCH /admin/users/{id}``
     - админ
     - ``{"roles": [...]}`` и/или ``{"is_active": false}``.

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
