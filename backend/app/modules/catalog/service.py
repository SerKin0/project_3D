"""Импорт моделей по ссылке с Printables / Thingiverse / MakerWorld и др.

Честное ограничение MVP: крупные площадки часто отдают файлы только
после авторизации. Мы умеем вытащить название, превью и прямые ссылки,
если они есть в HTML; иначе предлагаем скачать файл вручную.
"""

import asyncio
import ipaddress
import json
import re
import socket
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

import httpx

from app.config import settings
from app.modules.files import service as files_service
from app.modules.files.orm import StoredFile
from app.modules.users.orm import User
from app.services.storage import ALLOWED_EXTENSIONS

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36 Print3D/0.1"
)
MAX_HTML_BYTES = 2 * 1024 * 1024
ALLOWED_PAGE_HOSTS = {
    "printables.com",
    "thingiverse.com",
    "makerworld.com",
    "cults3d.com",
    "myminifactory.com",
    "thangs.com",
    "github.com",
    "raw.githubusercontent.com",
    "grabcad.com",
}
FILE_URL_RE = re.compile(r"""https?://[^\s"'<>\\]+?\.(?:stl|obj|3mf)(?:\?[^\s"'<>\\]*)?""", re.IGNORECASE)
PRINTABLES_MODEL_RE = re.compile(r"/model/(\d+)")
PRINTABLES_FILE_EXTENSIONS = {"stl", "obj", "3mf", "step", "stp", "gcode", "bgcode"}
BLOCKERS = {
    "thingiverse.com": (
        "Thingiverse не отдаёт файлы без вашего входа. Откройте проект, нажмите "
        "«Download All Files» и перетащите архив или STL в загрузчик."
    ),
    "makerworld.com": (
        "MakerWorld требует вход и отдаёт файлы через защищённый download API. "
        "Скачайте .3mf на сайте и перетащите его в загрузчик."
    ),
    "cults3d.com": (
        "Cults3D часто продаёт модели по паролю или после входа — скачайте файл вручную."
    ),
    "myminifactory.com": "MyMiniFactory отдаёт файлы после входа — скачайте вручную.",
}
GENERIC_BLOCKED_NOTE = (
    "Страница прочитана, но прямых ссылок на .stl/.obj/.3mf нет: площадка отдаёт файлы "
    "после авторизации. Скачайте файл на сайте (кнопка Download) и перетащите его в "
    "загрузчик — либо вставьте прямую ссылку на файл, если она открывается без входа."
)


class CatalogError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class _PageParser:
    """Достаёт meta-теги, title, ссылки и JSON-LD без внешних зависимостей."""

    def __init__(self) -> None:
        self.meta: dict[str, str] = {}
        self.links: list[str] = []
        self.title_parts: list[str] = []
        self.json_ld_parts: list[str] = []
        self._in_title = False
        self._in_json_ld = False

    def feed(self, html: str) -> None:
        from html.parser import HTMLParser

        parser = self

        class _Parser(HTMLParser):
            def handle_starttag(self, tag, attrs):
                values = {key.lower(): (value or "") for key, value in attrs}
                if tag == "meta":
                    key = (values.get("property") or values.get("name") or values.get("itemprop") or "").strip().lower()
                    content = values.get("content", "").strip()
                    if key and content and key not in parser.meta:
                        parser.meta[key] = content
                elif tag == "link":
                    rel = values.get("rel", "").lower()
                    href = values.get("href", "").strip()
                    if href and "image_src" in rel:
                        parser.links.append(href)
                elif tag == "a":
                    href = values.get("href", "").strip()
                    if href:
                        parser.links.append(href)
                elif tag == "script" and values.get("type", "").lower() == "application/ld+json":
                    parser._in_json_ld = True
                elif tag == "title":
                    parser._in_title = True

            def handle_data(self, data):
                if parser._in_title:
                    parser.title_parts.append(data)
                if parser._in_json_ld:
                    parser.json_ld_parts.append(data)

            def handle_endtag(self, tag):
                if tag == "title":
                    parser._in_title = False
                if tag == "script":
                    parser._in_json_ld = False

        _Parser().feed(html)


