"""Каталог материалов и расчёт стоимости печати.

Экономика проекта:

* **кредит** — единственная внутренняя валюта; ``1 кредит = CREDIT_RUB_RATE ₽``;
* цена считается в рублях (материал + машинное время + постобработка),
  затем переводится в кредиты;
* пластик больше не является валютой: катушка — это товар/взнос материала,
  который конвертируется в кредиты по цене за килограмм.

Параметры материалов повторяют то, что печатник видит в профилях филамента
OrcaSlicer/PrusaSlicer: производитель, температура сопла и стола, камера,
сушка. Запас на складе хранится в БД (см. ``app.modules.materials``).
"""

import math
from typing import Any

from app.config import settings
from app.services.mesh import estimate_weight_g


def _material(
    code: str,
    label: str,
    *,
    group: str,
    group_label: str,
    grade: str,
    density: float,
    price_per_kg_rub: float,
    throughput_g_h: float,
    nozzle_temp_c: int | None,
    bed_temp_c: int | None,
    stock_g: int,
    description: str,
    speed_range: str,
    shrinkage: str,
    strength_pct: int,
    chamber_required: bool = False,
    drying: str = "не требует сушки",
    vendor: str = "Bestfilament",
) -> dict[str, Any]:
    return {
        "code": code,
        "label": label,
        "group": group,
        "group_label": group_label,
        "grade": grade,
        "density": density,
        "price_per_kg_rub": float(price_per_kg_rub),
        "throughput_g_h": float(throughput_g_h),
        "vendor": vendor,
        "nozzle_temp_c": nozzle_temp_c,
        "bed_temp_c": bed_temp_c,
        "chamber_required": chamber_required,
        "drying": drying,
        "stock_g": stock_g,
        "description": description,
        "speed_range": speed_range,
        "shrinkage": shrinkage,
        "strength_pct": strength_pct,
    }


