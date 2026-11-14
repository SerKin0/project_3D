OrcaSlicer и точный расчёт
==========================

Короткий ответ
--------------

Да, использовать слайсер типа OrcaSlicer **можно и полезно**, но не стоит
встраивать его в синхронный запрос создания заявки. Разумный вариант —
отдельный фоновый worker, который по запросу печатника (или после принятия
заявки) режет модель с профилями принтера и материала и возвращает точный вес,
время и расход пластика. Текущая оценка остаётся мгновенной и бесплатной,
а слайсер — уточняющим шагом.

Почему это вообще работает
--------------------------

OrcaSlicer — форк Bambu Studio, который, в свою очередь, вырос из
PrusaSlicer/Slic3r. У него есть headless-режим командной строки: загрузить
модель, применить JSON-профили принтера/процесса/филамента, порезать и
выгрузить результат. Официальная вики описывает флаги ``--slice``,
``--load-settings``, ``--load-filaments``, ``--export-3mf``,
``--export-statistics``, ``--outputdir``, ``--pipe`` и другие.

Базовый пример:

.. code-block:: bash

   orca-slicer model.3mf \
     --load-settings "process.json;printer.json" \
     --load-filaments "filament.json" \
     --arrange 1 \
     --slice 0 \
     --export-3mf output.gcode.3mf \
     --export-statistics \
     --outputdir /tmp/slice-123

Что это даёт проекту:

- **точный вес** филамента с поддержками и башней очистки;
- **точное время** печати для конкретного принтера и профиля;
- **расход по филаментам** (если несколько);
- проверку, что модель действительно помещается на стол с учётом
  расположения/поворота;
- единые параметры с тем, что печатник видит в OrcaSlicer.

Что уже есть в сервисе
----------------------

Сейчас расчёт детерминированный и приблизительный:

- объём меша × плотность × (стенка + заполнение);
- время = вес / пропускная способность × коэффициент качества + 5 минут;
- материал, машинное время и постобработка в рублях → кредиты.

Этого достаточно, чтобы показать цену до печати и не зависеть от тяжёлого
бинаря. Параметры материалов (производитель, сопло, стол, камера, сушка) уже
хранятся в карточке склада и совпадают с профилем филамента — см.
:doc:`materials`.

Архитектура интеграции
----------------------

.. code-block:: text

   browser
     │ POST /api/orders/{id}/slice  (печатник/админ)
     ▼
   FastAPI ── enqueue ──► очередь (arq/RQ/Celery)
                              │
                              ▼
                     slicer-worker (отдельный контейнер)
                     ├── orca-slicer (pinned version)
                     ├── profiles/ (printer, process, filament JSON)
                     ├── /tmp/job-<id>/ (изолированно)
                     └── парсинг статистики
                              │
                              ▼
                     slice_results (БД) + файл .gcode.3mf
                              │
                              ▼
                     заявка: точный вес/время/цена

Почему отдельный worker:

- OrcaSlicer — большой бинарь с GUI-зависимостями; ему не место в образе
  FastAPI;
- слайсинг может занимать десятки секунд и есть модели, которые «вешают»
  слайсер;
- нужен таймаут, лимит CPU/RAM и изоляция временных файлов;
- обновление слайсера не должно ломать API.

Профили
~~~~~~~

Для каждой пары «принтер × материал × качество» хранится набор JSON:

.. code-block:: text

   slicer_profiles/
   ├── printers/prusa_mk4.json
   ├── printers/ender3.json
   ├── processes/standard_0.2.json
   ├── processes/fine_0.12.json
   └── filaments/pla_bestfilament.json

Соответствие задаётся в админке или конфиге:

.. code-block:: yaml

   printers:
     prusa_mk4:
       orca_printer: printers/prusa_mk4.json
       processes:
         standard: processes/standard_0.2.json
         fine: processes/fine_0.12.json
   materials:
     PLA:
       orca_filament: filaments/pla_bestfilament.json

Версия профилей фиксируется вместе с результатом, чтобы цена не «прыгала» при
обновлении пресетов.

Результат
~~~~~~~~~

``--export-statistics`` пишет ``plate_N.statistics.json`` рядом с G-code (и
внутри 3MF): время печати, расход филамента, итоги по слоям и объектам. Если
версия OrcaSlicer не поддерживает флаг, статистику можно достать из G-code:
Orca/PrusaSlicer оставляют комментарии вида
``; total filament used [g] = …`` и
``; estimated printing time (normal mode) = …``. Парсер должен быть
устойчивым к версиям и падать в «ручную оценку», а не в 500.

Что хранить в БД:

.. code-block:: text

   slice_results
   ├── order_id
   ├── printer_profile, process_profile, filament_profile
   ├── slicer_version
   ├── weight_g
   ├── print_minutes
   ├── filament_used_g (json по слотам)
   ├── output_key (файл .gcode.3mf, если нужен печатнику)
   ├── status (ok | failed | timeout)
   ├── error
   └── created_at

После успешного слайсинга можно пересчитать ``price_credits`` и
``price_rub`` по тем же правилам, что и сейчас, и записать событие
«Уточнено слайсером». Важно: не менять цену молча — заказчик должен увидеть
уведомление/событие, а печатник подтвердить.

Эскиз вызова
------------

