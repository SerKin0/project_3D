"""Сценарный smoke-тест backend без внешней инфраструктуры.

Запуск из каталога ``backend``::

    python tests/smoke.py

Создаёт временную SQLite-базу ``smoke.db`` и каталог ``smoke_uploads``,
проходит путь заказчика, печатника, катушки, отказа и моделиста и удаляет
данные после успешного прогона.
"""

import io
import os
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./smoke.db")
os.environ.setdefault("UPLOAD_DIR", "./smoke_uploads")

TEST_PASSWORD = "Smoke-Pass-2026!"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "Smoke-Root-2026!"
ACCOUNTS = {
    "student": ("student@example.com", "Smoke Student"),
    "printer": ("printer@example.com", "Smoke Printer"),
    "modeler": ("modeler@example.com", "Smoke Modeler"),
    "staff": ("staff@example.com", "Smoke Staff"),
    "mail_student": ("mail.student@example.com", "Mail Student"),
}

for suffix in ("", "-wal", "-shm"):
    Path(f"smoke.db{suffix}").unlink(missing_ok=True)
shutil.rmtree("smoke_uploads", ignore_errors=True)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


CUBE_STL = """solid cube
facet normal 0 0 -1
  outer loop
    vertex 0 0 0
    vertex 10 0 0
    vertex 10 10 0
  endloop
endfacet
facet normal 0 0 -1
  outer loop
    vertex 0 0 0
    vertex 10 10 0
    vertex 0 10 0
  endloop
endfacet
facet normal 0 0 1
  outer loop
    vertex 0 0 10
    vertex 10 10 10
    vertex 10 0 10
  endloop
endfacet
facet normal 0 0 1
  outer loop
    vertex 0 0 10
    vertex 0 10 10
    vertex 10 10 10
  endloop
endfacet
facet normal 0 -1 0
  outer loop
    vertex 0 0 0
    vertex 10 0 10
    vertex 10 0 0
  endloop
endfacet
facet normal 0 -1 0
  outer loop
    vertex 0 0 0
    vertex 0 0 10
    vertex 10 0 10
  endloop
endfacet
facet normal 0 1 0
  outer loop
    vertex 0 10 0
    vertex 10 10 0
    vertex 10 10 10
  endloop
endfacet
facet normal 0 1 0
  outer loop
    vertex 0 10 0
    vertex 10 10 10
    vertex 0 10 10
  endloop
endfacet
facet normal -1 0 0
  outer loop
    vertex 0 0 0
    vertex 0 10 0
    vertex 0 10 10
  endloop
endfacet
facet normal -1 0 0
  outer loop
    vertex 0 0 0
    vertex 0 10 10
    vertex 0 0 10
  endloop
endfacet
facet normal 1 0 0
  outer loop
    vertex 10 0 0
    vertex 10 0 10
    vertex 10 10 10
  endloop
endfacet
facet normal 1 0 0
  outer loop
    vertex 10 0 0
    vertex 10 10 10
    vertex 10 10 0
  endloop
endfacet
endsolid cube
"""

CUBE_FACES = (
    ((0, 0, 0), (10, 0, 0), (10, 10, 0)),
    ((0, 0, 0), (10, 10, 0), (0, 10, 0)),
    ((0, 0, 10), (10, 10, 10), (10, 0, 10)),
    ((0, 0, 10), (0, 10, 10), (10, 10, 10)),
    ((0, 0, 0), (10, 0, 10), (10, 0, 0)),
    ((0, 0, 0), (0, 0, 10), (10, 0, 10)),
    ((0, 10, 0), (10, 10, 0), (10, 10, 10)),
    ((0, 10, 0), (10, 10, 10), (0, 10, 10)),
    ((0, 0, 0), (0, 10, 0), (0, 10, 10)),
    ((0, 0, 0), (0, 10, 10), (0, 0, 10)),
    ((10, 0, 0), (10, 0, 10), (10, 10, 10)),
    ((10, 0, 0), (10, 10, 10), (10, 10, 0)),
)


def cube_xml(offset_x: float = 0) -> tuple[str, str]:
    vertices: list[tuple[float, float, float]] = []
    triangles: list[tuple[int, int, int]] = []
    for face in CUBE_FACES:
        base = len(vertices)
        for x, y, z in face:
            vertices.append((x + offset_x, y, z))
        triangles.append((base, base + 1, base + 2))
    vertex_xml = "".join(
        f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in vertices
    )
    triangle_xml = "".join(
        f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in triangles
    )
    return vertex_xml, triangle_xml