# Материалы: физические свойства, цена за килограмм и параметры печати.
# Порядок словаря — порядок типов в интерфейсе: сначала семейство PLA,
# затем PETG, стирольные, нейлон, PC, гибкие, поддерживающие и инженерные.
MATERIALS: dict[str, dict[str, Any]] = {
    "PLA": _material(
        "PLA",
        "PLA",
        group="pla",
        group_label="PLA и композиты",
        grade="Стандартный",
        density=1.24,
        price_per_kg_rub=1000,
        throughput_g_h=14,
        nozzle_temp_c=210,
        bed_temp_c=60,
        stock_g=2400,
        description="Универсальный материал для макетов и корпусов. Прост в печати, не любит нагрев.",
        speed_range="40–100 мм/с",
        shrinkage="0.2–0.3%",
        strength_pct=50,
    ),
    "PLA_PLUS": _material(
        "PLA_PLUS",
        "PLA+ / Pro",
        group="pla",
        group_label="PLA и композиты",
        grade="Улучшенный PLA",
        density=1.24,
        price_per_kg_rub=1200,
        throughput_g_h=14,
        nozzle_temp_c=215,
        bed_temp_c=58,
        stock_g=1200,
        description="Прочнее обычного PLA, лучше переносит нагрузки и небольшие нагревы.",
        speed_range="40–90 мм/с",
        shrinkage="0.2–0.3%",
        strength_pct=80,
    ),
    "SILK_PLA": _material(
        "SILK_PLA",
        "Silk PLA",
        group="pla",
        group_label="PLA и композиты",
        grade="Шёлковый",
        density=1.24,
        price_per_kg_rub=1400,
        throughput_g_h=10,
        nozzle_temp_c=210,
        bed_temp_c=52,
        stock_g=700,
        description="Глянцевая поверхность без постобработки. Для декоративных моделей.",
        speed_range="30–80 мм/с",
        shrinkage="0.3–0.5%",
        strength_pct=50,
    ),
    "PLA_CF": _material(
        "PLA_CF",
        "PLA CF",
        group="pla",
        group_label="PLA и композиты",
        grade="Карбоновый",
        density=1.27,
        price_per_kg_rub=2200,
        throughput_g_h=8,
        nozzle_temp_c=215,
        bed_temp_c=58,
        stock_g=500,
        description="Углеродное волокно повышает жёсткость. Нужно закалённое сопло.",
        speed_range="30–70 мм/с",
        shrinkage="0.2%",
        strength_pct=80,
        drying="сушить при 55 °C, 4 ч",
        vendor="FDplast",
    ),
    "WOOD_PLA": _material(
        "WOOD_PLA",
        "Wood PLA",
        group="pla",
        group_label="PLA и композиты",
        grade="Деревянный",
        density=1.15,
        price_per_kg_rub=1500,
        throughput_g_h=10,
        nozzle_temp_c=205,
        bed_temp_c=52,
        stock_g=400,
        description="Древесное волокно в составе: текстура и запах дерева, хрупкие тонкие элементы.",
        speed_range="30–70 мм/с",
        shrinkage="0.3–0.4%",
        strength_pct=20,
        drying="сушить при 50 °C, 4 ч",
    ),
    "METAL_PLA": _material(
        "METAL_PLA",
        "Metal PLA",
        group="pla",
        group_label="PLA и композиты",
        grade="Металлический",
        density=1.75,
        price_per_kg_rub=2500,
        throughput_g_h=8,
        nozzle_temp_c=205,
        bed_temp_c=52,
        stock_g=300,
        description="Металлический пигмент даёт вес и вид металла. Тяжёлый и абразивный.",
        speed_range="20–60 мм/с",
        shrinkage="0.3–0.5%",
        strength_pct=50,
        drying="сушить при 50 °C, 4 ч",
        vendor="FDplast",
    ),
    "GLOW_PLA": _material(
        "GLOW_PLA",
        "Glow in Dark",
        group="pla",
        group_label="PLA и композиты",
        grade="Светящийся",
        density=1.25,
        price_per_kg_rub=1600,
        throughput_g_h=11,
        nozzle_temp_c=200,
        bed_temp_c=52,
        stock_g=300,
        description="Накапливает свет и светится в темноте. Для декора и указателей.",
        speed_range="30–70 мм/с",
        shrinkage="0.2–0.3%",
        strength_pct=50,
    ),
    "PETG": _material(
        "PETG",
        "PETG",
        group="petg",
        group_label="PETG",
        grade="Инженерный",
        density=1.27,
        price_per_kg_rub=1100,
        throughput_g_h=12,
        nozzle_temp_c=240,
        bed_temp_c=78,
        stock_g=1800,
        description="Прочнее PLA, не боится влаги и лёгкого нагрева. Для функциональных деталей.",
        speed_range="30–70 мм/с",
        shrinkage="0.5–0.6%",
        strength_pct=90,
        drying="сушить при 65 °C, 4 ч",
    ),
    "ABS": _material(
        "ABS",
        "ABS",
        group="styrene",
        group_label="ABS и ASA",
        grade="Инженерный",
        density=1.05,
        price_per_kg_rub=1200,
        throughput_g_h=10,
        nozzle_temp_c=250,
        bed_temp_c=100,
        stock_g=600,
        description="Термостойкий, требует закрытой камеры и вентиляции.",
        speed_range="30–80 мм/с",
        shrinkage="0.7–0.8%",
        strength_pct=80,
        chamber_required=True,
        drying="сушить при 70 °C, 4 ч",
        vendor="FDplast",
    ),
    "ABS_PLUS": _material(
        "ABS_PLUS",
        "ABS+",
        group="styrene",
        group_label="ABS и ASA",
        grade="Улучшенный ABS",
        density=1.04,
        price_per_kg_rub=1300,
        throughput_g_h=11,
        nozzle_temp_c=240,
        bed_temp_c=90,
        stock_g=500,
        description="Меньше расслаивается и пахнет, чем классический ABS. Всё ещё нужна камера.",
        speed_range="40–80 мм/с",
        shrinkage="0.5–0.6%",
        strength_pct=80,
        chamber_required=True,
        drying="сушить при 70 °C, 4 ч",
        vendor="FDplast",
    ),
    "ASA": _material(
        "ASA",
        "ASA",
        group="styrene",
        group_label="ABS и ASA",
        grade="Инженерный",
        density=1.07,
        price_per_kg_rub=1600,
        throughput_g_h=10,
        nozzle_temp_c=250,
        bed_temp_c=98,
        stock_g=400,
        description="Стойкий к ультрафиолету аналог ABS для улицы и эксплуатации.",
        speed_range="30–70 мм/с",
        shrinkage="0.6–0.7%",
        strength_pct=80,
        chamber_required=True,
        drying="сушить при 70 °C, 4 ч",
    ),
    "PA": _material(
        "PA",
        "Nylon (PA)",
        group="nylon",
        group_label="Нейлон",
        grade="Инженерный",
        density=1.12,
        price_per_kg_rub=2000,
        throughput_g_h=9,
        nozzle_temp_c=265,
        bed_temp_c=80,
        stock_g=250,
        description="Износостойкий нейлон для шестерён и петель. Гигроскопичен, нужна сушка.",
        speed_range="30–60 мм/с",
        shrinkage="1.0–1.5%",
        strength_pct=100,
        chamber_required=True,
        drying="обязательная сушка при 70 °C, 8 ч",
        vendor="FDplast",
    ),
    "PC": _material(
        "PC",
        "PC (Polycarbonate)",
        group="pc",
        group_label="Поликарбонат",
        grade="Инженерный",
        density=1.2,
        price_per_kg_rub=2300,
        throughput_g_h=7,
        nozzle_temp_c=275,
        bed_temp_c=110,
        stock_g=300,
        description="Очень прочный и термостойкий. Нужны высокие температуры и закрытая камера.",
        speed_range="20–60 мм/с",
        shrinkage="0.8–1.0%",
        strength_pct=100,
        chamber_required=True,
        drying="сушить при 80 °C, 6 ч",
    ),
    "TPU": _material(
        "TPU",
        "TPU (95A)",
        group="flex",
        group_label="Гибкие пластики",
        grade="Гибкий",
        density=1.21,
        price_per_kg_rub=1700,
        throughput_g_h=6,
        nozzle_temp_c=220,
        bed_temp_c=50,
        stock_g=400,
        description="Гибкий пластик для уплотнений и демпферов. Печатается медленно.",
        speed_range="15–40 мм/с",
        shrinkage="0.1–0.2%",
        strength_pct=65,
        drying="сушить при 50 °C, 6 ч",
    ),
    "TPE": _material(
        "TPE",
        "TPE",
        group="flex",
        group_label="Гибкие пластики",
        grade="Гибкий",
        density=1.15,
        price_per_kg_rub=1900,
        throughput_g_h=5,
        nozzle_temp_c=230,
        bed_temp_c=50,
        stock_g=300,
        description="Мягкий и эластичный материал. Требует прямого экструдера и низких скоростей.",
        speed_range="10–30 мм/с",
        shrinkage="0.2–0.3%",
        strength_pct=65,
        drying="сушить при 50 °C, 6 ч",
    ),
    "PVA": _material(
        "PVA",
        "PVA",
        group="support",
        group_label="Поддерживающие",
        grade="Поддерживающий",
        density=1.23,
        price_per_kg_rub=2500,
        throughput_g_h=8,
        nozzle_temp_c=192,
        bed_temp_c=52,
        stock_g=300,
        description="Растворяется в воде. Для поддержек и сложных нависаний.",
        speed_range="20–50 мм/с",
        shrinkage="0.3–0.4%",
        strength_pct=20,
        drying="сушить при 45 °C, 8 ч",
    ),
    "HIPS": _material(
        "HIPS",
        "HIPS",
        group="support",
        group_label="Поддерживающие",
        grade="Поддерживающий",
        density=1.04,
        price_per_kg_rub=1500,
        throughput_g_h=11,
        nozzle_temp_c=240,
        bed_temp_c=90,
        stock_g=300,
        description="Растворяется в лимонене, легко отделяется от ABS. Нужна закрытая камера.",
        speed_range="30–70 мм/с",
        shrinkage="0.5–0.6%",
        strength_pct=50,
        chamber_required=True,
        drying="сушить при 65 °C, 4 ч",
        vendor="FDplast",
    ),
    "PET": _material(
        "PET",
        "PET",
        group="engineering",
        group_label="Инженерные",
        grade="Инженерный",
        density=1.38,
        price_per_kg_rub=1400,
        throughput_g_h=10,
        nozzle_temp_c=230,
        bed_temp_c=70,
        stock_g=400,
        description="Прочный и пищевой PET без гликоля. Менее прозрачен, чем PETG.",
        speed_range="30–70 мм/с",
        shrinkage="0.4–0.5%",
        strength_pct=65,
        drying="сушить при 65 °C, 4 ч",
    ),
    "PP": _material(
        "PP",
        "PP (Polypropylene)",
        group="engineering",
        group_label="Инженерные",
        grade="Инженерный",
        density=0.9,
        price_per_kg_rub=1800,
        throughput_g_h=8,
        nozzle_temp_c=235,
        bed_temp_c=85,
        stock_g=300,
        description="Химически стойкий и лёгкий. Сильно усаживается, нужна закрытая камера.",
        speed_range="20–60 мм/с",
        shrinkage="1.0–1.5%",
        strength_pct=65,
        chamber_required=True,
        drying="сушить при 70 °C, 4 ч",
    ),
    "PEEK": _material(
        "PEEK",
        "PEEK",
        group="hightemp",
        group_label="Высокотемпературные",
        grade="Высокотемпературный",
        density=1.3,
        price_per_kg_rub=6000,
        throughput_g_h=5,
        nozzle_temp_c=380,
        bed_temp_c=135,
        stock_g=100,
        description="Медицинский и аэрокосмический пластик. Нужен принтер с камерой 120 °C+.",
        speed_range="20–50 мм/с",
        shrinkage="1.0–1.2%",
        strength_pct=100,
        chamber_required=True,
        drying="сушить при 120 °C, 6 ч",
        vendor="FDplast",
    ),
    "RESIN": _material(
        "RESIN",
        "Смола",
        group="resin",
        group_label="Фотополимеры",
        grade="Фотополимер",
        density=1.15,
        price_per_kg_rub=2800,
        throughput_g_h=18,
        nozzle_temp_c=None,
        bed_temp_c=None,
        stock_g=500,
        description="Фотополимер: максимальная детализация. Только фотополимерный принтер.",
        speed_range="—",
        shrinkage="0.2–0.5%",
        strength_pct=60,
        drying="не применимо",
        vendor="Anycubic",
    ),
}

