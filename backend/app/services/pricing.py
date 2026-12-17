"""Каталог материалов и расчёт стоимости печати.

Экономика проекта:

* **рубль** — единственная внутренняя валюта;
* цена складывается из материала, машинного времени и постобработки;
* пластик — товар, а не валюта: катушку можно передать мастерской, а её
  стоимость мастерская выплачивает заказчику напрямую.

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
        speed_range="нет данных",
        shrinkage="0.2–0.5%",
        strength_pct=60,
        drying="не применимо",
    ),
}

COLORS: list[dict[str, str]] = [
    {"code": "black", "label": "Чёрный", "hex": "#262a31"},
    {"code": "white", "label": "Белый", "hex": "#f1f1ec"},
    {"code": "gray", "label": "Серый", "hex": "#8b929e"},
    {"code": "silver", "label": "Серебристый", "hex": "#b8bdc7"},
    {"code": "bronze", "label": "Бронзовый", "hex": "#847d48"},
    {"code": "red", "label": "Красный", "hex": "#d64545"},
    {"code": "orange", "label": "Оранжевый", "hex": "#e8833a"},
    {"code": "yellow", "label": "Жёлтый", "hex": "#e9c46a"},
    {"code": "gold", "label": "Золотой", "hex": "#c9a227"},
    {"code": "green", "label": "Зелёный", "hex": "#3f9d6e"},
    {"code": "bright_green", "label": "Яркий зелёный", "hex": "#16c344"},
    {"code": "lime", "label": "Лаймовый", "hex": "#8bc34a"},
    {"code": "dark_green", "label": "Тёмно-зелёный", "hex": "#1f5c45"},
    {"code": "blue", "label": "Синий", "hex": "#3f6fd6"},
    {"code": "light_blue", "label": "Голубой", "hex": "#62b6e8"},
    {"code": "cyan", "label": "Ярко-голубой", "hex": "#0086d6"},
    {"code": "navy", "label": "Тёмно-синий", "hex": "#263b6b"},
    {"code": "blue_gray", "label": "Серо-голубой", "hex": "#5b6579"},
    {"code": "purple", "label": "Фиолетовый", "hex": "#7c5cd6"},
    {"code": "pink", "label": "Розовый", "hex": "#e072a8"},
    {"code": "magenta", "label": "Пурпурный", "hex": "#ec008c"},
    {"code": "brown", "label": "Коричневый", "hex": "#7b5238"},
    {"code": "beige", "label": "Бежевый", "hex": "#d8c3a5"},
    {"code": "beige_light", "label": "Бежевый светлый", "hex": "#e8d5b7"},
    {"code": "beige_dark", "label": "Бежевый тёмный", "hex": "#b08968"},
    {"code": "white_transparent", "label": "Белый прозрачный", "hex": "#e6f2f5"},
    {"code": "transparent", "label": "Прозрачный", "hex": "#cfe8ef"},
    {"code": "glow", "label": "Светящийся", "hex": "#b7f171"},
]

# Филаменты, доступные для заказа: тип пластика -> цвета.
AVAILABLE_PALETTE: dict[str, list[str]] = {
    "PLA": ["black", "white", "beige_light", "beige_dark"],
    "PETG": ["black", "white", "white_transparent"],
    "ASA": ["black"],
    "TPU": ["black"],
}

COLOR_BY_CODE: dict[str, dict[str, str]] = {color["code"]: color for color in COLORS}


def available_colors(material: str) -> list[dict[str, str]]:
    return [
        dict(COLOR_BY_CODE[code])
        for code in AVAILABLE_PALETTE.get(material, [])
        if code in COLOR_BY_CODE
    ]


def color_available(material: str, color_code: str) -> bool:
    return color_code in AVAILABLE_PALETTE.get(material, [])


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

def spool_value(weight_g: float, price_per_kg_rub: float) -> float:
    """Стоимость катушки в рублях (кг × цена за кг)."""
    grams = max(0.0, float(weight_g))
    rub = grams / 1000.0 * max(0.0, float(price_per_kg_rub))
    return round(rub, 2)


def material_label(code: str) -> str:
    return str(MATERIALS.get(code, {}).get("label", code))


def color_label(code: str) -> str:
    for color in COLORS:
        if color["code"] == code:
            return color["label"]
    return code


def quality_label(code: str) -> str:
    return str(QUALITIES.get(code, {}).get("label", code))


def derive_printer_materials(
    technology: str,
    max_nozzle_temp_c: int | None,
    enclosed: bool = False,
    chamber_heater: bool = False,
) -> list[str]:
    """Подобрать материалы для принтера по его технологии и параметрам."""
    tech = (technology or "FDM").strip().upper()
    if tech in {"FDM", "FFF"}:
        result: list[str] = []
        for code, material in MATERIALS.items():
            if code == "RESIN" or material.get("nozzle_temp_c") is None:
                continue
            if material.get("chamber_required") and not (enclosed or chamber_heater):
                continue
            if (
                max_nozzle_temp_c is not None
                and float(material["nozzle_temp_c"]) > float(max_nozzle_temp_c)
            ):
                continue
            result.append(code)
        return result
    if tech in {"SLA", "DLP", "LCD", "POLYJET"}:
        return ["RESIN"] if "RESIN" in MATERIALS else []
    if tech in {"SLS", "MJF"}:
        return [code for code in ("PA", "TPU", "PC") if code in MATERIALS]
    # SLM (металл) и LOM (листовые материалы) в текущем каталоге не представлены.
    return []


def catalog(materials: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Справочник для формы заказа. ``materials``: уже обогащённый складом список."""
    return {
        "materials": materials if materials is not None else list(MATERIALS.values()),
        "colors": COLORS,
        "qualities": list(QUALITIES.values()),
        "postprocessing": list(POSTPROCESSING.values()),
        "machine_hour_rub": float(settings.machine_hour_rub),
        "min_price_rub": float(settings.min_price_rub),
    }


