"""«Умная строка»: текст → поля заявки.

Работает без ИИ (эвристики по ключевым словам) и с ИИ, если задан
LLM_API_KEY. Это снижает число кликов: пользователь пишет одну фразу,
поля заполняются сами.
"""

import json
import re
from datetime import date, timedelta
from typing import Any

import httpx

from app.config import settings
from app.services import pricing


class AssistantError(Exception):
    pass


MATERIAL_WORDS: tuple[tuple[str, str], ...] = (
    ("petg", "PETG"),
    ("петг", "PETG"),
    ("pla", "PLA"),
    ("пла", "PLA"),
    ("abs", "ABS"),
    ("абс", "ABS"),
    ("tpu", "TPU"),
    ("гибк", "TPU"),
    ("резин", "TPU"),
    ("нейлон", "PA"),
    ("капрон", "PA"),
    ("полиамид", "PA"),
    ("смол", "RESIN"),
    ("фотополимер", "RESIN"),
    ("resin", "RESIN"),
)

COLOR_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"ч[её]рн(?!ов)", "black"),
    (r"бел", "white"),
    (r"сер", "gray"),
    (r"красн", "red"),
    (r"оранж", "orange"),
    (r"ж[её]лт", "yellow"),
    (r"зел[её]н", "green"),
    (r"син", "blue"),
    (r"фиолет", "purple"),
    (r"прозрач", "transparent"),
    (r"\bblack\b", "black"),
    (r"\bwhite\b", "white"),
    (r"\bgrey\b|\bgray\b", "gray"),
    (r"\bred\b", "red"),
    (r"\bblue\b", "blue"),
)

POSTPROCESSING_WORDS: tuple[tuple[str, str], ...] = (
    ("покрас", "painting"),
    ("цвет", "painting"),
    ("шлиф", "sanding"),
    ("скле", "gluing"),
    ("сборк", "gluing"),
    ("резьб", "threading"),
    ("закладн", "threading"),
    ("поддержк", "supports"),
    ("отрыв", "supports"),
)

SYSTEM_PROMPT = """Ты — помощник сайта 3D-печати университета. Пользователь одной фразой
описывает, что хочет напечатать. Заполни поля заявки.

Верни СТРОГО один JSON-объект без markdown и пояснений:
{
  "title": "короткое название до 80 символов",
  "comment": "что печатаем, важные размеры и пожелания",
  "material": "PLA|PETG|ABS|TPU|PA|RESIN",
  "color": "black|white|gray|red|orange|yellow|green|blue|purple|transparent",
  "quality": "draft|standard|fine",
  "infill_pct": 15,
  "quantity": 1,
  "postprocessing": ["supports|sanding|painting|gluing|threading"],
  "deadline": "YYYY-MM-DD или null",
  "notes": ["короткие замечания для пользователя"]
}

Правила:
- PLA — макеты и корпуса; PETG — прочность и влага; ABS — термостойкость;
  TPU — гибкость; PA — износостойкость; RESIN — только фотополимер, высокая детализация.
- Если пользователь не указал материал, выбери разумный по назначению детали.
- quality: draft — быстро/черновой, standard — обычно, fine — мелкие детали.
- infill_pct — 10 для декора, 15–20 обычно, 40+ для прочных деталей.
- Не выдумывай размеры и сроки, которых нет в тексте.
Отвечай на русском, значения полей — строго из списков."""


def _material_from_text(text: str) -> str | None:
    for token, code in MATERIAL_WORDS:
        if token.isascii():
            if re.search(rf"\b{re.escape(token)}\b", text):
                return code
        elif token in text:
            return code
    return None


def _color_from_text(text: str) -> str | None:
    for pattern, code in COLOR_PATTERNS:
        if re.search(pattern, text):
            return code
    return None


def _postprocessing_from_text(text: str) -> list[str]:
    found: list[str] = []
    for token, code in POSTPROCESSING_WORDS:
        if token in text and code not in found:
            found.append(code)
    return found


def _title_from_text(message: str) -> str:
    first_line = message.strip().split("\n")[0]
    sentence = re.split(r"[.!?]", first_line)[0].strip()
    sentence = re.sub(
        r"^(пожалуйста[,\s]*|нужно\s+|надо\s+|напечатайте\s+|напечатай\s+|напечатать\s+|сделайте\s+|сделай\s+|сделать\s+|изготовьте\s+|изготовь\s+)",
        "",
        sentence,
        flags=re.IGNORECASE,
    )
    return sentence[:80].strip().capitalize()