def _host(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise CatalogError("Поддерживаются только ссылки http(s)")
    host = parsed.hostname
    if not host:
        raise CatalogError("В ссылке нет домена")
    return host.lower()


def _normalized_host(host: str) -> str:
    return host.removeprefix("www.").lower()


def _is_model_page(host: str) -> bool:
    return _normalized_host(host) in ALLOWED_PAGE_HOSTS


async def _assert_public_host(host: str) -> None:
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise CatalogError(f"Не удалось разрешить домен {host}") from error
    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for info in infos:
        try:
            addresses.append(ipaddress.ip_address(info[4][0]))
        except ValueError:
            continue
    if not addresses:
        raise CatalogError(f"Домен {host} не разрешается")
    if any(address.is_loopback for address in addresses):
        raise CatalogError("Ссылка ведёт на внутренний или служебный адрес")
    if not any(address.is_global for address in addresses):
        shown = ", ".join(sorted({str(address) for address in addresses}))
        raise CatalogError(
            f"Домен {host} в вашей сети разрешается в служебный адрес ({shown}) — "
            "вероятно, VPN или прокси-фильтр. Импорт по ссылке с этого сервера не "
            "пройдёт: скачайте файл на своём компьютере и перетащите его в загрузчик.",
            409,
        )


async def _fetch(url: str, max_bytes: int, *, page_only: bool) -> tuple[bytes, str, str]:
    current = url
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/octet-stream,*/*"}
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
        for _ in range(4):
            host = _host(current)
            if page_only and not _is_model_page(host):
                raise CatalogError(
                    f"Сайт {host} не поддерживается. Доступны: Printables, Thingiverse, MakerWorld, "
                    "Cults3D, MyMiniFactory, Thangs, GitHub — или прямая ссылка на файл."
                )
            await _assert_public_host(host)
            async with client.stream("GET", current, headers=headers) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise CatalogError("Сайт вернул пустой редирект", 502)
                    current = urljoin(current, location)
                    continue
                if response.status_code in {401, 403}:
                    raise CatalogError(
                        f"Ссылка требует авторизации ({response.status_code}) — "
                        "скачайте файл на сайте и перетащите его в загрузчик.",
                        502,
                    )
                if response.status_code != 200:
                    raise CatalogError(
                        f"Сайт ответил {response.status_code} — скачайте файл вручную и перетащите его в загрузчик.",
                        502,
                    )
                content_type = response.headers.get("content-type", "")
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise CatalogError("Ответ сайта слишком большой", 413)
                    chunks.append(chunk)
                return b"".join(chunks), current, content_type
    raise CatalogError("Слишком много перенаправлений", 502)


def _file_candidate(url: str, base_url: str) -> dict[str, Any] | None:
    absolute = urljoin(base_url, url)
    parsed = urlparse(absolute)
    if parsed.scheme not in {"http", "https"}:
        return None
    ext = Path(parsed.path).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return None
    name = unquote(Path(parsed.path).name) or f"model{ext}"
    return {"name": name, "url": absolute, "ext": ext}


def printables_model_id(url: str) -> str | None:
    host = _normalized_host(urlparse(url).hostname or "")
    if host not in {"printables.com", "cf.printables.com"}:
        return None
    match = PRINTABLES_MODEL_RE.search(urlparse(url).path)
    return match.group(1) if match else None


def _printables_files_url(model_id: str) -> str:
    return f"https://www.printables.com/model/{model_id}/files"


def _walk_json(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_json(child)


def _printables_files_from_json(payload: Any) -> list[dict[str, Any]]:
    """Собирает файлы проекта из ответа GraphQL (поле stls у PrintType)."""
    found: dict[str, dict[str, Any]] = {}
    items = payload.get("stls") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return []
    for item in items:
        if not isinstance(item, dict):
            continue
        file_id = item.get("id")
        name = item.get("name")
        if not file_id or not isinstance(name, str):
            continue
        ext = Path(name).suffix.lower()
        if not ext:
            continue
        found[str(file_id)] = {
            "name": name,
            "url": f"https://www.printables.com/api/files/{file_id}",
            "ext": ext.lower(),
            "size": None,
            "downloadable": ext.lower() in ALLOWED_EXTENSIONS,
        }
    return list(found.values())


PRINTABLES_QUERY = (
    '{ print(id:"%s") { id name description summary filesCount '
    "stls { id name order } } }"
)


async def _extract_printables(model_id: str) -> dict[str, Any]:
    """Printables закрывает страницы Cloudflare, но публичный GraphQL API отвечает.

    Берём метаданные проекта и список stls. Ссылки /api/files/{id} на странице
    требуют входа, поэтому импорт файла может вернуть «нужна авторизация» —
    в этом случае сервис честно предлагает скачать файл вручную.
    """
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": "https://www.printables.com",
        "Referer": f"https://www.printables.com/model/{model_id}",
        "User-Agent": USER_AGENT,
    }
    body = {"query": PRINTABLES_QUERY % model_id}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post("https://api.printables.com/graphql/", json=body, headers=headers)
    except httpx.HTTPError as error:
        raise CatalogError(
            "Не удалось связаться с api.printables.com. Скачайте файл на сайте и перетащите его в загрузчик.",
            502,
        ) from error
    if response.status_code >= 400:
        raise CatalogError(
            f"Printables API ответил {response.status_code}. Скачайте файл на сайте и перетащите его в загрузчик.",
            502,
        )
    try:
        data = response.json()
    except ValueError as error:
        raise CatalogError("Printables вернул не JSON — попробуйте загрузить файл вручную.", 502) from error
    print_data = ((data or {}).get("data") or {}).get("print") if isinstance(data, dict) else None
    if not isinstance(print_data, dict):
        raise CatalogError(
            f"Проект {model_id} не найден на Printables или скрыт автором. Проверьте ссылку "
            "или загрузите файл вручную.",
            404,
        )

    files = _printables_files_from_json(print_data)
    downloadable = [file for file in files if file["downloadable"]]
    title = str(print_data.get("name") or "").strip() or f"Printables {model_id}"
    description = _strip_html(str(print_data.get("description") or print_data.get("summary") or ""))

    if downloadable:
        note = (
            f"Найдено {len(files)} {_plural_files(len(files))} ({', '.join(file['name'] for file in files[:4])}"
            f"{'…' if len(files) > 4 else ''}). Если Printables не отдаст файл без входа, "
            "скачайте его на сайте и перетащите в загрузчик."
        )
    elif files:
        note = (
            "В проекте есть " + ", ".join(file["ext"] for file in files) + " — такие форматы сервис не "
            "импортирует. Скачайте исходник на Printables и сохраните при экспорте в STL, OBJ или 3MF."
        )
    else:
        note = (
            "Проект найден, но файлов нет — вероятно, это галерея, профиль или модель без "
            "загруженных файлов."
        )

    return {
        "site": "printables.com",
        "url": _printables_files_url(model_id),
        "title": title[:300],
        "description": description[:1000],
        "image": "",
        "files": downloadable[:12],
        "note": note,
    }


def _strip_html(value: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", value)
    text = re.sub(r"</p>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _plural_files(count: int) -> str:
    mod10, mod100 = count % 10, count % 100
    if mod10 == 1 and mod100 != 11:
        return "файл"
    if 2 <= mod10 <= 4 and not 10 <= mod100 <= 20:
        return "файла"
    return "файлов"


def _blocker_note(host: str) -> str:
    host = _normalized_host(host)
    for site, note in BLOCKERS.items():
        if host == site or host.endswith("." + site):
            return note
    return GENERIC_BLOCKED_NOTE


def _json_ld_files(parser: _PageParser, final_url: str) -> list[dict[str, Any]]:
    """Микроразметка Thingiverse (schema.org/CreativeWork) даёт прямые ссылки."""
    files: dict[str, dict[str, Any]] = {}
    for raw in parser.json_ld_parts:
        try:
            payload = json.loads(raw)
        except ValueError:
            continue
        for node in _walk_json(payload):
            raw_url = node.get("contentUrl") or node.get("encodingUrl")
            if not isinstance(raw_url, str):
                continue
            candidate = _file_candidate(raw_url, final_url)
            if candidate:
                candidate["name"] = str(node.get("name") or candidate["name"])[:200]
                files[candidate["url"]] = candidate
    return list(files.values())


def _extract_page(url: str, final_url: str, html: str) -> dict[str, Any]:
    parser = _PageParser()
    parser.feed(html)

    title = (
        parser.meta.get("og:title")
        or parser.meta.get("twitter:title")
        or "".join(parser.title_parts).strip()
        or _host(final_url)
    )
    description = parser.meta.get("og:description") or parser.meta.get("description") or ""
    image = parser.meta.get("og:image") or parser.meta.get("twitter:image") or ""
    if image:
        image = urljoin(final_url, image)

    files: dict[str, dict[str, Any]] = {}
    for link in parser.links:
        candidate = _file_candidate(link, final_url)
        if candidate:
            files[candidate["url"]] = candidate
    for match in FILE_URL_RE.finditer(html):
        candidate = _file_candidate(match.group(0), final_url)
        if candidate:
            files[candidate["url"]] = candidate
    for candidate in _json_ld_files(parser, final_url):
        files[candidate["url"]] = candidate

    note = "" if files else _blocker_note(_host(final_url))

    return {
        "site": _normalized_host(_host(final_url)),
        "url": final_url,
        "title": title.strip()[:300],
        "description": description.strip()[:1000],
        "image": image[:2000],
        "files": list(files.values())[:12],
        "note": note,
    }


async def extract(url: str) -> dict[str, Any]:
    url = url.strip()
    if not url:
        raise CatalogError("Вставьте ссылку")
    if len(url) > 2000:
        raise CatalogError("Ссылка слишком длинная")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    host = _host(url)
    if Path(urlparse(url).path).suffix.lower() in ALLOWED_EXTENSIONS:
        return {
            "site": _normalized_host(host),
            "url": url,
            "title": unquote(Path(urlparse(url).path).name),
            "description": "",
            "image": "",
            "files": [{"name": unquote(Path(urlparse(url).path).name), "url": url, "ext": Path(urlparse(url).path).suffix.lower()}],
            "note": "Это прямая ссылка на файл — можно импортировать сразу.",
        }

    model_id = printables_model_id(url)
    if model_id:
        return await _extract_printables(model_id)

    try:
        html_bytes, final_url, _ = await _fetch(url, MAX_HTML_BYTES, page_only=True)
    except CatalogError:
        raise
    html = html_bytes.decode("utf-8", errors="ignore")
    result = _extract_page(url, final_url, html)
    if not result["files"] and (redirected := printables_model_id(final_url)):
        try:
            return await _extract_printables(redirected)
        except CatalogError:
            return result
    return result


async def import_file(
    db,
    user: User,
    *,
    url: str,
    file_url: str | None = None,
    filename: str | None = None,
) -> StoredFile:
    page = await extract(url) if not file_url else None
    target = file_url
    if target is None and page is not None:
        if len(page["files"]) == 1:
            target = page["files"][0]["url"]
        elif len(page["files"]) > 1:
            raise CatalogError("На странице несколько файлов — выберите нужный", 409)
    if not target:
        raise CatalogError(
            "Не удалось найти прямую ссылку на файл. Скачайте модель вручную и загрузите её.",
            422,
        )

    parsed = urlparse(target)
    ext = Path(parsed.path).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise CatalogError(f"Неподдерживаемый формат файла: {ext or 'неизвестен'}", 415)

    data, _, _ = await _fetch(target, settings.max_upload_bytes, page_only=False)
    name = filename or unquote(Path(parsed.path).name) or f"model{ext}"
    if not name.lower().endswith(ext):
        name = f"{Path(name).stem}{ext}"
    try:
        return await files_service.save_imported_bytes(db, user, name, data)
    except files_service.FileError as error:
        raise CatalogError(error.message, error.status_code) from error