COLORS: list[dict[str, str]] = [
    {"code": "black", "label": "Чёрный", "hex": "#262a31"},
    {"code": "white", "label": "Белый", "hex": "#f1f1ec"},
    {"code": "gray", "label": "Серый", "hex": "#8b929e"},
    {"code": "silver", "label": "Серебристый", "hex": "#b8bdc7"},
    {"code": "red", "label": "Красный", "hex": "#d64545"},
    {"code": "orange", "label": "Оранжевый", "hex": "#e8833a"},
    {"code": "yellow", "label": "Жёлтый", "hex": "#e9c46a"},
    {"code": "gold", "label": "Золотой", "hex": "#c9a227"},
    {"code": "green", "label": "Зелёный", "hex": "#3f9d6e"},
    {"code": "lime", "label": "Лаймовый", "hex": "#8bc34a"},
    {"code": "dark_green", "label": "Тёмно-зелёный", "hex": "#1f5c45"},
    {"code": "blue", "label": "Синий", "hex": "#3f6fd6"},
    {"code": "light_blue", "label": "Голубой", "hex": "#62b6e8"},
    {"code": "navy", "label": "Тёмно-синий", "hex": "#263b6b"},
    {"code": "purple", "label": "Фиолетовый", "hex": "#7c5cd6"},
    {"code": "pink", "label": "Розовый", "hex": "#e072a8"},
    {"code": "brown", "label": "Коричневый", "hex": "#7b5238"},
    {"code": "beige", "label": "Бежевый", "hex": "#d8c3a5"},
    {"code": "transparent", "label": "Прозрачный", "hex": "#cfe8ef"},
    {"code": "glow", "label": "Светящийся", "hex": "#b7f171"},
]

