"""Тесты extract.py и частей facts/ — факты кода в новой раскладке карты.

Зачем. Факты читают проверка «полнота» и сборщик страниц: метод, которого часть не нашла, проверка не увидит,
а факт, который меняется сам, делает живую проверку шумом. Тесты держат и то, и другое.

Что проверяет.
  На копии образца ../samples/good: скрипт пишет факты orders и shared-money в md/ASIS/<сервис>/.facts.json,
  у web (facts: []) и у записей с code: false файла нет; записанные в образце факты свежи; --check на свежих
  фактах молчит, после правки кода (новый метод) называет расхождение и ничего не пишет; сдвиг строк кода факты
  не меняет; каждая ссылка ref в фактах находится symbols.py; с настоящими фактами проверка карты чиста, а метод
  без документа она называет.
  Вызов: сервис с code: false и сервис не из реестра — код 2; пустой реестр — не ошибка; неизвестная часть — 2.
  На маленьком репо с новым реестром (записи с code: false, пакет без поля package): части compose,
  python-imports, fastapi-openapi, pydantic-settings, postgres не падают; методы из кода — с приставками
  роутеров, полями моделей; база не прочитана — колонки из моделей; живая схема и живая база (подменены) —
  разделы с live: true и ссылками «путь::имя».
  Общее частей: папки пакетов Python, имена «Класс.метод», секреты по умолчанию.

Кто пишет: вместе с правкой extract.py и частей facts/. В репо тесты ничего не пишут: образец копируется во
временную папку pytest; живых систем не трогают — запросы к схеме и базе подменены.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_extract.py -q
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import sys
import textwrap
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import check  # noqa: E402
import extract  # noqa: E402
import mapdoc  # noqa: E402
import symbols  # noqa: E402
from facts import _base as base  # noqa: E402

GOOD = TOOLS / "samples" / "good"
MD = "architecture/md"
API = "src/orders/orders/api.py"
NEW_METHOD = (
    '\n\n@router.delete("/orders/{order_id}")\n'
    "async def drop_order(order_id: str, db=Depends(get_db)):\n"
    "    return None\n"
)


def copy_good(tmp: Path, facts: bool = True) -> Path:
    """Копия чистого образца во временной папке: возвращает папку good (корень репо образца)."""
    skip = ["html", "__pycache__"] + ([] if facts else [".facts.json"])
    dst = tmp / "good"
    shutil.copytree(GOOD, dst, ignore=shutil.ignore_patterns(*skip))
    return dst


def run(root: Path, services=None, **kw) -> tuple[int, int, list[str]]:
    lines: list[str] = []
    code, problems = extract.run(
        root, services, out=lines.append, err=lines.append, **kw
    )
    return code, problems, lines


def facts_of(dst: Path, service: str) -> dict:
    path = dst / MD / "ASIS" / service / ".facts.json"
    return json.loads(path.read_text(encoding="utf-8"))


def refs(node) -> list[str]:
    """Все ссылки на код в фактах: поля ref, *_ref и списки *refs."""
    out: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key.endswith("ref") and isinstance(value, str):
                out += [value] if value else []
            elif key.endswith("refs") and isinstance(value, list):
                out += value
            else:
                out += refs(value)
    elif isinstance(node, list):
        for item in node:
            out += refs(item)
    return out


# ─── образец ───────────────────────────────────────────────────────────────────────────────────────


def test_writes_facts_of_sample(tmp_path):
    dst = copy_good(tmp_path, facts=False)
    code, problems, lines = run(dst / "architecture")
    assert (code, problems) == (0, 0), lines
    asis = dst / MD / "ASIS"
    written = sorted(p.parent.name for p in asis.glob("*/.facts.json"))
    # web — facts: [], catalog, stock и delivery — code: false: файла фактов у них нет
    assert written == ["orders", "shared-money"]
    assert lines[0].startswith("web: фактов нет")
    assert not any(line.startswith(("catalog", "stock", "delivery")) for line in lines)
    orders = facts_of(dst, "orders")
    assert orders["parts"] == [
        "fastapi-openapi",
        "pydantic-settings",
        "postgres",
        "alembic",
        "pytest",
    ]
    api = orders["fastapi-openapi"]
    assert api["live"] is False and "из кода" in api["reason"]
    assert [(m["method"], m["path"], m["ref"]) for m in api["methods"]] == [
        ("POST", "/api/v1/orders", f"{API}::post_order"),
        ("GET", "/api/v1/orders/{order_id}", f"{API}::read_order"),
        ("GET", "/api/v1/health", f"{API}::health"),
    ]
    assert api["methods"][1]["request"] == [
        {"name": "order_id", "type": "string", "required": True, "in": "path"}
    ]
    settings = {s["name"]: s for s in orders["pydantic-settings"]["settings"]}
    assert list(settings) == ["DATABASE_URL", "PAYMENTS_URL", "PAYMENTS_API_KEY"]
    assert settings["PAYMENTS_API_KEY"]["secret"] is True
    assert settings["PAYMENTS_URL"]["ref"] == (
        "src/orders/orders/config.py::Settings.PAYMENTS_URL"
    )
    (table,) = orders["postgres"]["tables"]
    assert table["name"] == "orders" and table["ref"].endswith("models.py::Order")
    assert {c["name"]: c["type"] for c in table["columns"]} == {
        "id": "uuid",
        "customer": "varchar",
        "amount": "numeric",
        "status": "varchar",
        "paid_at": "timestamptz",
        "created_at": "timestamptz",
    }
    assert orders["alembic"]["versions"] == 1 and orders["pytest"]["collected"] == {
        "tests": 6
    }
    money = facts_of(dst, "shared-money")
    assert money["python-exports"]["exports"] == [
        {
            "name": "sum_items",
            "kind": "function",
            "signature": "(items: list[dict]) -> Decimal",
            "ref": "shared/money/shared_money/money.py::sum_items",
        }
    ]
    # вынимание ничего не оставляет в коде образца
    assert not list((dst / "src").rglob("__pycache__"))


def test_sample_facts_in_repo_are_fresh(tmp_path):
    # факты, записанные в образце, — те же, что скрипт вынимает из его кода сейчас
    dst = copy_good(tmp_path)
    code, problems, lines = run(dst / "architecture", check=True)
    assert (code, problems) == (0, 0), lines
    assert "orders: совпадает" in lines and "shared-money: совпадает" in lines
    assert lines[-1] == "факты: расхождений 0"


def test_check_names_new_method_and_writes_nothing(tmp_path):
    dst = copy_good(tmp_path)
    path = dst / MD / "ASIS/orders/.facts.json"
    before = path.read_bytes()
    with (dst / API).open("a", encoding="utf-8", newline="\n") as file:
        file.write(NEW_METHOD)
    code, problems, lines = run(dst / "architecture", ["orders"], check=True)
    assert (code, problems) == (1, 2), lines
    assert "orders: расхождений 2" in lines
    assert "  fastapi-openapi.count: 3 → 4" in lines
    assert (
        "  fastapi-openapi.methods[DELETE /api/v1/orders/{order_id}]: не было, есть"
        in lines
    )
    assert lines[-1] == "факты: расхождений 2"
    assert path.read_bytes() == before


def test_line_shift_does_not_change_facts(tmp_path):
    dst = copy_good(tmp_path)
    for rel in (API, "src/orders/orders/models.py", "src/orders/orders/config.py"):
        text = (dst / rel).read_text(encoding="utf-8")
        (dst / rel).write_text(
            "# сдвиг строк\n\n\n" + text, encoding="utf-8", newline="\n"
        )
    code, problems, lines = run(dst / "architecture", check=True)
    assert (code, problems) == (0, 0), lines
    # номеров строк в фактах нет вовсе
    for service in ("orders", "shared-money"):
        text = (dst / MD / "ASIS" / service / ".facts.json").read_text(encoding="utf-8")
        assert not re.search(r"\.(?:py|tsx?|ya?ml):\d", text), service


def test_every_ref_is_found_by_symbols(tmp_path):
    dst = copy_good(tmp_path)
    for service in ("orders", "shared-money"):
        found = refs(facts_of(dst, service))
        assert found, service
        for ref in found:
            path, _, name = ref.partition("::")
            assert symbols.find(dst / path, name) is not None, ref


def test_map_check_with_real_facts(tmp_path):
    dst = copy_good(tmp_path)
    model = mapdoc.load(dst / "architecture")
    assert [str(item) for item in check.run(model)] == []
    lists = check.fact_lists(facts_of(dst, "orders"))
    assert sorted(lists) == ["methods", "settings", "tables"]
    assert sorted(check.fact_lists(facts_of(dst, "shared-money"))) == ["exports"]
    # новый метод в коде, факты заново — проверка называет метод без документа
    with (dst / API).open("a", encoding="utf-8", newline="\n") as file:
        file.write(NEW_METHOD)
    assert run(dst / "architecture", ["orders"])[0] == 0
    found = [str(x) for x in check.run(mapdoc.load(dst / "architecture"))]
    facts = [line for line in found if f" · {check.FACTS} · " in line]
    assert len(facts) == 1 and facts[0].startswith(
        "md/ASIS/orders/methods · полнота · метод DELETE /api/v1/orders/{order_id} есть в коде"
        f" ({API}::drop_order), а документа нет"
    )


# ─── вызов ─────────────────────────────────────────────────────────────────────────────────────────


def test_service_without_code_and_unknown_service(tmp_path, capsys):
    dst = copy_good(tmp_path)
    root = str(dst / "architecture")
    assert extract.main(["catalog", "--root", root]) == 2
    assert (
        "catalog: кода в этом репо нет (code: false в реестре)"
        in capsys.readouterr().err
    )
    assert extract.main(["nope", "--root", root]) == 2
    assert "нет в реестре: nope" in capsys.readouterr().err
    # facts: [] — не ошибка: файла фактов у сервиса нет
    assert extract.main(["web", "--root", root]) == 0
    assert "web: фактов нет" in capsys.readouterr().out
    assert not (dst / MD / "ASIS/web/.facts.json").exists()
    for args in ([], ["orders", "--all"], ["--all", "--tests"]):
        with pytest.raises(SystemExit) as stop:
            extract.main([*args, "--root", root])
        assert stop.value.code == 2
    capsys.readouterr()
    assert extract.main(["--all", "--root", str(tmp_path)]) == 2
    assert "нет project/services.yaml" in capsys.readouterr().err


def test_check_without_written_facts_is_a_problem(tmp_path):
    dst = copy_good(tmp_path, facts=False)
    code, problems, lines = run(dst / "architecture", ["shared-money"], check=True)
    assert (code, problems) == (1, 1)
    assert lines[0].startswith("shared-money: прежних фактов нет")
    assert not (dst / MD / "ASIS/shared-money/.facts.json").exists()


def make_repo(tmp: Path, files: dict[str, str]) -> Path:
    """Маленькое репо во временной папке: путь от корня репо → текст. Возвращает корень карты repo/map."""
    repo = tmp / "repo"
    files = {"map/project/settings.yaml": "name: Проба\n", **files}
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8", newline="\n")
    return repo / "map"


def test_empty_registry_and_unknown_part(tmp_path):
    root = make_repo(tmp_path, {"map/project/services.yaml": "# сервисов ещё нет\n"})
    assert run(root)[:2] == (0, 0)
    assert run(root, check=True) == (0, 0, ["факты: расхождений 0"])
    registry = "shop:\n  kind: service\n  root: src/shop\n  facts: [нет-такой]\n"
    (root / "project/services.yaml").write_text(registry, encoding="utf-8")
    code, _, lines = run(root)
    assert code == 2 and "неизвестная часть фактов «нет-такой»" in lines[0]
    (root / "project/services.yaml").write_text(
        "shop:\n  kind: service\n  root: src/shop\n", encoding="utf-8"
    )
    code, _, lines = run(root)
    assert code == 2 and "нет поля facts" in lines[0]


# ─── части на новом реестре ────────────────────────────────────────────────────────────────────────

SHOP = {
    "map/project/settings.yaml": """\
        name: Проба
        compose: {file: deploy/compose.yml, env: deploy/.env, project: shop}
        """,
    "map/project/services.yaml": """\
        shop:
          kind: service
          root: src/shop
          openapi: http://localhost:1/openapi.json
          facts: [compose, pydantic-settings, fastapi-openapi, postgres, alembic, python-imports]
          tests: []
        shared-money:
          kind: package
          root: shared/money
          facts: [python-exports]
        shared-auth:
          kind: package
          root: shared/auth
          package: shared/auth
          facts: [python-exports]
        catalog:
          kind: service
          code: false
        outside:
          kind: package
          code: false
        """,
    "deploy/.env": "DB_PASSWORD=qwerty\n",
    "deploy/compose.yml": """\
        services:
          shop:
            ports: ["127.0.0.1:8010:8000"]
            volumes:
              - ../src/shop:/app/src/shop
              - data:/var/data:ro
            environment:
              DATABASE_URL: postgresql+asyncpg://shop:${DB_PASSWORD:-dev}@db:5432/shop
              API_TOKEN: ${API_TOKEN:-abc}
            depends_on: [db]
            command: uvicorn shop.main:app
            healthcheck:
              test: ["CMD", "curl", "http://localhost:8000/api/health"]
          db:
            image: postgres
        """,
    "src/shop/shop/__init__.py": "",
    "src/shop/shop/config.py": """\
        import os

        from pydantic_settings import BaseSettings


        class Settings(BaseSettings):
            DATABASE_URL: str
            API_TOKEN: str = ""


        settings = Settings()
        REGION = os.environ.get("REGION", "eu")
        """,
    "src/shop/shop/main.py": """\
        from fastapi import FastAPI

        from shop import items
        from shop.admin import router as admin_router

        V1 = "/api/v1"
        app = FastAPI()
        app.include_router(items.router, prefix=V1)
        app.include_router(admin_router, prefix="/api")


        @app.get("/api/health", include_in_schema=False)
        async def health():
            return {"status": "ok"}
        """,
    "src/shop/shop/items.py": """\
        from fastapi import APIRouter, Depends, Query
        from pydantic import BaseModel
        from shared.auth import current_user
        from shared_money import sum_items

        from shop.config import settings

        router = APIRouter(prefix="/items")


        class ItemIn(BaseModel):
            title: str
            price: float
            tags: list[str] = []


        class Item(ItemIn):
            id: int


        @router.get("", response_model=list[Item])
        async def list_items(limit: int = 20, q: str | None = Query(None), user=Depends(current_user)):
            return []


        @router.post("/{shelf}", summary="Положить товар")
        async def put_item(shelf: int, body: ItemIn) -> Item:
            return Item(id=1, **body.dict())


        class Views:
            @router.api_route("/{item_id}/price", methods=["GET", "PUT"])
            async def price(self, item_id: int, total: float = Query(...)):
                return sum_items([]) and settings.API_TOKEN
        """,
    "src/shop/shop/admin.py": """\
        from fastapi import APIRouter

        router = APIRouter(prefix="/admin")
        cache = {}


        @router.delete("/items/{item_id}")
        def drop(item_id: int):
            cache.get("ключ")
        """,
    "src/shop/shop/models.py": """\
        from datetime import datetime
        from decimal import Decimal
        from typing import Optional

        import sqlalchemy as sa
        from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column


        class Base(DeclarativeBase):
            pass


        class Stamped:
            @declared_attr
            def created_at(cls) -> Mapped[datetime]:
                return mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())


        class Item(Stamped, Base):
            __tablename__ = "items"

            id: Mapped[int] = mapped_column(primary_key=True)
            title: Mapped[str] = mapped_column(sa.String(200), comment="Название")
            price: Mapped[Decimal] = mapped_column(comment="Цена")
            note: Mapped[Optional[str]] = mapped_column("remark", sa.Text)
            shelf_id: Mapped[int | None] = mapped_column(sa.ForeignKey("shelves.id"))
            state: Mapped[str] = mapped_column(server_default="new")
        """,
    "src/shop/migrations/versions/0001_items.py": 'revision = "0001"\n',
    "src/shop/migrations/versions/0002_price.py": 'revision = "0002"\n',
    "shared/money/shared_money/__init__.py": """\
        from shared_money.money import Money, sum_items

        __all__ = ["sum_items", "Money", "ZERO"]
        ZERO = 0
        """,
    "shared/money/shared_money/money.py": """\
        class Money:
            def __init__(self, cents: int = 0):
                self.cents = cents


        def sum_items(items: list[dict]) -> int:
            return 0
        """,
    "shared/auth/__init__.py": "from .users import current_user\n\n__all__ = ['current_user']\n",
    "shared/auth/users.py": "def current_user():\n    return None\n",
}


def no_live(monkeypatch) -> None:
    """Живых источников нет: схема методов и база не отвечают."""

    def refuse(*args, **kwargs):
        raise OSError("не отвечает")

    monkeypatch.setattr(base, "http_json", refuse)
    monkeypatch.setattr(base, "psql", refuse)


def shop_facts(root: Path, service: str = "shop") -> dict:
    code, problems, lines = run(root, [service])
    assert (code, problems) == (0, 0), lines
    path = root / "md" / "ASIS" / service / ".facts.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_parts_on_new_registry_without_live_sources(tmp_path, monkeypatch):
    no_live(monkeypatch)
    root = make_repo(tmp_path, SHOP)
    facts = shop_facts(root)
    # порядок частей — по зависимостям: настройки раньше базы, база раньше миграций
    assert facts["parts"] == [
        "compose",
        "pydantic-settings",
        "fastapi-openapi",
        "postgres",
        "alembic",
        "python-imports",
    ]
    assert not any("error" in facts[part] for part in facts["parts"])

    compose = facts["compose"]
    assert (
        compose["ref"] == "deploy/compose.yml" and compose["container"] == "shop-shop-1"
    )
    assert compose["ports"] == [
        {"host": "8010", "container": "8000", "bind": "127.0.0.1"}
    ]
    code, data = compose["volumes"]
    assert (code["kind"], code["host"], code["code"]) == ("bind", "src/shop", True)
    assert (data["kind"], data["host"], data["mode"]) == ("volume", "data", "ro")
    env = {e["name"]: e for e in compose["environment"]}
    assert env["DATABASE_URL"]["value"] == "postgresql+asyncpg://shop:***@db:5432/shop"
    assert env["DATABASE_URL"]["raw"].endswith("${DB_PASSWORD:-‹секрет›}@db:5432/shop")
    assert env["API_TOKEN"]["value"] == "‹секрет›"
    assert compose["depends_on"] == ["db"]
    assert compose["command"] == {"text": "uvicorn shop.main:app"}
    assert compose["healthcheck"] == {"url": "http://localhost:8000/api/health"}

    settings = {s["name"]: s for s in facts["pydantic-settings"]["settings"]}
    assert settings["DATABASE_URL"]["source"] == "compose"
    assert settings["DATABASE_URL"]["source_ref"] == "deploy/compose.yml"
    assert settings["API_TOKEN"]["secret"] is True
    assert settings["API_TOKEN"]["used_refs"] == ["src/shop/shop/items.py"]
    assert settings["REGION"]["kind"] == "environ"
    assert settings["REGION"]["ref"] == "src/shop/shop/config.py"

    api = facts["fastapi-openapi"]
    assert api["live"] is False and api["reason"].startswith("живая схема недоступна")
    got = {f"{m['method']} {m['path']}": m for m in api["methods"]}
    # приставки: include_router(prefix=постоянная) + APIRouter(prefix=…); метод не из схемы пропущен
    assert sorted(got) == [
        "DELETE /api/admin/items/{item_id}",
        "GET /api/v1/items",
        "GET /api/v1/items/{item_id}/price",
        "POST /api/v1/items/{shelf}",
        "PUT /api/v1/items/{item_id}/price",
    ]
    listing = got["GET /api/v1/items"]
    assert listing["ref"] == "src/shop/shop/items.py::list_items"
    assert listing["auth"] is None and listing["in_schema"] is False
    assert listing["request"] == [
        {"name": "limit", "type": "integer", "required": False, "in": "query"},
        {"name": "q", "type": "string | null", "required": False, "in": "query"},
    ]
    assert listing["response"] == [
        {"name": "[].title", "type": "string"},
        {"name": "[].price", "type": "number"},
        {"name": "[].tags", "type": "array<string>"},
        {"name": "[].id", "type": "integer"},
    ]
    put = got["POST /api/v1/items/{shelf}"]
    assert put["summary"] == "Положить товар"
    assert put["request"] == [
        {"name": "shelf", "type": "integer", "required": True, "in": "path"},
        {"name": "title", "type": "string", "required": True, "in": "body"},
        {"name": "price", "type": "number", "required": True, "in": "body"},
        {"name": "tags", "type": "array<string>", "required": False, "in": "body"},
    ]
    assert [f["name"] for f in put["response"]] == ["title", "price", "tags", "id"]
    price = got["PUT /api/v1/items/{item_id}/price"]
    assert price["ref"] == "src/shop/shop/items.py::Views.price"
    assert price["request"][1] == {
        "name": "total",
        "type": "number",
        "required": True,
        "in": "query",
    }

    db = facts["postgres"]
    assert db["live"] is False and db["reason"].startswith("живая база недоступна")
    assert (db["user"], db["host"], db["db"]) == ("shop", "db", "shop")
    assert db["container"] == "shop-db-1" and "rows_at" not in db
    (table,) = db["tables"]
    assert (table["name"], table["ref"]) == ("items", "src/shop/shop/models.py::Item")
    assert (table["in_db"], table["in_code"]) == (False, True)
    columns = {c["name"]: c for c in table["columns"]}
    shown = {
        name: (c["type"], c["nullable"], c["default"]) for name, c in columns.items()
    }
    assert shown == {
        "created_at": ("timestamptz", False, "now()"),
        "id": ("integer", False, ""),
        "title": ("varchar", False, ""),
        "price": ("numeric", False, ""),
        "remark": ("text", True, ""),
        "shelf_id": ("integer", True, ""),
        "state": ("varchar", False, "'new'"),
    }
    assert columns["remark"]["ref"] == "src/shop/shop/models.py::Item.note"
    assert columns["created_at"]["ref"] == "src/shop/shop/models.py::Stamped.created_at"
    assert columns["title"]["comment"] == "Название"

    assert facts["alembic"] == {
        "dir": "src/shop/migrations/versions",
        "versions": 2,
        "applied": "",
    }
    # пакет без поля package — по папке с __init__.py; запись с code: false пропущена
    assert facts["python-imports"]["packages"] == [
        {"key": "shared-auth", "refs": ["src/shop/shop/items.py"]},
        {"key": "shared-money", "refs": ["src/shop/shop/items.py"]},
    ]
    for ref in refs(facts):
        path, _, name = ref.partition("::")
        assert symbols.find(root.parent / path, name) is not None, ref

    money = shop_facts(root, "shared-money")["python-exports"]
    assert money["all_ref"] == "shared/money/shared_money/__init__.py::__all__"
    assert [
        (e["name"], e["kind"], e["signature"], e["ref"]) for e in money["exports"]
    ] == [
        (
            "sum_items",
            "function",
            "(items: list[dict]) -> int",
            "shared/money/shared_money/money.py::sum_items",
        ),
        (
            "Money",
            "class",
            "(cents: int=0)",
            "shared/money/shared_money/money.py::Money",
        ),
        ("ZERO", "value", "", "shared/money/shared_money/__init__.py::ZERO"),
    ]
    auth = shop_facts(root, "shared-auth")["python-exports"]
    assert [e["ref"] for e in auth["exports"]] == ["shared/auth/users.py::current_user"]
    # вторая сверка без правок молчит: в разделах нет того, что меняется от запуска к запуску
    assert run(root, check=True)[:2] == (0, 0)


SPEC = {
    "paths": {
        "/api/v1/items": {
            "get": {
                "operationId": "list_items_api_v1_items_get",
                "summary": "List Items",
                "security": [{"bearer": []}],
                "parameters": [
                    {"name": "limit", "in": "query", "schema": {"type": "integer"}}
                ],
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "array",
                                    "items": {"$ref": "#/components/schemas/Item"},
                                }
                            }
                        }
                    }
                },
            }
        }
    },
    "components": {
        "schemas": {
            "Item": {
                "type": "object",
                "required": ["id"],
                "properties": {
                    "id": {"type": "integer"},
                    "made": {"type": "string", "format": "date-time"},
                },
            }
        }
    },
}


def fake_psql(container: str, user: str, db: str, sql: str) -> list[list[str]]:
    assert (container, user, db) == ("shop-db-1", "shop", "shop")
    if "information_schema.columns" in sql:
        return [
            ["items", "id", "integer", "NO", "nextval('items_id_seq'::regclass)"],
            ["items", "title", "character varying", "NO", ""],
            ["items", "price", "numeric", "NO", ""],
            ["alembic_version", "version_num", "character varying", "NO", ""],
        ]
    if "pg_indexes" in sql:
        return [
            [
                "items",
                "CREATE UNIQUE INDEX items_pkey ON public.items USING btree (id)",
            ],
            [
                "items",
                "CREATE UNIQUE INDEX items_title ON public.items USING btree (title)",
            ],
        ]
    if "pg_description" in sql:
        return [["items", "title", "Название"]]
    if "alembic_version" in sql:
        return [["0002"]]
    return [["7"]]


def test_parts_with_live_schema_and_base(tmp_path, monkeypatch):
    monkeypatch.setattr(base, "http_json", lambda url, timeout=8.0: SPEC)
    monkeypatch.setattr(base, "psql", fake_psql)
    root = make_repo(tmp_path, SHOP)
    facts = shop_facts(root)
    api = facts["fastapi-openapi"]
    assert (api["live"], api["count"], "reason" in api) == (True, 1, False)
    assert api["methods"] == [
        {
            "method": "GET",
            "path": "/api/v1/items",
            "function": "list_items",
            "ref": "src/shop/shop/items.py::list_items",
            "summary": "List Items",
            "auth": True,
            "in_schema": True,
            "request": [
                {"name": "limit", "type": "integer", "required": False, "in": "query"}
            ],
            "response": [
                {"name": "[].id", "type": "integer"},
                {"name": "[].made", "type": "string(date-time)"},
            ],
        }
    ]
    db = facts["postgres"]
    assert db["live"] is True and "rows_at" in db and "reason" not in db
    (table,) = db["tables"]
    assert (table["in_db"], table["rows"]) == (True, 7)
    assert table["uniques"] == [
        "CREATE UNIQUE INDEX items_title ON public.items USING btree (title)"
    ]
    title = table["columns"][1]
    assert title == {
        "name": "title",
        "type": "varchar",
        "nullable": False,
        "default": "",
        "comment": "Название",
        "db_comment": "Название",
        "ref": "src/shop/shop/models.py::Item.title",
    }
    assert facts["alembic"]["applied"] == "0002"
    # живое окружение пропало — сверка называет это, а не падает
    no_live(monkeypatch)
    code, problems, lines = run(root, ["shop"], check=True)
    assert code == 1 and problems > 2
    assert "  fastapi-openapi.live: true → false" in lines
    assert "  postgres.live: true → false" in lines


# ─── общее частей ──────────────────────────────────────────────────────────────────────────────────


def test_python_packages_by_registry_entry(tmp_path):
    repo = make_repo(tmp_path, SHOP).parent
    packages = base.python_packages
    money = {"kind": "package", "root": "shared/money"}
    assert packages(repo, money) == [
        ((repo / "shared/money/shared_money").resolve(), "shared_money")
    ]
    auth = {"kind": "package", "root": "shared/auth"}
    assert packages(repo, auth) == [((repo / "shared/auth").resolve(), "shared.auth")]
    recorded = {
        "kind": "package",
        "root": "shared/money",
        "package": "shared/money/shared_money",
    }
    assert packages(repo, recorded)[0][1] == "shared.money.shared_money"
    assert packages(repo, {"kind": "package", "code": False}) == []
    assert base.code_dir(repo, {"kind": "service", "code": False}) is None
    assert base.code_dir(repo, {"root": "src/shop"}) == (repo / "src/shop").resolve()
    assert (
        base.dotted(repo, repo / "lib/calendar-core/calendar_core") == "calendar_core"
    )


def test_names_as_in_code_field():
    source = textwrap.dedent(
        """\
        def top():
            def inner():
                pass

        class Order:
            def save(self):
                pass

        if True:
            def guarded():
                pass
        """
    )
    names = [name for name, _ in base.named(ast.parse(source).body)]
    assert names == ["top", "top.inner", "Order", "Order.save", "guarded"]
    ctx = base.Ctx("shop", {"root": "src/shop"}, {}, {}, Path.cwd())
    assert ctx.package == ctx.root == (Path.cwd() / "src/shop").resolve()
    assert ctx.ref("src/shop/api.py", "Order.save") == "src/shop/api.py::Order.save"
    assert ctx.ref("src/shop/api.py") == "src/shop/api.py"


def test_secret_names_default_and_project_rules():
    assert base.is_secret({}, "PAYMENTS_API_KEY") and base.is_secret({}, "db_password")
    assert not base.is_secret({}, "DATABASE_URL") and not base.is_secret(
        {}, "TOKEN_URL"
    )
    rules = {"secret_names": {"match": ["*PIN*"], "except": []}}
    assert base.is_secret(rules, "CARD_PIN") and not base.is_secret(rules, "API_KEY")
    ctx = base.Ctx("shop", {"root": "src/shop"}, {}, {}, Path.cwd())
    assert ctx.mask("API_KEY", "abc") == "‹секрет›"
    assert ctx.mask("DATABASE_URL", "postgres://u:pw@db/x") == "postgres://u:***@db/x"


def test_service_in_registry_without_code_yet_is_not_a_problem(tmp_path):
    # сервис описан в «как будет» и записан в реестр, а кода ещё нет: его напишет блок работ
    dst = copy_good(tmp_path)
    registry = dst / "architecture" / "project" / "services.yaml"
    registry.write_text(
        registry.read_text(encoding="utf-8")
        + "\nnotify:\n  kind: service\n  root: src/notify\n  facts: [pytest]\n  tests: [tests]\n",
        encoding="utf-8",
        newline="\n",
    )
    for only_check in (True, False):
        code, problems, lines = run(dst / "architecture", check=only_check)
        assert (code, problems) == (0, 0), lines
        assert "notify: кода ещё нет — папки src/notify нет, вынимать нечего" in lines
    assert not (dst / MD / "ASIS/notify/.facts.json").exists()
