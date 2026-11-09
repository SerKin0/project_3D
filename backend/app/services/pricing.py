"""Каталог материалов и расчёт стоимости печати во внутренних кредитах.

1 кредит ≈ 1 грамм PLA. Более сложные материалы стоят дороже за грамм,
поэтому одна «валюта» покрывает и пластик, и смолу:
цена = вес × коэффициент материала × коэффициент качества + постобработка.
"""

import math
from typing import Any

from app.config import settings
from app.services.mesh import SHELL_FRACTION, estimate_weight_g

MIN_PRICE_CREDITS = 5

MATERIALS: dict[str, dict[str, Any]] = {
    "PLA": {
        "code": "PLA",
        "label": "PLA",
        "density": 1.24,
        "price_per_g": 1.0,
        "quota": True,
        "throughput_g_h": 14.0,
        "description": "Универсальный материал для макетов и корпусов. Прост в печати, не любит нагрев.",
    },
    "PETG": {
        "code": "PETG",
        "label": "PETG",
        "density": 1.27,
        "price_per_g": 1.15,
        "quota": True,
        "throughput_g_h": 12.0,
        "description": "Прочнее PLA, не боится влаги и лёгкого нагрева. Для функциональных деталей.",
    },
    "ABS": {
        "code": "ABS",
        "label": "ABS",
        "density": 1.05,
        "price_per_g": 1.2,
        "quota": False,
        "throughput_g_h": 10.0,
        "description": "Термостойкий, требует закрытой камеры и вентиляции. Не входит в бесплатную подписку.",
    },
    "TPU": {
        "code": "TPU",
        "label": "TPU",
        "density": 1.21,
        "price_per_g": 1.7,
        "quota": False,
        "throughput_g_h": 8.0,
        "description": "Гибкий пластик для уплотнений и демпферов. Печатается медленно.",
    },
    "PA": {
        "code": "PA",
        "label": "PA (нейлон)",
        "density": 1.12,
        "price_per_g": 2.0,
        "quota": False,
        "throughput_g_h": 10.0,
        "description": "Износостойкий нейлон для шестерён и петель. Гигроскопичен, нужна сушка.",
    },
    "RESIN": {
        "code": "RESIN",
        "label": "Смола",
        "density": 1.15,
        "price_per_g": 2.8,
        "quota": False,
        "throughput_g_h": 18.0,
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
    "supports": {"code": "supports", "label": "Поддержки и отрыв", "price": 0, "description": "Стандартная подготовка модели"},
    "sanding": {"code": "sanding", "label": "Шлифовка", "price": 15, "description": "Убрать следы слоёв"},
    "painting": {"code": "painting", "label": "Покраска", "price": 50, "description": "Грунт + краска, +2–3 дня"},
    "gluing": {"code": "gluing", "label": "Склейка", "price": 10, "description": "Сборка из нескольких частей"},
    "threading": {"code": "threading", "label": "Резьба / закладные", "price": 25, "description": "Метрическая резьба или гайки"},
}

QUOTA_MATERIALS = tuple(code for code, material in MATERIALS.items() if material["quota"])


def catalog() -> dict[str, Any]:
    return {
        "materials": list(MATERIALS.values()),
        "colors": COLORS,
        "qualities": list(QUALITIES.values()),
        "postprocessing": list(POSTPROCESSING.values()),
        "quota_materials": list(QUOTA_MATERIALS),
        "staff_monthly_quota_g": settings.staff_monthly_quota_g,
        "shell_fraction": SHELL_FRACTION,
    }


def compute_quote(
    volumes_mm3: list[float | None],
    material_code: str,
    quality_code: str,
    infill_pct: int,
    quantity: int,
    postprocessing: list[str] | None = None,
) -> dict[str, Any]:
    if material_code not in MATERIALS:
        raise ValueError("Неизвестный материал")
    if quality_code not in QUALITIES:
        raise ValueError("Неизвестное качество печати")

    material = MATERIALS[material_code]
    quality = QUALITIES[quality_code]
    infill = max(5, min(100, int(infill_pct)))
    quantity = max(1, min(50, int(quantity)))
    post_codes = [code for code in (postprocessing or []) if code in POSTPROCESSING]
    post_items = [POSTPROCESSING[code] for code in post_codes]

    warnings: list[str] = []
    weight: float | None = None

    if not volumes_mm3:
        warnings.append("Не прикреплено ни одного файла — вес и стоимость появятся после загрузки.")
    elif any(volume is None or volume <= 0 for volume in volumes_mm3):
        warnings.append("Не удалось определить объём части файлов — стоимость рассчитает оператор.")
    else:
        per_unit = sum(
            estimate_weight_g(float(volume), float(material["density"]), infill) for volume in volumes_mm3 if volume
        )
        weight = round(per_unit * quantity, 1)
        if weight <= 0:
            weight = None

    base_cost = 0.0
    quality_extra = 0.0
    post_cost = sum(int(item["price"]) for item in post_items) * quantity
    price = 0

    if weight:
        base_cost = weight * float(material["price_per_g"])
        quality_extra = base_cost * (float(quality["price_mult"]) - 1.0)
        price = max(MIN_PRICE_CREDITS, math.ceil(base_cost + quality_extra + post_cost))

    print_minutes = None
    if weight:
        print_minutes = math.ceil(
            weight / float(material["throughput_g_h"]) * 60.0 * float(quality["time_mult"]) + 5
        )

    if infill < 10:
        warnings.append("Заполнение ниже 10% — деталь может быть хрупкой.")
    if weight and weight > 1500:
        warnings.append("Крупный заказ: согласуйте очередь с оператором.")
    if material_code == "RESIN":
        warnings.append("Смола печатается только на фотополимерном принтере — уточните доступность.")
    if material_code in {"ABS", "PA"}:
        warnings.append(f"{material_label(material_code)} не входит в бесплатную подписку.")
    if post_codes and "painting" in post_codes:
        warnings.append("Покраска добавляет 2–3 дня к сроку.")

    breakdown = [
        {"label": f"Материал {material['label']}", "credits": round(base_cost, 1)},
        {"label": "Качество печати", "credits": round(quality_extra, 1)},
    ]
    if post_cost:
        breakdown.append({"label": "Постобработка", "credits": post_cost})
    breakdown.append({"label": "Итого", "credits": price})

    return {
        "weight_g": weight,
        "price_credits": price,
        "print_minutes": print_minutes,
        "warnings": warnings,
        "breakdown": breakdown if weight else [],
        "infill_pct": infill,
        "quantity": quantity,
        "material": material_code,
        "quality": quality_code,
        "postprocessing": post_codes,
    }


def material_label(code: str) -> str:
    return str(MATERIALS.get(code, {}).get("label", code))


def color_label(code: str) -> str:
    for color in COLORS:
        if color["code"] == code:
            return color["label"]
    return code


def quality_label(code: str) -> str:
    return str(QUALITIES.get(code, {}).get("label", code))