QUALITIES: dict[str, dict[str, Any]] = {
    "draft": {
        "code": "draft",
        "label": "Черновой",
        "layer_mm": 0.28,
        "price_mult": 0.85,
        "time_mult": 0.8,
        "description": "0.28 мм · быстрее и дешевле, видны слои",
    },
    "standard": {
        "code": "standard",
        "label": "Стандарт",
        "layer_mm": 0.2,
        "price_mult": 1.0,
        "time_mult": 1.0,
        "description": "0.2 мм · оптимально для большинства задач",
    },
    "fine": {
        "code": "fine",
        "label": "Точный",
        "layer_mm": 0.12,
        "price_mult": 1.35,
        "time_mult": 1.6,
        "description": "0.12 мм · мелкие детали, дольше печать",
    },
}

POSTPROCESSING: dict[str, dict[str, Any]] = {
    "supports": {
        "code": "supports",
        "label": "Поддержки и отрыв",
        "price_rub": 0,
        "description": "Стандартная подготовка модели",
    },
    "sanding": {
        "code": "sanding",
        "label": "Шлифовка",
        "price_rub": 300,
        "description": "Убрать следы слоёв",
    },
    "painting": {
        "code": "painting",
        "label": "Покраска",
        "price_rub": 1500,
        "description": "Грунт + краска, +2–3 дня",
    },
    "gluing": {
        "code": "gluing",
        "label": "Склейка",
        "price_rub": 250,
        "description": "Сборка из нескольких частей",
    },
    "threading": {
        "code": "threading",
        "label": "Резьба / закладные",
        "price_rub": 600,
        "description": "Метрическая резьба или гайки",
    },
}