def compute_quote(
    items: list[dict[str, Any]],
    quality_code: str,
    infill_pct: int,
    postprocessing: list[str] | None = None,
    *,
    own_material: bool = False,
    price_per_kg: dict[str, float] | None = None,
    machine_hour_rub: float | None = None,
) -> dict[str, Any]:
    """Расчёт по каждой модели отдельно.

    ``items``: ``{"volume_mm3", "material", "quantity"}``; материал, объём,
    а также качество, заполнение и постобработка могут быть своими у каждой
    модели (поля ``quality``, ``infill_pct``, ``postprocessing``).
    """
    if quality_code not in QUALITIES:
        raise ValueError("Неизвестное качество печати")
    prices = price_per_kg or {}
    hour_rate = (
        float(machine_hour_rub)
        if machine_hour_rub is not None
        else float(settings.machine_hour_rub)
    )
    default_infill = max(5, min(100, int(infill_pct)))
    default_post_codes = [code for code in (postprocessing or []) if code in POSTPROCESSING]

    counts = [max(1, min(50, int(item["quantity"]))) for item in items]
    total_units = sum(counts) if counts else 1

    configs: list[tuple[dict[str, Any], int, list[str]]] = []
    for item in items:
        if item["material"] not in MATERIALS:
            raise ValueError("Неизвестный материал")
        item_quality_code = str(item.get("quality") or quality_code)
        if item_quality_code not in QUALITIES:
            raise ValueError("Неизвестное качество печати")
        raw_infill = item.get("infill_pct")
        item_infill = (
            max(5, min(100, int(raw_infill)))
            if raw_infill is not None
            else default_infill
        )
        if item.get("postprocessing") is None:
            raw_post = default_post_codes
        else:
            raw_post = item.get("postprocessing") or []
        item_post_codes = [code for code in raw_post if code in POSTPROCESSING]
        configs.append((QUALITIES[item_quality_code], item_infill, item_post_codes))

    warnings: list[str] = []
    weights: list[float | None] = []
    for item, quantity, (_, item_infill, _) in zip(items, counts, configs):
        volume = item["volume_mm3"]
        if volume is None or float(volume) <= 0:
            weights.append(None)
        else:
            material = MATERIALS[item["material"]]
            weights.append(
                estimate_weight_g(float(volume), float(material["density"]), item_infill)
                * quantity
            )

    weight: float | None = None
    if not items:
        warnings.append("Не прикреплено ни одного файла: вес и стоимость появятся после загрузки.")
    elif any(value is None for value in weights):
        warnings.append("Не удалось определить объём части файлов: стоимость рассчитает оператор.")
    else:
        weight = round(sum(float(value) for value in weights if value is not None), 1)
        if weight <= 0:
            weight = None

    material_rub = 0.0
    machine_rub = 0.0
    quality_extra_rub = 0.0
    post_rub = 0.0
    print_minutes: int | None = None
    item_costs: list[dict[str, Any]] = []

    if weight:
        machine_minutes = 0.0
        for item, item_weight, quantity, (quality, _, item_post_codes) in zip(
            items, weights, counts, configs
        ):
            if item_weight is None:
                item_costs.append({"weight_g": None, "price_rub": 0})
                continue
            material = MATERIALS[item["material"]]
            unit_price = float(prices.get(item["material"], material["price_per_kg_rub"]))
            item_material_rub = 0.0 if own_material else item_weight * unit_price / 1000.0
            item_machine_minutes = (
                item_weight / float(material["throughput_g_h"]) * 60.0
                * float(quality["time_mult"])
            )
            item_machine_rub = item_machine_minutes / 60.0 * hour_rate
            item_quality_rub = (item_material_rub + item_machine_rub) * (
                float(quality["price_mult"]) - 1.0
            )
            item_post_rub = (
                float(
                    sum(
                        int(POSTPROCESSING[code]["price_rub"])
                        for code in item_post_codes
                    )
                )
                * quantity
            )
            raw = (
                item_material_rub
                + item_machine_rub
                + item_quality_rub
                + item_post_rub
            )

            material_rub += item_material_rub
            machine_minutes += item_machine_minutes
            quality_extra_rub += item_quality_rub
            post_rub += item_post_rub
            item_costs.append(
                {
                    "weight_g": round(float(item_weight), 1),
                    "price_rub": int(math.ceil(raw)) if raw > 0 else 0,
                }
            )
        print_minutes = math.ceil(machine_minutes + 5)
        machine_rub = print_minutes / 60.0 * hour_rate
        raw_rub = material_rub + machine_rub + quality_extra_rub + post_rub
        price_rub = max(int(math.ceil(settings.min_price_rub)), math.ceil(raw_rub))
        # Минимальная цена заказа целиком: разницу кладём в самую дорогую модель.
        assigned = sum(item["price_rub"] for item in item_costs)
        if price_rub != assigned and item_costs:
            heaviest = max(
                range(len(item_costs)),
                key=lambda index: item_costs[index]["price_rub"],
            )
            item_costs[heaviest]["price_rub"] = max(
                0, item_costs[heaviest]["price_rub"] + price_rub - assigned
            )
    else:
        price_rub = 0
        item_costs = [{"weight_g": None, "price_rub": 0} for _ in items]

    if any(item_infill < 10 for _, item_infill, _ in configs):
        warnings.append("Заполнение ниже 10%: деталь может быть хрупкой.")
    if weight and weight > 1500:
        warnings.append("Крупный заказ: согласуйте очередь с печатником.")
    chamber_materials = {
        item["material"] for item in items if MATERIALS[item["material"]].get("chamber_required")
    }
    for material_code in sorted(chamber_materials):
        warnings.append(
            f"{material_label(material_code)} требует закрытой камеры. Не каждый принтер подойдёт."
        )
    if own_material:
        warnings.append(
            "Материал заказчика: стоимость пластика не начисляется, списываются работа и постобработка."
        )
    if any("painting" in post_codes for _, _, post_codes in configs):
        warnings.append("Покраска добавляет 2–3 дня к сроку.")

    breakdown: list[dict[str, Any]] = []
    if weight:
        breakdown = [
            {
                "label": "Материал" if not own_material else "Материал заказчика",
                "rub": round(material_rub, 1),
            },
            {"label": "Печать и оборудование", "rub": round(machine_rub, 1)},
            {"label": "Качество печати", "rub": round(quality_extra_rub, 1)},
        ]
        if post_rub:
            breakdown.append({"label": "Постобработка", "rub": round(post_rub, 1)})
        breakdown.append({"label": "Итого", "rub": price_rub})

    return {
        "weight_g": weight,
        "price_rub": price_rub,
        "material_rub": round(material_rub, 1),
        "machine_rub": round(machine_rub, 1),
        "postprocessing_rub": round(post_rub, 1),
        "print_minutes": print_minutes,
        "warnings": warnings,
        "breakdown": breakdown,
        "infill_pct": default_infill,
        "quantity": total_units,
        "quantities": counts,
        "postprocessing": default_post_codes,
        "own_material": own_material,
        "items": item_costs,
    }

__all__ = [
    "AVAILABLE_PALETTE",
    "COLORS",
    "MATERIALS",
    "POSTPROCESSING",
    "QUALITIES",
    "available_colors",
    "catalog",
    "color_available",
    "color_label",
    "compute_quote",
    "derive_printer_materials",
    "material_label",
    "quality_label",
    "spool_value",
]
