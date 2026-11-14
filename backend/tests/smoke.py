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
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./smoke.db")
os.environ.setdefault("UPLOAD_DIR", "./smoke_uploads")
os.environ.setdefault("DEMO_MODE", "true")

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


def check(response, status=200, label=""):
    if response.status_code != status:
        raise SystemExit(f"{label}: {response.status_code} {response.text[:800]}")
    print(f"OK {label}: {response.status_code}")
    if response.headers.get("content-type", "").startswith("application/zip"):
        return None
    return response.json() if response.content else None


with TestClient(app) as client:
    check(client.get("/api/health"), label="health")

    student = check(client.post("/api/auth/demo", json={"role": "student"}), label="demo student")
    assert student["balance_credits"] >= 100, student
    print("  roles:", student["user"]["roles"], "balance:", student["balance_credits"])

    catalog = check(client.get("/api/materials"), label="materials")
    print("  materials:", [(m["code"], m["stock_g"], m["vendor"]) for m in catalog["materials"]])
    assert catalog["materials"][0]["vendor"], catalog

    check(client.get("/api/modelers"), label="modelers (empty ok)")

    upload = client.post(
        "/api/files",
        files={"file": ("cube.stl", CUBE_STL.encode(), "model/stl")},
    )
    record = check(upload, 201, "upload")
    assert record["volume_mm3"] and record["bbox"], record
    print("  volume:", record["volume_mm3"], "bbox:", record["bbox"])

    quote = check(
        client.post(
            "/api/orders/quote",
            json={"file_ids": [record["id"]], "material": "PLA", "quality": "standard"},
        ),
        label="quote",
    )
    print("  price:", quote["price_rub"], "₽ /", quote["price_credits"], "кр.", "billing:", quote["billing"])
    assert quote["price_rub"] > 0 and quote["price_credits"] > 0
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
    printer_me = check(
        client.post("/api/auth/demo", json={"role": "printer"}), label="demo printer"
    )
    print("  printer roles:", printer_me["user"]["roles"])

    # Библиотека печатника и общая палитра.
    library = check(client.get("/api/workshop/materials"), label="printer library")
    assert len(library["items"]) >= 10, library
    added_color = check(
        client.post(
            "/api/workshop/materials",
            json={"material": "PLA", "color_code": "green"},
        ),
        201,
        "add library color",
    )
    palette_catalog = check(client.get("/api/materials"), label="catalog with palette")
    palette = {color["code"] for color in palette_catalog["palettes"]["PLA"]}
    assert "green" in palette, palette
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
    check(client.post("/api/auth/demo", json={"role": "student"}), label="demo student again")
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
    check(client.post("/api/auth/demo", json={"role": "printer"}), label="printer accepts spool order")
    accepted2 = check(
        client.post(
            f"/api/workshop/orders/{order2['id']}/accept",
            json={"printer_id": printers[0]["id"], "comment": "Печатаю из катушки клиента"},
        ),
        label="accept spool order",
    )
    assert accepted2["billing"] == "spool" and accepted2["charged"], accepted2
    check(client.post(f"/api/workshop/orders/{order2['id']}/start"), label="start spool order")
    check(
        client.post(f"/api/workshop/orders/{order2['id']}/finish", json={"comment": "Готово"}),
        label="finish spool order",
    )
    check(client.post("/api/auth/demo", json={"role": "student"}), label="student after spool order")
    spool_after_print = check(client.get("/api/spools"), label="spool after print")
    print("  spool remaining after print:", spool_after_print[0]["remaining_g"])
    assert spool_after_print[0]["remaining_g"] == mine[0]["remaining_g"], spool_after_print

    # Modeler page
    check(client.post("/api/auth/demo", json={"role": "modeler"}), label="demo modeler")
    modelers = check(client.get("/api/modelers"), label="modelers")
    print("  modelers:", [(m["full_name"], m["telegram"], m["specialties"]) for m in modelers])

    # Staff starting balance
    staff = check(client.post("/api/auth/demo", json={"role": "staff"}), label="demo staff")
    print("  staff balance:", staff["balance_credits"], "rub:", staff["balance_rub"])
    assert staff["balance_credits"] >= 1500

    # Admin: roles, materials, stats
    check(client.post("/api/auth/demo", json={"role": "admin"}), label="demo admin")
    stats = check(client.get("/api/admin/stats"), label="admin stats")
    print("  stats:", stats["total"], "orders")
    users = check(client.get("/api/admin/users"), label="admin users")
    print("  users:", len(users["items"]))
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

    # --- Отказ печатника с причиной и возврат кредитов ---
    check(client.post("/api/auth/demo", json={"role": "student"}), label="student for decline")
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
    assert quote3["billing"] == "credits", quote3
    order3 = check(
        client.post(
            "/api/orders",
            json={"file_ids": [upload3["id"]], "title": "Decline me", "material": "PLA"},
        ),
        201,
        "create order 3",
    )
    check(client.post("/api/auth/demo", json={"role": "printer"}), label="printer for decline")
    declined = check(
        client.post(
            f"/api/workshop/orders/{order3['id']}/decline",
            json={"reason": "too_complex", "comment": "Слишком много поддержек"},
        ),
        label="decline order",
    )
    assert declined["status"] == "rejected" and declined["decline_reason"] == "too_complex", declined
    check(client.post("/api/auth/demo", json={"role": "student"}), label="student after decline")
    me_after = check(client.get("/api/users/me"), label="balance after refund")
    print("  balance after refund:", me_after["balance_credits"])
    assert me_after["balance_credits"] >= 70, me_after

    # --- Катушка с обменом на кредиты и пополнение склада ---
    before_me = check(client.get("/api/users/me"), label="balance before spool exchange")
    before_payload = check(client.get("/api/materials"), label="stock before")
    before_materials = {item["code"]: item for item in before_payload["materials"]}
    spool2 = check(
        client.post(
            "/api/spools",
            json={"material": "PLA", "weight_g": 500, "mode": "credits"},
        ),
        201,
        "spool credits offer",
    )
    check(client.post("/api/auth/demo", json={"role": "printer"}), label="printer accepts credits spool")
    check(client.post(f"/api/workshop/spools/{spool2['id']}/accept"), label="accept credits spool")
    check(client.post("/api/auth/demo", json={"role": "student"}), label="student after exchange")
    after_me = check(client.get("/api/users/me"), label="balance after spool exchange")
    delta_credits = after_me["balance_credits"] - before_me["balance_credits"]
    print("  spool exchange credits:", delta_credits, "expected:", spool2["value_credits"])
    assert delta_credits == spool2["value_credits"], (delta_credits, spool2)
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
    check(client.post("/api/auth/demo", json={"role": "modeler"}), label="modeler profile")
    updated_me = check(
        client.patch(
            "/api/users/me",
            json={
                "full_name": "Демо-моделист",
                "contact_email": "modeler@demo.local",
                "contact_telegram": "demo_modeler",
                "modeler_bio": "CAD и Blender, печать прототипов.",
                "modeler_specialties": ["CAD", "Blender", "Реверс-инжиниринг"],
                "portfolio_url": "https://example.com/portfolio",
            },
        ),
        label="update modeler profile",
    )
    assert updated_me["user"]["portfolio_url"] == "https://example.com/portfolio", updated_me
    public_modelers = check(client.get("/api/modelers"), label="public modelers")
    assert public_modelers and public_modelers[0]["telegram"] == "demo_modeler", public_modelers
    print("  modeler contacts:", public_modelers[0]["telegram"], public_modelers[0]["email"])

print("SMOKE OK")
shutil.rmtree("smoke_uploads", ignore_errors=True)
for suffix in ("", "-wal", "-shm"):
    Path(f"smoke.db{suffix}").unlink(missing_ok=True)