MIN_PRICE_CREDITS = 5


def credit_rub_rate() -> float:
    return max(0.01, float(settings.credit_rub_rate))


def rub_to_credits(rub: float) -> int:
    """Перевести рубли в кредиты (вверх, чтобы не работать в убыток)."""
    if rub <= 0:
        return 0
    return max(1, math.ceil(round(rub, 4) / credit_rub_rate()))


def credits_to_rub(credits: float) -> float:
    return round(float(credits) * credit_rub_rate(), 2)


def spool_value(weight_g: float, price_per_kg_rub: float) -> tuple[float, int]:
    """Стоимость катушки в рублях и кредитах (кг × цена за кг)."""
    grams = max(0.0, float(weight_g))
    rub = grams / 1000.0 * max(0.0, float(price_per_kg_rub))
    return round(rub, 2), rub_to_credits(rub)


def material_label(code: str) -> str:
    return str(MATERIALS.get(code, {}).get("label", code))


def color_label(code: str) -> str:
    for color in COLORS:
        if color["code"] == code:
            return color["label"]
    return code


def quality_label(code: str) -> str:
    return str(QUALITIES.get(code, {}).get("label", code))


def catalog(materials: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Справочник для формы заказа. ``materials`` — уже обогащённый складом список."""
    return {
        "materials": materials if materials is not None else list(MATERIALS.values()),
        "colors": COLORS,
        "qualities": list(QUALITIES.values()),
        "postprocessing": list(POSTPROCESSING.values()),
        "credit_rub_rate": credit_rub_rate(),
        "machine_hour_rub": float(settings.machine_hour_rub),
        "min_price_rub": float(settings.min_price_rub),
    }


def compute_quote(
    volumes_mm3: list[float | None],
    material_code: str,
    quality_code: str,
    infill_pct: int,
    quantity: int,
    postprocessing: list[str] | None = None,
    *,
    price_per_kg_rub: float | None = None,
    own_material: bool = False,
    quantities: list[int] | None = None,
) -> dict[str, Any]:
    """Расчёт веса, времени и цены.

    ``own_material=True`` — печать из катушки заказчика: стоимость материала
    не начисляется, остаются машинное время и постобработка.

    ``quantities`` — количество копий для каждого файла (параллельно
    ``volumes_mm3``). Если не задано, все модели печатаются ``quantity`` раз.
    """
    if material_code not in MATERIALS:
        raise ValueError("Неизвестный материал")
    if quality_code not in QUALITIES:
        raise ValueError("Неизвестное качество печати")

    material = MATERIALS[material_code]
    quality = QUALITIES[quality_code]
    infill = max(5, min(100, int(infill_pct)))
    quantity = max(1, min(50, int(quantity)))
    counts = [max(1, min(50, int(value))) for value in quantities] if quantities else []
    if not counts or len(counts) != len(volumes_mm3):
        counts = [quantity for _ in volumes_mm3]
    total_units = sum(counts) if counts else quantity
    unit_price_rub = float(
        price_per_kg_rub if price_per_kg_rub is not None else material["price_per_kg_rub"]
    )
    post_codes = [code for code in (postprocessing or []) if code in POSTPROCESSING]
    post_items = [POSTPROCESSING[code] for code in post_codes]

    warnings: list[str] = []
    weight: float | None = None

    if not volumes_mm3:
        warnings.append("Не прикреплено ни одного файла — вес и стоимость появятся после загрузки.")
    elif any(volume is None or volume <= 0 for volume in volumes_mm3):
        warnings.append("Не удалось определить объём части файлов — стоимость рассчитает оператор.")
    else:
        unit_weights = [
            estimate_weight_g(float(volume), float(material["density"]), infill)
            for volume in volumes_mm3
        ]
        weight = round(sum(w * c for w, c in zip(unit_weights, counts, strict=True)), 1)
        if weight <= 0:
            weight = None

    material_rub = 0.0
    machine_rub = 0.0
    quality_extra_rub = 0.0
    post_rub = float(sum(int(item["price_rub"]) for item in post_items) * total_units)
    price_rub = 0
    price_credits = 0
    print_minutes: int | None = None

    if weight:
        print_minutes = math.ceil(
            weight / float(material["throughput_g_h"]) * 60.0 * float(quality["time_mult"]) + 5
        )
        if not own_material:
            material_rub = weight * unit_price_rub / 1000.0
        machine_rub = print_minutes / 60.0 * float(settings.machine_hour_rub)
        subtotal = material_rub + machine_rub
        quality_extra_rub = subtotal * (float(quality["price_mult"]) - 1.0)
        raw_rub = subtotal + quality_extra_rub + post_rub
        price_rub = max(int(math.ceil(settings.min_price_rub)), math.ceil(raw_rub))
        price_credits = max(MIN_PRICE_CREDITS, rub_to_credits(price_rub))

    if infill < 10:
        warnings.append("Заполнение ниже 10% — деталь может быть хрупкой.")
    if weight and weight > 1500:
        warnings.append("Крупный заказ: согласуйте очередь с печатником.")
    if material_code == "RESIN":
        warnings.append("Смола печатается только на фотополимерном принтере — уточните доступность.")
    if material.get("chamber_required"):
        warnings.append(f"{material_label(material_code)} требует закрытой камеры — не каждый принтер подойдёт.")
    if own_material:
        warnings.append("Материал заказчика: стоимость пластика не начисляется, списываются работа и постобработка.")
    if "painting" in post_codes:
        warnings.append("Покраска добавляет 2–3 дня к сроку.")

    breakdown = []
    if weight:
        breakdown = [
            {
                "label": "Материал" if not own_material else "Материал заказчика",
                "rub": round(material_rub, 1),
                "credits": rub_to_credits(material_rub),
            },
            {
                "label": "Печать и оборудование",
                "rub": round(machine_rub, 1),
                "credits": rub_to_credits(machine_rub),
            },
            {
                "label": "Качество печати",
                "rub": round(quality_extra_rub, 1),
                "credits": rub_to_credits(quality_extra_rub),
            },
        ]
        if post_rub:
            breakdown.append(
                {
                    "label": "Постобработка",
                    "rub": post_rub,
                    "credits": rub_to_credits(post_rub),
                }
            )
        breakdown.append({"label": "Итого", "rub": price_rub, "credits": price_credits})

    return {
        "weight_g": weight,
        "price_credits": price_credits,
        "price_rub": price_rub,
        "material_rub": round(material_rub, 1),
        "machine_rub": round(machine_rub, 1),
        "postprocessing_rub": round(post_rub, 1),
        "credit_rub_rate": credit_rub_rate(),
        "print_minutes": print_minutes,
        "warnings": warnings,
        "breakdown": breakdown,
        "infill_pct": infill,
        "quantity": total_units,
        "quantities": counts,
        "material": material_code,
        "quality": quality_code,
        "postprocessing": post_codes,
        "own_material": own_material,
        "price_per_kg_rub": unit_price_rub,
    }


__all__ = [
    "COLORS",
    "MATERIALS",
    "MIN_PRICE_CREDITS",
    "POSTPROCESSING",
    "QUALITIES",
    "catalog",
    "color_label",
    "compute_quote",
    "credit_rub_rate",
    "credits_to_rub",
    "material_label",
    "quality_label",
    "rub_to_credits",
    "spool_value",
]
