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

# Материалы: физические свойства, цена за килограмм и параметры печати.
MATERIALS: dict[str, dict[str, Any]] = {
    "PLA": {
        "code": "PLA",
        "label": "PLA",
        "density": 1.24,
        "price_per_kg_rub": 1000.0,
        "throughput_g_h": 14.0,
        "vendor": "Bestfilament",
        "nozzle_temp_c": 210,
        "bed_temp_c": 60,
        "chamber_required": False,
        "drying": "не требует сушки",
        "stock_g": 2400,
        "description": "Универсальный материал для макетов и корпусов. Прост в печати, не любит нагрев.",
    },
    "PETG": {
        "code": "PETG",
        "label": "PETG",
        "density": 1.27,
        "price_per_kg_rub": 1100.0,
        "throughput_g_h": 12.0,
        "vendor": "Bestfilament",
        "nozzle_temp_c": 240,
        "bed_temp_c": 80,
        "chamber_required": False,
        "drying": "сушить при 65 °C, 4 ч",
        "stock_g": 1800,
        "description": "Прочнее PLA, не боится влаги и лёгкого нагрева. Для функциональных деталей.",
    },
    "ABS": {
        "code": "ABS",
        "label": "ABS",
        "density": 1.05,
        "price_per_kg_rub": 1200.0,
        "throughput_g_h": 10.0,
        "vendor": "FDplast",
        "nozzle_temp_c": 260,
        "bed_temp_c": 100,
        "chamber_required": True,
        "drying": "сушить при 70 °C, 4 ч",
        "stock_g": 600,
        "description": "Термостойкий, требует закрытой камеры и вентиляции.",
    },
    "TPU": {
        "code": "TPU",
        "label": "TPU",
        "density": 1.21,
        "price_per_kg_rub": 1700.0,
        "throughput_g_h": 8.0,
        "vendor": "Bestfilament",
        "nozzle_temp_c": 230,
        "bed_temp_c": 50,
        "chamber_required": False,
        "drying": "сушить при 50 °C, 6 ч",
        "stock_g": 400,
        "description": "Гибкий пластик для уплотнений и демпферов. Печатается медленно.",
    },
    "PA": {
        "code": "PA",
        "label": "PA (нейлон)",
        "density": 1.12,
        "price_per_kg_rub": 2000.0,
        "throughput_g_h": 10.0,
        "vendor": "FDplast",
        "nozzle_temp_c": 270,
        "bed_temp_c": 90,
        "chamber_required": True,
        "drying": "обязательная сушка при 70 °C, 8 ч",
        "stock_g": 250,
        "description": "Износостойкий нейлон для шестерён и петель. Гигроскопичен, нужна сушка.",
    },
    "RESIN": {
        "code": "RESIN",
        "label": "Смола",
        "density": 1.15,
        "price_per_kg_rub": 2800.0,
        "throughput_g_h": 18.0,
        "vendor": "Anycubic",
        "nozzle_temp_c": None,
        "bed_temp_c": None,
        "chamber_required": False,
        "drying": "не применимо",
        "stock_g": 500,
        "description": "Фотополимер: максимальная детализация. Только фотополимерный принтер.",
    },
}

COLORS: list[dict[str, str]] = [
    {"code": "black", "label": "Чёрный", "hex": "#262a31"},
    {"code": "white", "label": "Белый", "hex": "#f1f1ec"},
    {"code": "gray", "label": "Серый", "hex": "#8b929e"},
    {"code": "red", "label": "Красный", "hex": "#d64545"},
    {"code": "orange", "label": "Оранжевый", "hex": "#e8833a"},
    {"code": "yellow", "label": "Жёлтый", "hex": "#e9c46a"},
    {"code": "green", "label": "Зелёный", "hex": "#3f9d6e"},
    {"code": "blue", "label": "Синий", "hex": "#3f6fd6"},
    {"code": "purple", "label": "Фиолетовый", "hex": "#7c5cd6"},
    {"code": "transparent", "label": "Прозрачный", "hex": "#cfe8ef"},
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
        weight = round(sum(w * c for w, c in zip(unit_weights, counts)), 1)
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
