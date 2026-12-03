"""Тесты open.py — «открыть страницу карты».

Зачем. Сессия показывает решающему страницу этой командой: имя, понятое не так, откроет не ту страницу, а
страница, которой нет, должна кончиться словами «собери», а не пустым окном.

Что проверяет. На маленькой карте во временной папке pytest (страницы — пустые файлы на своих местах): --print
для системы, сервиса, процесса, изменения и пути к html; --list — порядок страниц; страницы нет — код 1
и «собери»; имя подходит и сервису, и процессу — код 1; не корень карты — код 2. Браузер тесты не открывают:
webbrowser.open подменён.

Кто пишет: вместе с правкой open.py.

Как прогнать (из корня репо):  python -m pytest architecture/tools/new/tests/test_open.py -q
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import open as open_page  # noqa: E402  (имя модуля — open.py; встроенный open здесь не нужен)

PAGES = (
    "html/ASIS/index.html",
    "html/ASIS/orders/service.html",
    "html/ASIS/web/service.html",
    "html/ASIS/_processes/order-create.html",
    "html/ASIS/_processes/order-delivery.html",
    "html/TOBE/change.html",
    "html/_shared/page.css",
)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Корень маленькой карты с «собранными» страницами."""
    card = (tmp_path / "architecture").resolve()
    (card / "project").mkdir(parents=True)
    (card / "project" / "settings.yaml").write_text("name: Магазин\n", "utf-8")
    registry = "web: {kind: frontend}\norders: {kind: service}\nstock: {code: false}\n"
    (card / "project" / "services.yaml").write_text(registry, "utf-8")
    for rel in PAGES:
        (card / rel).parent.mkdir(parents=True, exist_ok=True)
        (card / rel).write_text("<!doctype html>\n", "utf-8")
    return card


@pytest.fixture
def run(root: Path, capsys: pytest.CaptureFixture):
    """open.py на маленькой карте: (код выхода, напечатанное)."""

    def call(*args: str) -> tuple[int, str]:
        code = open_page.main(["--root", str(root), *args])
        got = capsys.readouterr()
        return code, got.out + got.err

    return call


def test_print_names_the_page(root, run):
    for what, rel in (
        ((), "html/ASIS/index.html"),
        (("orders",), "html/ASIS/orders/service.html"),
        (("order-create",), "html/ASIS/_processes/order-create.html"),
        (("change",), "html/TOBE/change.html"),
        ((str(root / "html" / "ASIS" / "web" / "service.html"),), PAGES[2]),
    ):
        assert run(*what, "--print") == (0, f"{root / rel}\n")


def test_list_goes_in_order_and_opens_nothing(root, run, monkeypatch):
    monkeypatch.setattr(open_page.webbrowser, "open", lambda url: pytest.fail(url))
    code, text = run("--list")
    assert code == 0
    assert text.splitlines() == [
        "  1  html/ASIS/index.html",
        "  2  html/ASIS/web/service.html",
        "  3  html/ASIS/orders/service.html",
        "  4  html/ASIS/_processes/order-create.html",
        "  5  html/ASIS/_processes/order-delivery.html",
        "  6  html/TOBE/change.html",
    ]
    assert run("orders", "--print")[0] == 0  # и --print ничего не открывает


def test_opens_in_browser(root, run, monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr(open_page.webbrowser, "open", opened.append)
    page = root / "html" / "ASIS" / "orders" / "service.html"
    assert run("orders") == (0, f"открыто: {page}\n")
    assert opened == [page.as_uri()]


def test_missing_page_asks_to_build(root, run, monkeypatch):
    monkeypatch.setattr(open_page.webbrowser, "open", lambda url: pytest.fail(url))
    for what in ("stock", "no-such", "change"):
        if what == "change":
            (root / "html" / "TOBE" / "change.html").unlink()
        code, text = run(what)
        assert code == 1
        assert text.startswith("страницы нет: ")
        assert text.endswith("— собери: python architecture/tools/build.py\n")
    code, text = run(str(root / "html" / "nothing.html"), "--print")
    assert code == 1 and "страницы нет" in text


def test_name_of_both_service_and_process_is_ambiguous(root, run):
    twin = root / "html" / "ASIS" / "_processes" / "orders.html"
    twin.write_text("<!doctype html>\n", "utf-8")
    code, text = run("orders", "--print")
    assert code == 1
    assert text.splitlines()[0] == (
        "имя подходит и сервису, и процессу — назови страницу путём:"
    )
    assert str(twin) in text and str(root / "html" / "ASIS" / "orders") in text


def test_not_a_map_root_is_a_wrong_call(tmp_path, capsys):
    assert open_page.main(["--root", str(tmp_path), "--print"]) == 2
    assert "не корень карты" in capsys.readouterr().err


def test_empty_map_lists_nothing(root, run):
    for path in (root / "html").rglob("*.html"):
        path.unlink()
    assert run("--list") == (
        0,
        "страниц нет — собери: python architecture/tools/build.py\n",
    )


def test_runs_as_a_script(root):
    done = subprocess.run(
        [
            sys.executable,
            str(TOOLS / "open.py"),
            "change",
            "--print",
            "--root",
            str(root),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == f"{root / 'html' / 'TOBE' / 'change.html'}\n"