.. code-block:: python

   import asyncio
   import json
   import tempfile
   from pathlib import Path

   async def slice_model(model_path: Path, profiles: dict[str, Path], out_dir: Path) -> dict:
       cmd = [
           "orca-slicer",
           str(model_path),
           "--load-settings", f"{profiles['process']};{profiles['printer']}",
           "--load-filaments", str(profiles["filament"]),
           "--arrange", "1",
           "--slice", "0",
           "--export-3mf", str(out_dir / "output.gcode.3mf"),
           "--export-statistics",
           "--outputdir", str(out_dir),
           "--mstpp", "300",          # максимум 5 минут на пластину
           "--debug", "2",
       ]
       process = await asyncio.create_subprocess_exec(
           *cmd,
           stdout=asyncio.subprocess.PIPE,
           stderr=asyncio.subprocess.PIPE,
           cwd=out_dir,
       )
       try:
           stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=360)
       except asyncio.TimeoutError:
           process.kill()
           await process.wait()
           return {"status": "timeout", "error": "Слайсер не уложился в 6 минут"}
       if process.returncode != 0:
           return {"status": "failed", "error": stderr.decode(errors="replace")[-2000:]}

       stats = sorted(out_dir.glob("plate_*.statistics.json"))
       if not stats:
           return {"status": "failed", "error": "Нет statistics.json"}
       data = json.loads(stats[0].read_text(encoding="utf-8"))
       return {"status": "ok", "statistics": data}

Практические ограничения
------------------------

.. list-table::
   :header-rows: 1
   :widths: 26 74

   * - Ограничение
     - Что делать
   * - Размер образа
     - OrcaSlicer с зависимостями — сотни мегабайт. Держать отдельным
       контейнером, не в образе backend.
   * - GUI-зависимости
     - Официально CLI headless, но конкретная сборка/AppImage на Linux может
       требовать ``xvfb`` и системных библиотек. Проверить на целевом сервере.
   * - Долгий слайсинг
     - Таймаут, лимит CPU/RAM, очередь, отмена. Не запускать в request path.
   * - Недетерминированность
     - Один и тот же файл на разных версиях даёт разный вес/время. Фиксировать
       версию и профили, хранить ``slicer_version``.
   * - Лицензия
     - OrcaSlicer распространяется под AGPL-3.0. Запуск отдельного бинаря по
       CLI — это не «линковка», но при распространении образа/сервиса нужно
       соблюсти условия лицензии и предложить исходники. Это не юридическая
       консультация: перед публикацией согласуйте с вузом.
   * - Безопасность
     - STL/3MF — недоверенный ввод. Запускать слайсер от непривилегированного
       пользователя, без сети, с read-only профилями, в temp-каталоге, с
       лимитами и очисткой.
   * - Выход
     - ``--export-3mf`` даёт ``.gcode.3mf``, а не чистый ``.gcode``. Для
       печатника это нормально; если нужен G-code, распаковать
       ``Metadata/plate_N.gcode``.
   * - Windows-разработка
     - Проще всего держать worker на Linux (Docker). На Windows CLI тоже
       работает, но путь к бинарю и профили отличаются.

Альтернативы
------------

.. list-table::
   :header-rows: 1
   :widths: 22 38 40

   * - Вариант
     - Плюсы
     - Минусы
   * - **OrcaSlicer CLI**
     - Профили принтеров/филаментов, точный вес и время, знаком печатникам.
     - Тяжёлый, AGPL, профили надо поддерживать, headless-зависимости.
   * - **PrusaSlicer CLI**
     - Стабильный CLI, проще автоматизировать, G-code-комментарии с оценкой.
     - Профили Orca не подходят напрямую; меньше поддержки экзотических
       принтеров.
   * - **Bambu Studio CLI**
     - Тот же CLI, что Orca, лучше для Bambu-принтеров.
     - Ориентирован на Bambu, лицензия AGPL.
   * - **CuraEngine**
     - Лёгкий, есть CLI, хорош для FFF.
     - Свои профили, нет 3MF-проекта Orca, интеграция с Prusa/Orca не прямая.
   * - **Текущая эвристика**
     - Мгновенно, без зависимостей, бесплатно.
     - Приблизительно: не учитывает поддержки, расположение, толщину стенок.

Рекомендация для этого проекта
------------------------------

1. **Сейчас** оставить быстрый эвристический расчёт — он уже работает и не
   мешает оформлению.
2. **Следующий шаг** — кнопка «Уточнить слайсером» у печатника/админа на
   странице заявки. Асинхронная задача, результат — новое событие и
   обновлённые вес/время/цена после подтверждения.
3. **Позже** — автоматический слайсинг при принятии заявки и очередь заданий
   с прогрессом. Тогда же можно отдавать печатнику готовый ``.gcode.3mf``
   вместо только STL.

Такой порядок даёт пользу без риска: если worker упал или OrcaSlicer
обновился, заказ всё равно создаётся и считается по текущей формуле.

Источники
---------

- `OrcaSlicer CLI Mode <https://www.orcaslicer.com/wiki/cli/cli_mode.html>`_
- `OrcaSlicer CLI Actions <https://www.orcaslicer.com/wiki/cli/cli_actions.html>`_
- `OrcaSlicer CLI Misc <https://www.orcaslicer.com/wiki/cli/cli_misc.html>`_
- `PrusaSlicer command line <https://manpages.ubuntu.com/manpages/jammy/man1/prusa-slicer.1.html>`_
- `Bambu Studio CLI reference (Printago) <https://printago.io/blog/bambu-studio-cli-reference>`_