def pack_3mf(model_xml: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("3D/3dmodel.model", model_xml)
    return buffer.getvalue()


def multicolor_3mf() -> bytes:
    left_vertices, left_triangles = cube_xml(0)
    right_vertices, right_triangles = cube_xml(20)
    return pack_3mf(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
  <resources>
    <basematerials id="1">
      <base name="Красный" displaycolor="#D64545"/>
      <base name="Белый" displaycolor="#F1F1EC"/>
    </basematerials>
    <object id="2" type="model" pid="1" pindex="0">
      <mesh>
        <vertices>{left_vertices}</vertices>
        <triangles>{left_triangles}</triangles>
      </mesh>
    </object>
    <object id="3" type="model" pid="1" pindex="1">
      <mesh>
        <vertices>{right_vertices}</vertices>
        <triangles>{right_triangles}</triangles>
      </mesh>
    </object>
  </resources>
  <build><item objectid="2"/><item objectid="3"/></build>
</model>"""
    )


def colorgroup_3mf() -> bytes:
    left_vertices, left_triangles = cube_xml(0)
    right_vertices, right_triangles = cube_xml(20)
    return pack_3mf(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter"
  xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
  xmlns:m="http://schemas.microsoft.com/3dmanufacturing/material/2015/02">
  <resources>
    <m:colorgroup id="9">
      <m:color color="#00FF00"/>
      <m:color color="#0000FF"/>
    </m:colorgroup>
    <object id="2" type="model" pid="9" pindex="0">
      <mesh>
        <vertices>{left_vertices}</vertices>
        <triangles>{left_triangles}</triangles>
      </mesh>
    </object>
    <object id="3" type="model" pid="9" pindex="1">
      <mesh>
        <vertices>{right_vertices}</vertices>
        <triangles>{right_triangles}</triangles>
      </mesh>
    </object>
  </resources>
  <build><item objectid="2"/><item objectid="3"/></build>
</model>"""
    )



def check(response, status=200, label=""):
    if response.status_code != status:
        raise SystemExit(f"{label}: {response.status_code} {response.text[:800]}")
    print(f"OK {label}: {response.status_code}")
    if response.headers.get("content-type", "").startswith("application/zip"):
        return None
    return response.json() if response.content else None


def make_png(width: int = 140, height: int = 110) -> bytes:
    """Минимальный PNG для проверки превью (без Pillow)."""
    raw = b"".join(b"\x00" + bytes((120, 130, 150)) * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = struct.pack(">I", len(data)) + tag + data
        return body + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


class CsrfClient:
    """TestClient с автоматическим CSRF-заголовком для изменяющих запросов."""

    def __init__(self, client: TestClient) -> None:
        self._client = client

    def _token(self) -> str:
        token = self._client.cookies.get("print3d_csrf")
        if not token:
            self._client.get("/api/auth/config")
            token = self._client.cookies.get("print3d_csrf")
        return token or ""

    def request(self, method: str, url: str, **kwargs):
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            headers = dict(kwargs.pop("headers", {}) or {})
            headers.setdefault("X-CSRF-Token", self._token())
            kwargs["headers"] = headers
        return self._client.request(method, url, **kwargs)

    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs):
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs):
        return self.request("DELETE", url, **kwargs)