def heuristic(message: str) -> dict[str, Any]:
    text = message.lower()
    fields: dict[str, Any] = {}
    notes: list[str] = []

    material = _material_from_text(text)
    if material:
        fields["material"] = material
    elif "пластик" in text or "пластик" in text:
        fields["material"] = "PLA"

    color = _color_from_text(text)
    if color:
        fields["color"] = color

    quality = None
    if any(word in text for word in ("точн", "качествен", "мелк", "детал", "0.12", "0,12")):
        quality = "fine"
    elif any(word in text for word in ("быстр", "чернов", "0.28", "0,28")):
        quality = "draft"
    if quality:
        fields["quality"] = quality

    quantity_match = re.search(r"(\d{1,2})\s*(?:шт|штук|копи|экз)", text)
    if quantity_match:
        fields["quantity"] = max(1, min(50, int(quantity_match.group(1))))

    infill_match = re.search(r"(\d{1,3})\s*%", text)
    if infill_match:
        fields["infill_pct"] = max(5, min(100, int(infill_match.group(1))))
    elif "прочн" in text:
        fields["infill_pct"] = 40
    elif "декор" in text:
        fields["infill_pct"] = 10

    postprocessing = _postprocessing_from_text(text)
    if postprocessing:
        fields["postprocessing"] = postprocessing

    if "срочно" in text or "как можно быстрее" in text or "побыстрее" in text:
        fields["deadline"] = (date.today() + timedelta(days=3)).isoformat()
        notes.append("Срочность: дедлайн поставлен через 3 дня, проверьте.")
    elif "завтра" in text:
        fields["deadline"] = (date.today() + timedelta(days=1)).isoformat()
    elif "не срочно" in text or "неспешно" in text:
        notes.append("Без срочности — оператор поставит в общую очередь.")

    title = _title_from_text(message)
    if title:
        fields["title"] = title
    fields["comment"] = message.strip()[:2000]

    notes.append("Поля распознаны локально по ключевым словам — проверьте перед отправкой.")
    return {"fields": fields, "notes": notes}


def _normalize(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    fields: dict[str, Any] = {}
    notes: list[str] = []

    material = str(raw.get("material") or "").upper().strip()
    if material in pricing.MATERIALS:
        fields["material"] = material

    color = str(raw.get("color") or "").strip().lower()
    if not color:
        color = next(
            (item["code"] for item in pricing.COLORS if item["label"].lower() == str(raw.get("color") or "").lower()),
            "",
        )
    if color in {item["code"] for item in pricing.COLORS}:
        fields["color"] = color

    quality = str(raw.get("quality") or "").strip().lower()
    if quality in pricing.QUALITIES:
        fields["quality"] = quality

    infill = raw.get("infill_pct", raw.get("infill"))
    if isinstance(infill, (int, float)):
        fields["infill_pct"] = max(5, min(100, int(infill)))

    quantity = raw.get("quantity")
    if isinstance(quantity, (int, float)):
        fields["quantity"] = max(1, min(50, int(quantity)))

    postprocessing = raw.get("postprocessing")
    if isinstance(postprocessing, list):
        valid = [code for code in postprocessing if isinstance(code, str) and code in pricing.POSTPROCESSING]
        if valid:
            fields["postprocessing"] = list(dict.fromkeys(valid))

    deadline = raw.get("deadline")
    if isinstance(deadline, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", deadline):
        try:
            parsed = date.fromisoformat(deadline)
            if parsed >= date.today():
                fields["deadline"] = parsed.isoformat()
        except ValueError:
            pass

    title = str(raw.get("title") or "").strip()
    if title:
        fields["title"] = title[:120]
    comment = str(raw.get("comment") or "").strip()
    if comment:
        fields["comment"] = comment[:2000]

    llm_notes = raw.get("notes")
    if isinstance(llm_notes, list):
        notes.extend(str(note)[:300] for note in llm_notes[:5])
    return fields, notes


async def _ask_llm(message: str, file_names: list[str]) -> dict[str, Any]:
    payload = {
        "model": settings.llm_model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Файлы, уже загруженные пользователем: {', '.join(file_names) if file_names else 'нет'}\n"
                    f"Запрос: {message}"
                ),
            },
        ],
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    async with httpx.AsyncClient(timeout=40) as client:
        response = await client.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            json=payload,
            headers=headers,
        )
    if response.status_code != 200:
        raise AssistantError(f"LLM ответил {response.status_code}")
    content = response.json()["choices"][0]["message"]["content"]
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise AssistantError("LLM вернул не JSON")
    return json.loads(text[start : end + 1])


async def suggest(message: str, file_names: list[str] | None = None) -> dict[str, Any]:
    message = message.strip()
    if len(message) < 2:
        raise AssistantError("Опишите задачу хотя бы одним словом")

    base = heuristic(message)
    fields = dict(base["fields"])
    notes = list(base["notes"])
    source = "heuristic"

    if settings.llm_api_key:
        try:
            raw = await _ask_llm(message, file_names or [])
            llm_fields, llm_notes = _normalize(raw)
            fields.update(llm_fields)
            notes.extend(llm_notes)
            source = "llm"
        except Exception:  # noqa: BLE001
            notes.append("ИИ-сервис недоступен — поля распознаны локально.")

    # Не перетираем осмысленный комментарий пустым ответом модели.
    if not fields.get("comment"):
        fields["comment"] = message[:2000]
    if not fields.get("title"):
        fields["title"] = _title_from_text(message)

    return {"source": source, "fields": fields, "notes": list(dict.fromkeys(notes))}