def prepare_admin() -> None:
    """Создать администратора штатным скриптом: демо-входа больше нет."""
    env = os.environ.copy()
    env["ADMIN_PASSWORD"] = ADMIN_PASSWORD
    subprocess.run(
        [
            sys.executable,
            "scripts/create_admin.py",
            "--email",
            ADMIN_EMAIL,
            "--name",
            "Smoke Admin",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        check=True,
    )


def login_as(account: str):
    email, _ = ACCOUNTS[account]
    return check(
        client.post("/api/auth/login", json={"email": email, "password": TEST_PASSWORD}),
        label=f"login {account}",
    )


def register_account(account: str, roles: list[str] | None = None):
    email, name = ACCOUNTS[account]
    data = check(
        client.post(
            "/api/auth/register",
            json={"email": email, "password": TEST_PASSWORD, "full_name": name},
        ),
        201,
        f"register {account}",
    )
    if roles:
        check(
            client.patch("/api/users/me", json={"full_name": name, "roles": roles}),
            label=f"roles {account}",
        )
    return data


prepare_admin()

with TestClient(app) as raw_client:
    client = CsrfClient(raw_client)
    check(client.get("/api/health"), label="health")

    # CSRF: POST без заголовка отклоняется.
    check(raw_client.post("/api/auth/logout"), 403, "csrf header required")
    # Демо-эндпоинт удалён.
    check(client.post("/api/auth/demo", json={"role": "admin"}), 404, "demo login removed")

    # Вход по почте и паролю: формат и политика проверяются на сервере.
    check(
        client.post("/api/auth/login", json={"email": "student", "password": "1234"}),
        422,
        "login rejects bad email",
    )
    check(
        client.post(
            "/api/auth/login",
            json={"email": "mail.student@example.com", "password": ""},
        ),
        422,
        "login rejects empty password",
    )
    check(
        client.post(
            "/api/auth/register",
            json={"email": "weak@example.com", "password": "password123"},
        ),
        422,
        "register rejects weak password",
    )

    mail_student = check(
        client.post(
            "/api/auth/register",
            json={
                "email": " Mail.Student@Example.COM ",
                "password": TEST_PASSWORD,
                "full_name": "Mail Student",
            },
        ),
        201,
        "register by email",
    )
    assert mail_student["user"]["email"] == "mail.student@example.com", mail_student
    assert mail_student["user"]["roles"] == ["guest"], mail_student
    assert mail_student["user"]["role"] == "guest", mail_student
    assert mail_student["user"]["has_password"] is True, mail_student
    assert "balance_rub" not in mail_student, mail_student
    print("  email login:", mail_student["user"]["email"])
    check(client.post("/api/auth/logout"), label="logout after email login")
    check(
        client.post(
            "/api/auth/login",
            json={"email": "mail.student@example.com", "password": "Wrong-Pass-2026!"},
        ),
        401,
        "login rejects wrong password",
    )
    mail_student = check(
        client.post(
            "/api/auth/login",
            json={"email": "mail.student@example.com", "password": TEST_PASSWORD},
        ),
        label="login by password",
    )
    assert mail_student["user"]["email"] == "mail.student@example.com", mail_student
    check(client.post("/api/auth/logout"), label="logout after password login")

    # Регистрация основных ролей (роли обычные пользователи выбирают сами).
    register_account("student", ["student"])
    register_account("printer", ["printer"])
    register_account("modeler", ["modeler"])
    register_account("staff", ["staff"])

    student = login_as("student")
    assert "balance_rub" not in student, student
    print("  roles:", student["user"]["roles"])

    catalog = check(client.get("/api/materials"), label="materials")
    print("  materials:", [(m["code"], m["stock_g"]) for m in catalog["materials"]])
    assert catalog["materials"][0]["stock_g"] >= 0, catalog

    check(client.get("/api/modelers"), label="modelers (empty ok)")

    upload = client.post(
        "/api/files",
        files={"file": ("cube.stl", CUBE_STL.encode(), "model/stl")},
    )
    record = check(upload, 201, "upload")
    assert record["volume_mm3"] and record["bbox"], record
    assert record["has_preview"] is False, record
    print("  volume:", record["volume_mm3"], "bbox:", record["bbox"])

    preview_png = make_png()
    preview = check(
        client.post(
            f"/api/files/{record['id']}/preview",
            content=preview_png,
            headers={"Content-Type": "image/png"},
        ),
        label="upload preview",
    )
    assert preview["has_preview"] is True, preview
    preview_response = client.get(f"/api/files/{record['id']}/preview")
    if preview_response.status_code != 200 or preview_response.content != preview_png:
        raise SystemExit(f"preview GET: {preview_response.status_code}")
    print("OK preview GET: image/png", len(preview_png), "bytes")
    check(
        client.post(
            f"/api/files/{record['id']}/preview",
            content=b"not a png",
            headers={"Content-Type": "image/png"},
        ),
        415,
        "reject non-png preview",
    )

    quote = check(
        client.post(
            "/api/orders/quote",
            json={"file_ids": [record["id"]], "material": "PLA", "quality": "standard"},
        ),
        label="quote",
    )
    print("  price:", quote["price_rub"], "₽", "billing:", quote["billing"])
    assert quote["price_rub"] > 0
    assert quote["billing"] == "manual", quote
    assert quote["printer_fits"], quote

    order = check(
        client.post(
            "/api/orders",
            json={"file_ids": [record["id"]], "title": "Smoke cube", "material": "PLA"},
        ),
        201,
        "create order",
    )
    print("  order:", order["number"], order["billing"], order["price_rub"])

    # Spool flow for the same student: declare a print spool.
    spool = check(
        client.post(
            "/api/spools",
            json={"material": "PLA", "weight_g": 500, "mode": "print"},
        ),
        201,
        "spool offer",
    )
    print("  spool:", spool["id"], spool["status"], spool["value_rub"])

    # Printer accepts spool and order.
    printer_me = login_as("printer")
    print("  printer roles:", printer_me["user"]["roles"])

    printer_preview = client.get(f"/api/files/{record['id']}/preview")
    if printer_preview.status_code != 200:
        raise SystemExit(f"printer preview: {printer_preview.status_code}")
    print("OK printer sees order file preview: 200")

    # Библиотека печатника и общая палитра.
    library = check(client.get("/api/workshop/materials"), label="printer library")
    assert library["items"] == [], library
    # Постоянные цвета PLA: без них отсутствие ограничений на полке разрешало
    # бы любой цвет каталога, и тест недоступного цвета был бы бессмысленным.
    for color_code in ("black", "white"):
        check(
            client.post(
                "/api/workshop/materials",
                json={"material": "PLA", "color_code": color_code},
            ),
            201,
            f"add base library color {color_code}",
        )
    added_color = check(
        client.post(
            "/api/workshop/materials",
            json={"material": "PLA", "color_code": "beige_light"},
        ),
        201,
        "add library color",
    )
    added_custom_color = check(
        client.post(
            "/api/workshop/materials",
            json={"material": "ABS", "color_code": "red"},
        ),
        201,
        "add non-basic library color",
    )
    palette_catalog = check(client.get("/api/materials"), label="catalog with palette")
    palette = {color["code"] for color in palette_catalog["palettes"]["PLA"]}
    assert "beige_light" in palette, palette
    abs_palette = {color["code"] for color in palette_catalog["palettes"]["ABS"]}
    assert "red" in abs_palette, abs_palette
    check(
        client.delete(f"/api/workshop/materials/{added_custom_color['id']}"),
        204,
        "remove non-basic library color",
    )
    check(
        client.post(
            "/api/orders/quote",
            json={"file_ids": [], "material": "PLA", "color": "beige"},
        ),
        422,
        "unavailable color rejected",
    )
    check(
        client.delete(f"/api/workshop/materials/{added_color['id']}"),
        204,
        "remove library color",
    )

    queue = check(client.get("/api/workshop/orders"), label="workshop queue")
    print("  queue size:", len(queue))
    reasons = check(client.get("/api/workshop/decline-reasons"), label="decline reasons")
    print("  reasons:", [item["code"] for item in reasons])
    check(
        client.post(f"/api/workshop/spools/{spool['id']}/accept"),
        label="accept spool",
    )
    printers = check(client.get("/api/printers"), label="printers")
    accepted = check(
        client.post(
            f"/api/workshop/orders/{order['id']}/accept",
            json={"printer_id": printers[0]["id"], "comment": "Беру в работу"},
        ),
        label="accept order",
    )
    assert accepted["status"] == "accepted", accepted["status"]
    check(client.post(f"/api/workshop/orders/{order['id']}/start"), label="start order")
    check(
        client.post(f"/api/workshop/orders/{order['id']}/finish", json={"comment": "Готово"}),
        label="finish order",
    )

    archive = client.get(f"/api/orders/{order['id']}/archive")
    check(archive, label="archive")
    with zipfile.ZipFile(io.BytesIO(archive.content)) as zf:
        print("  archive:", zf.namelist())

    # Back to student: own spool order should waive material cost.
    login_as("student")
    upload2 = check(
        client.post("/api/files", files={"file": ("cube2.stl", CUBE_STL.encode(), "model/stl")}),
        201,
        "upload 2",
    )
    quote2 = check(
        client.post(
            "/api/orders/quote",
            json={
                "file_ids": [upload2["id"]],
                "material": "PLA",
                # Своя катушка: цвет не обязан быть в палитре печатников.
                "color": "beige",
                "spool_id": spool["id"],
            },
        ),
        label="quote with spool",
    )
    print("  spool quote:", quote2["price_rub"], "₽", quote2["billing"], quote2["own_material"])
    assert quote2["own_material"] and quote2["billing"] == "spool", quote2
    order2 = check(
        client.post(
            "/api/orders",
            json={
                "file_ids": [upload2["id"]],
                "title": "Cube with own spool",
                "material": "PLA",
                "spool_id": spool["id"],
            },
        ),
        201,
        "create spool order",
    )
    print("  spool order:", order2["number"], order2["billing"], order2["spool_id"])
    mine = check(client.get("/api/spools"), label="my spools")
    print("  spool remaining:", mine[0]["remaining_g"])

    # Печатник принимает заказ из катушки заказчика: списывается только работа.
    login_as("printer")
    accepted2 = check(
        client.post(
            f"/api/workshop/orders/{order2['id']}/accept",
            json={"printer_id": printers[0]["id"], "comment": "Печатаю из катушки клиента"},
        ),
        label="accept spool order",
    )
    assert accepted2["billing"] == "spool", accepted2
    check(client.post(f"/api/workshop/orders/{order2['id']}/start"), label="start spool order")
    check(
        client.post(f"/api/workshop/orders/{order2['id']}/finish", json={"comment": "Готово"}),
        label="finish spool order",
    )
    login_as("student")
    spool_after_print = check(client.get("/api/spools"), label="spool after print")
    print("  spool remaining after print:", spool_after_print[0]["remaining_g"])
    assert spool_after_print[0]["remaining_g"] == mine[0]["remaining_g"], spool_after_print

    # Modeler page
    login_as("modeler")
    modelers = check(client.get("/api/modelers"), label="modelers")
    print("  modelers:", [(m["full_name"], m["telegram"], m["specialties"]) for m in modelers])

    # Staff login stays available without a starting balance.
    login_as("staff")

    # Admin: roles, materials, stats
    check(
        client.post(
            "/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        ),
        label="login admin",
    )
    stats = check(client.get("/api/admin/stats"), label="admin stats")
    print("  stats:", stats["total"], "orders")
    assert "balance_total_rub" not in stats, stats
    users = check(client.get("/api/admin/users"), label="admin users")
    print("  users:", len(users["items"]))
    assert all("balance_rub" not in item for item in users["items"]), users
    patched = check(
        client.patch(
            f"/api/admin/users/{modelers[0]['id']}",
            json={"roles": ["modeler", "staff"]},
        ),
        label="multi-role patch",
    )
    print("  patched roles:", patched["user"]["roles"])
    check(
        client.patch("/api/admin/materials/PLA", json={"stock_g": 1234}),
        label="material stock patch",
    )

    # --- Пользователь сам выбирает роли: обычные сразу, админ — через заявку ---
    login_as("student")
    requested_roles = check(
        client.patch(
            "/api/users/me",
            json={
                "full_name": "Демо-студент",
                "roles": ["student", "staff", "modeler", "printer", "admin"],
            },
        ),
        label="profile roles request",
    )
    assert requested_roles["user"]["roles"] == ["student", "staff", "modeler", "printer"], requested_roles
    assert requested_roles["user"]["requested_roles"] == ["admin"], requested_roles
    check(
        client.post(
            "/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        ),
        label="admin role approval",
    )
    pending_users = check(client.get("/api/admin/users"), label="admin users with role request")
    pending_student = next(
        item for item in pending_users["items"] if item["user"]["email"] == "student@example.com"
    )
    assert pending_student["user"]["requested_roles"] == ["admin"], pending_student
    approved_student = check(
        client.patch(
            f"/api/admin/users/{pending_student['user']['id']}",
            json={
                "roles": ["student", "staff", "modeler", "printer", "admin"],
                "requested_roles": [],
            },
        ),
        label="approve admin role",
    )
    assert "admin" in approved_student["user"]["roles"], approved_student
    assert approved_student["user"]["requested_roles"] == [], approved_student

    owned_printer = check(
        client.post(
            "/api/admin/printers",
            json={"name": "Flashforge A5M", "owner_id": approved_student["user"]["id"]},
        ),
        201,
        "create printer with user owner",
    )
    assert owned_printer["owner_id"] == approved_student["user"]["id"], owned_printer
    assert owned_printer["owner_name"] == approved_student["user"]["full_name"], owned_printer
    login_as("student")
    my_printers = check(client.get("/api/printers/mine"), label="my printers")
    assert any(item["id"] == owned_printer["id"] for item in my_printers), my_printers

    # --- Отказ печатника с причиной ---
    login_as("student")
    upload3 = check(
        client.post("/api/files", files={"file": ("cube3.stl", CUBE_STL.encode(), "model/stl")}),
        201,
        "upload 3",
    )
    quote3 = check(
        client.post(
            "/api/orders/quote",
            json={"file_ids": [upload3["id"]], "material": "PLA", "quality": "standard"},
        ),
        label="quote before decline",
    )
    assert quote3["billing"] == "manual", quote3
    order3 = check(
        client.post(
            "/api/orders",
            json={"file_ids": [upload3["id"]], "title": "Decline me", "material": "PLA"},
        ),
        201,
        "create order 3",
    )
    login_as("printer")
    declined = check(
        client.post(
            f"/api/workshop/orders/{order3['id']}/decline",
            json={"reason": "too_complex", "comment": "Слишком много поддержек"},
        ),
        label="decline order",
    )
    assert declined["status"] == "rejected" and declined["decline_reason"] == "too_complex", declined

    # --- Катушка со сдачей мастерской и пополнение склада ---
    login_as("student")
    before_payload = check(client.get("/api/materials"), label="stock before")
    before_materials = {item["code"]: item for item in before_payload["materials"]}
    spool2 = check(
        client.post(
            "/api/spools",
            json={"material": "PLA", "weight_g": 500, "mode": "exchange"},
        ),
        201,
        "spool exchange offer",
    )
    login_as("printer")
    accepted_spool = check(
        client.post(f"/api/workshop/spools/{spool2['id']}/accept"),
        label="accept exchange spool",
    )
    assert accepted_spool["payout_rub"] == round(accepted_spool["value_rub"]), accepted_spool
    print(
        "  spool payout (off-platform):",
        accepted_spool["payout_rub"],
        "expected:",
        round(accepted_spool["value_rub"]),
    )
    after_payload = check(client.get("/api/materials"), label="stock after")
    after_materials = {item["code"]: item for item in after_payload["materials"]}
    print(
        "  PLA stock:",
        before_materials["PLA"]["stock_g"],
        "->",
        after_materials["PLA"]["stock_g"],
    )
    assert after_materials["PLA"]["stock_g"] == before_materials["PLA"]["stock_g"] + 500

    # --- Профиль моделиста и публичная страница ---
    login_as("modeler")
    updated_me = check(
        client.patch(
            "/api/users/me",
            json={
                "full_name": "Smoke Modeler",
                "contact_email": "modeler@example.com",
                "contact_telegram": "smoke_modeler",
                "modeler_bio": "CAD и Blender, печать прототипов.",
                "modeler_specialties": ["CAD", "Blender", "Реверс-инжиниринг"],
                "portfolio_url": "https://example.com/portfolio",
            },
        ),
        label="update modeler profile",
    )
    assert updated_me["user"]["portfolio_url"] == "https://example.com/portfolio", updated_me
    public_modelers = check(client.get("/api/modelers"), label="public modelers")
    public_modeler = next(
        (item for item in public_modelers if item["email"] == "modeler@example.com"), None
    )
    assert public_modeler and public_modeler["telegram"] == "smoke_modeler", public_modelers
    print("  modeler contacts:", public_modeler["telegram"], public_modeler["email"])

    # --- Заявка от роли студента, вошедшего по почте ---
    check(
        client.post(
            "/api/auth/login",
            json={"email": "mail.student@example.com", "password": TEST_PASSWORD},
        ),
        label="student login for order",
    )
    upload4 = check(
        client.post("/api/files", files={"file": ("student.stl", CUBE_STL.encode(), "model/stl")}),
        201,
        "upload student file",
    )
    quote4 = check(
        client.post(
            "/api/orders/quote",
            json={"file_ids": [upload4["id"]], "material": "PLA", "color": "black", "quantity": 2},
        ),
        label="student quote",
    )
    print(
        "  student quote:",
        quote4["price_rub"],
        "₽",
        quote4["billing"],
    )
    assert quote4["billing"] == "manual" and quote4["can_place"], quote4

    check(
        client.post(
            "/api/orders",
            json={
                "file_ids": [upload4["id"]],
                "title": "Student order",
                "material": "PLA",
                "deadline": "2000-01-01",
            },
        ),
        422,
        "student order rejects past deadline",
    )
    check(
        client.post("/api/orders", json={"file_ids": [], "title": "No files", "material": "PLA"}),
        422,
        "student order requires a file",
    )

    order4 = check(
        client.post(
            "/api/orders",
            json={
                "file_ids": [upload4["id"]],
                "title": "Student order",
                "material": "PLA",
                "color": "black",
                "quantity": 2,
                "comment": "Проверка заявки студента",
            },
        ),
        201,
        "student order",
    )
    print("  student order:", order4["number"], order4["status"], order4["price_rub"], "₽")
    assert order4["status"] == "new" and order4["user"]["roles"] == ["guest"], order4
    assert order4["quantity"] == 2, order4
    assert [item["id"] for item in order4["files"]] == [upload4["id"]], order4
    assert order4["files"][0]["quantity"] == 2, order4
    assert check(client.get("/api/files/staged"), label="student staged files empty") == []

    mine4 = check(client.get("/api/orders?scope=mine"), label="student own orders")
    assert any(item["id"] == order4["id"] for item in mine4), mine4

    # Студент не должен попадать в мастерскую и админку.
    check(client.get("/api/workshop/orders"), 403, "student cannot open workshop")
    check(client.get("/api/admin/stats"), 403, "student cannot open admin stats")
    check(
        client.post(
            f"/api/workshop/orders/{order4['id']}/accept",
            json={"printer_id": printers[0]["id"]},
        ),
        403,
        "student cannot accept own order",
    )

    cancelled4 = check(client.post(f"/api/orders/{order4['id']}/cancel"), label="student cancels order")
    assert cancelled4["status"] == "cancelled", cancelled4

    # Многоцветный 3MF: палитра, сопоставление цветов и архив.
    multi = check(
        client.post(
            "/api/files",
            files={"file": ("two-colors.3mf", multicolor_3mf(), "model/3mf")},
        ),
        201,
        "upload multicolor 3mf",
    )
    print("  colors:", multi["colors"])
    assert multi["multicolor"] is True and len(multi["colors"]) == 2, multi
    assert {item["hex"] for item in multi["colors"]} == {"#d64545", "#f1f1ec"}, multi
    assert all(0 < item["share"] <= 1 for item in multi["colors"]), multi
    assert abs(sum(item["share"] for item in multi["colors"]) - 1) < 0.01, multi

    multi_id = multi["id"]
    multi_map = [
        {"file_id": multi_id, "hex": "#D64545", "color": "black"},
        {"file_id": multi_id, "hex": "#f1f1ec", "color": "white"},
    ]
    quote_multi = check(
        client.post(
            "/api/orders/quote",
            json={
                "file_ids": [multi_id],
                "material": "PLA",
                "color": "black",
                "color_map": multi_map,
            },
        ),
        label="quote multicolor",
    )
    assert quote_multi["multicolor"] is True and len(quote_multi["color_map"]) == 2, quote_multi
    assert any("Многоцветная" in item for item in quote_multi["warnings"]), quote_multi

    check(
        client.post(
            "/api/orders/quote",
            json={
                "file_ids": [multi_id],
                "material": "PLA",
                "color": "red",
                "color_map": [{"file_id": multi_id, "hex": "#123456", "color": "red"}],
            },
        ),
        422,
        "unknown model color rejected",
    )
    check(
        client.post(
            "/api/orders/quote",
            json={
                "file_ids": [multi_id],
                "material": "PLA",
                "color": "red",
                "color_map": [{"file_id": multi_id, "hex": "#d64545", "color": "beige"}],
            },
        ),
        422,
        "unavailable mapped color rejected",
    )

    multi_order = check(
        client.post(
            "/api/orders",
            json={
                "file_ids": [multi_id],
                "title": "Two-color cube",
                "material": "PLA",
                "color": "black",
                "color_map": multi_map,
            },
        ),
        201,
        "create multicolor order",
    )
    assert multi_order["multicolor"] is True and len(multi_order["color_map"]) == 2, multi_order
    assert multi_order["color_map"][0]["hex"] == "#d64545", multi_order
    assert multi_order["color"] == "black", multi_order
    multi_archive = client.get(f"/api/orders/{multi_order['id']}/archive")
    check(multi_archive, label="multicolor archive")
    with zipfile.ZipFile(io.BytesIO(multi_archive.content)) as zf:
        readme = zf.read("order.txt").decode("utf-8")
    assert "Цвета модели:" in readme and "#d64545" in readme, readme
    print("  archive colors:", [line for line in readme.splitlines() if line.startswith("- ")][-2:])

    group = check(
        client.post(
            "/api/files",
            files={"file": ("group.3mf", colorgroup_3mf(), "model/3mf")},
        ),
        201,
        "upload colorgroup 3mf",
    )
    assert group["multicolor"] is True, group
    assert {item["hex"] for item in group["colors"]} == {"#00ff00", "#0000ff"}, group

    # --- Дублирование файла и индивидуальные настройки печати ---
    base_file = check(
        client.post(
            "/api/files",
            files={"file": ("variant.stl", CUBE_STL.encode(), "model/stl")},
        ),
        201,
        "upload for duplicate",
    )
    copy_file = check(
        client.post(f"/api/files/{base_file['id']}/duplicate"),
        201,
        "duplicate staged file",
    )
    assert copy_file["id"] != base_file["id"], copy_file
    assert copy_file["volume_mm3"] == base_file["volume_mm3"], copy_file
    duplicate_settings = [
        {
            "file_id": base_file["id"],
            "quality": "draft",
            "infill_pct": 10,
            "postprocessing": [],
        },
        {
            "file_id": copy_file["id"],
            "quality": "fine",
            "infill_pct": 40,
            "postprocessing": ["sanding"],
        },
    ]
    duplicate_quote = check(
        client.post(
            "/api/orders/quote",
            json={
                "file_ids": [base_file["id"], copy_file["id"]],
                "material": "PLA",
                "color": "black",
                "quality": "standard",
                "infill_pct": 10,
                "quantity": 1,
                "quantities": [1, 1],
                "file_settings": duplicate_settings,
            },
        ),
        label="quote with per-file settings",
    )
    quote_settings = {item["file_id"]: item for item in duplicate_quote["file_settings"]}
    assert quote_settings[base_file["id"]]["quality"] == "draft", quote_settings
    assert quote_settings[copy_file["id"]]["postprocessing"] == ["sanding"], quote_settings
    duplicate_order = check(
        client.post(
            "/api/orders",
            json={
                "file_ids": [base_file["id"], copy_file["id"]],
                "title": "Two variants",
                "material": "PLA",
                "color": "black",
                "quality": "standard",
                "infill_pct": 10,
                "quantity": 1,
                "quantities": [1, 1],
                "file_settings": duplicate_settings,
            },
        ),
        201,
        "create order with duplicated file",
    )
    order_files = {item["id"]: item for item in duplicate_order["files"]}
    assert order_files[base_file["id"]]["quality"] == "draft", order_files
    assert order_files[copy_file["id"]]["infill_pct"] == 40, order_files
    assert order_files[copy_file["id"]]["postprocessing"] == ["sanding"], order_files

    # --- Свой принтер с характеристиками ---
    own_printer = check(
        client.post(
            "/api/printers/mine",
            json={
                "name": "Flashforge A5M",
                "manufacturer": "Flashforge",
                "technology": "FDM",
                "multicolor": True,
                "multicolor_system": "AMS",
                "color_count": 4,
                "tool_changer": False,
                "nozzle_count": 1,
                "build_x": 220,
                "build_y": 220,
                "build_z": 250,
                "max_nozzle_temp_c": 280,
                "enclosed": True,
                "chamber_heater": False,
                "materials": ["PLA"],
            },
        ),
        201,
        "create own printer",
    )
    assert own_printer["manufacturer"] == "Flashforge", own_printer
    assert own_printer["color_count"] == 4 and own_printer["enclosed"] is True, own_printer
    assert "PLA" in own_printer["materials"] and "RESIN" not in own_printer["materials"], own_printer
    assert own_printer["hour_cost_rub"] > 0, own_printer
    own_sla_printer = check(
        client.post(
            "/api/printers/mine",
            json={"name": "Formlabs Form 3", "technology": "SLA"},
        ),
        201,
        "create own SLA printer",
    )
    assert own_sla_printer["materials"] == ["RESIN"], own_sla_printer
    check(
        client.delete(f"/api/printers/mine/{own_sla_printer['id']}"),
        204,
        "delete own SLA printer",
    )
    own_printer_updated = check(
        client.patch(
            f"/api/printers/mine/{own_printer['id']}",
            json={"nozzle_count": 2, "tool_changer": True},
        ),
        label="update own printer",
    )
    assert own_printer_updated["nozzle_count"] == 2, own_printer_updated
    check(
        client.delete(f"/api/printers/mine/{own_printer['id']}"),
        204,
        "delete own printer",
    )

print("SMOKE OK")
shutil.rmtree("smoke_uploads", ignore_errors=True)
for suffix in ("", "-wal", "-shm"):
    Path(f"smoke.db{suffix}").unlink(missing_ok=True)
