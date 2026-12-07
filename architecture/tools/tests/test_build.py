"""Тесты build.py — сборщика страниц карты.

Зачем. Страницы и оглавления собираются из md сами; правка сборщика, которая сломала ссылку, потеряла документ
или перестала сходиться с диском, должна быть видна сразу.

Что проверяет.
  На копии образца ../samples/good во временной папке pytest: сборка проходит без ошибок; каждая ссылка собранной
  страницы ведёт на существующую страницу и место на ней (сверка — своим разбором html, не функцией сборщика);
  --check после сборки даёт код 0, после правки md, лишнего файла и правки страницы руками — код 1; каждый документ
  образца стоит хотя бы на одной странице; оглавления md помечены «собрано» и не дают ошибок разбора; на страницах
  стоит собранное по связям, номера стрелок, «продолжает шаг», отметки «было → станет» и состояние описания;
  у объекта — блок с разделами, ключами методов и «в процессах» по методам, место в оглавлениях и на странице
  системы, а в «как будет» — строки «новое», «уходит» и «было».
  На правленых копиях: таблица длиннее двенадцати колонок — блок во всю ширину с поиском; пометки в требованиях —
  «Код начинать нельзя»; ссылка на документ без дома — ошибка сборки, ничего не пишется.
  Без карты: сравнение списков строк для «было → станет», формы слов при числе, сверка ссылок.

Кто пишет: вместе с правкой build.py. В образец и в репо тесты ничего не пишут.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_build.py -q
"""

from __future__ import annotations

import json
import posixpath
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import build  # noqa: E402
import mapdoc  # noqa: E402

SAMPLE = TOOLS / "samples" / "good"


def copy_sample(folder: Path) -> Path:
    """Копия образца (код, требования, карта) без собранного; возвращает корень карты копии."""
    shutil.copytree(SAMPLE, folder, ignore=shutil.ignore_patterns("html", "index.md"))
    return folder / "architecture"


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    """Собранная копия образца: корень карты."""
    root = copy_sample(tmp_path_factory.mktemp("built") / "good")
    assert build.main(["--root", str(root)]) == 0
    return root


@pytest.fixture(scope="module")
def pages(built) -> dict[str, str]:
    """Собранные страницы: путь от html/ → текст."""
    folder = built / "html"
    return {
        path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8")
        for path in folder.rglob("*.html")
    }


class Marks(HTMLParser):
    """Все id и все ссылки страницы."""

    def __init__(self):
        super().__init__()
        self.ids: list[str] = []
        self.refs: list[str] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id":
                self.ids.append(value)
            elif name in ("href", "src") and value is not None:
                self.refs.append(value)


def marks(text: str) -> Marks:
    parser = Marks()
    parser.feed(text)
    return parser


# ─── образец ───────────────────────────────────────────────────────────────────────────────────────


def test_sample_builds_all_pages(built, pages):
    assert sorted(pages) == [
        "ASIS/_processes/order-create.html",
        "ASIS/_processes/order-delivery.html",
        "ASIS/catalog/service.html",
        "ASIS/delivery/service.html",
        "ASIS/index.html",
        "ASIS/orders/service.html",
        "ASIS/shared-money/service.html",
        "ASIS/stock/service.html",
        "ASIS/web/service.html",
        "TOBE/change.html",
    ]
    shared = sorted(p.name for p in (built / "html" / "_shared").iterdir())
    assert shared == ["keys.js", "page.css", "page.js"]
    for name in ("page.css", "page.js"):
        ours = (TOOLS / "pages" / name).read_text(encoding="utf-8")
        assert (built / "html" / "_shared" / name).read_text(encoding="utf-8") == ours


def test_sample_has_no_build_errors():
    site = build.Site(mapdoc.load(SAMPLE / "architecture"))
    files = site.build()
    assert site.errors == []
    assert build.check_links(files) == []


def test_every_link_leads_to_a_page_and_a_place(built, pages):
    found = {path: marks(text) for path, text in pages.items()}
    files = {
        p.relative_to(built / "html").as_posix() for p in (built / "html").rglob("*")
    }
    checked = 0
    for path, page in found.items():
        assert len(page.ids) == len(set(page.ids)), f"{path}: id повторяется"
        for ref in page.refs:
            if re.match(r"^[a-z][a-z0-9+.-]*:", ref):
                continue
            file, _, frag = ref.partition("#")
            aim = posixpath.normpath(posixpath.join(posixpath.dirname(path), file))
            aim = aim if file else path
            assert aim in files, f"{path}: ссылка {ref} — страницы нет"
            if frag and aim in found:
                assert frag in found[aim].ids, f"{path}: ссылка {ref} — места нет"
            checked += 1
    assert checked > 500


def test_check_is_clean_after_build_and_sees_changes(tmp_path, capsys):
    root = copy_sample(tmp_path / "good")
    assert build.main(["--root", str(root), "--check"]) == 1  # ещё не собрано
    assert not (root / "html").exists()
    assert build.main(["--root", str(root)]) == 0
    assert build.main(["--root", str(root), "--check"]) == 0
    assert (
        build.main(["--root", str(root)]) == 0
    )  # вторая сборка читает и собранные оглавления
    assert build.main(["--root", str(root), "--check"]) == 0
    capsys.readouterr()

    doc = root / "md" / "ASIS" / "orders" / "methods" / "orders-get.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace("Отдаёт заказ", "Возвращает заказ"),
        encoding="utf-8",
    )
    assert build.main(["--root", str(root), "--check"]) == 1
    out = capsys.readouterr().out
    assert "html/ASIS/orders/service.html · отличается от свежего" in out
    assert "md/ASIS/orders/index.md · отличается от свежего" in out
    assert "html/ASIS/web/service.html" not in out
    assert build.main(["--root", str(root)]) == 0
    assert build.main(["--root", str(root), "--check"]) == 0

    stray = root / "html" / "ASIS" / "old" / "service.html"
    stray.parent.mkdir()
    stray.write_text("<p>старое</p>", encoding="utf-8")
    page = root / "html" / "ASIS" / "index.html"
    page.write_text(
        page.read_text(encoding="utf-8") + "<!-- правка руками -->", encoding="utf-8"
    )
    capsys.readouterr()
    assert build.main(["--root", str(root), "--check"]) == 1
    out = capsys.readouterr().out
    assert "html/ASIS/old/service.html · лишний файл" in out
    assert "html/ASIS/index.html · отличается от свежего" in out
    assert stray.exists()  # --check ничего не пишет и не убирает
    assert build.main(["--root", str(root)]) == 0
    assert not stray.exists()
    assert build.main(["--root", str(root), "--check"]) == 0


def test_check_survives_windows_line_ends(tmp_path):
    root = copy_sample(tmp_path / "good")
    assert build.main(["--root", str(root)]) == 0
    page = root / "html" / "ASIS" / "index.html"
    page.write_bytes(page.read_bytes().replace(b"\n", b"\r\n"))
    assert build.main(["--root", str(root), "--check"]) == 0


def test_every_document_stands_on_a_page(built, pages):
    model = mapdoc.load(built)
    site = build.Site(model)
    site.build()
    assert site.errors == []
    assert set(model.docs) == set(site.placed)
    for doc in model.docs.values():
        if (
            doc.world != "ASIS"
            or not doc.service
            or doc.type in ("сервис", "оглавление")
        ):
            continue
        home = pages[f"ASIS/{doc.service}/service.html"]
        assert f'id="{build.block_id(doc.rel)}"' in home, doc.path
        assert f"md/{doc.path}" in home, doc.path
    change = pages["TOBE/change.html"]
    for doc in model.docs.values():
        if doc.world == "TOBE":
            assert f"md/{doc.path}" in change, doc.path


def test_generated_indexes(built):
    system = (built / "md" / "ASIS" / "index.md").read_text(encoding="utf-8")
    assert system.startswith(build.MARK + "\n# Магазин\n")
    for line in (
        "- [orders](orders/service.md) — Сервис заказов. · методов 2 · экранов 0 · хранилищ 1 · проблем 1",
        "- [shared-money](shared-money/service.md) — Общий пакет денег. · функций 1 · подключают: orders",
        "### Заказы",
        "- [Создание заказа](_processes/order-create.md) — человек, web, orders, платёжный шлюз"
        " · этапов 2 · стрелок 6 · работает",
        "- платёжный шлюз — зовёт [orders](orders/links/payments.md)",
    ):
        assert line in system.split("\n"), line
    assert "- высокая · [Оплата не повторяется" in system
    orders = (built / "md" / "ASIS" / "orders" / "index.md").read_text(encoding="utf-8")
    assert orders.startswith(
        build.MARK + "\n# orders — оглавление\n\nСервис заказов.\n"
    )
    assert (
        "- [POST /api/v1/orders](methods/orders-create.md) — Создаёт заказ и сразу списывает за него деньги."
        " · в процессах: Создание заказа"
    ) in orders.split("\n")
    assert [line for line in orders.split("\n") if line.startswith("## ")] == [
        "## Связи",
        "## Методы",
        "## Хранилища",
        "## Фоновая работа",
        "## Настройки",
        "## Проблемы",
        "## Срезы",
    ]
    model = mapdoc.load(built)
    assert model.errors == []
    assert model.docs["ASIS/orders/index.md"].type == "оглавление"
    broken = [ln for doc in model.docs.values() for ln in doc.links if ln.problem]
    assert broken == []


def test_service_page_blocks_and_collected(pages):
    page = pages["ASIS/orders/service.html"]
    assert [m for m in re.findall(r'<section class="sec" id="([a-z]+)"', page)] == [
        "links",
        "methods",
        "storage",
        "jobs",
        "settings",
        "problems",
        "processes",
    ]
    for kind in ("link", "method", "storage", "job", "settings", "problem", "cut"):
        assert f'data-type="{kind}"' in page, kind
    assert "Кто зовёт orders и кого зовёт он" in page
    assert '<span class="lbl">кто зовёт</span>' in page
    assert '<span class="lbl">как работает</span>' in page
    assert '<span class="lbl">пишут</span>' in page
    assert '<span class="lbl">читают</span>' in page
    assert '<span class="lbl">где видна</span>' in page
    assert '<span class="lbl">в процессах</span>' in page
    # ссылка md на md стала ссылкой на страницу-дом с якорем блока; на свой блок — якорем этой страницы
    assert (
        'href="../shared-money/service.html#d-shared-money-exports-sum-items"' in page
    )
    assert 'href="#d-orders-settings--max_items" data-ref="d-orders-settings"' in page
    assert 'href="../_processes/order-create.html#a-charge"' in page
    assert 'data-copy="architecture/md/ASIS/orders/storage/orders.md"' in page
    package = pages["ASIS/shared-money/service.html"]
    assert 'data-type="export"' in package and "Кто подключает" in package
    assert (
        'class="scheme"' not in package
    )  # пакет по сети никого не зовёт: схемы связей нет
    web = pages["ASIS/web/service.html"]
    assert 'data-type="screen"' in web and 'id="proxy"' in web


def test_object_block_and_lists(built, pages):
    page = pages["ASIS/stock/service.html"]
    sections = re.findall(r'<section class="sec" id="([a-z]+)"', page)
    assert sections[0] == "objects"
    block = re.search(
        r'<article class="blk wide" id="d-stock-objects-picks" data-type="object".*?</article>',
        page,
    ).group(0)
    assert re.findall(r"<h4>(?:<span[^>]*>[^<]*</span>)?([^<]+)</h4>", block) == [
        "Свойства",
        "Переходы",
        "Действия",
        "Где видно",
    ]
    assert '<span class="chip">new</span> <span class="chip">picked</span>' in block
    # итог действия — ключ метода на блок этой же страницы; действия, которого нет, — «нет»
    assert (
        'href="#d-stock-methods-picks-done" data-ref="d-stock-methods-picks-done"'
        in block
    )
    assert '<td class="req"><span class="verb">DELETE</span>' in block
    assert block.count(f'<span class="lbl">{mapdoc.NOTHING}</span>') == 3
    assert 'href="#d-stock-storage-picks"' in block
    assert 'href="../web/service.html#d-web-pages-picking"' in block
    # в процессах — по методам действий: стрелки в порядке процесса
    procs = re.search(r'<span class="lbl">в процессах</span>(.*?)</div>', block).group(
        1
    )
    assert "Доставка оплаченного заказа" in procs
    assert re.findall(r">(\d\.\d)</a>", procs) == ["1.3", "2.1", "2.4", "3.1"]
    catalog = pages["ASIS/catalog/service.html"]
    products = re.search(
        r'id="d-catalog-objects-products".*?</article>', catalog
    ).group(0)
    assert products.count('<p class="none">нет</p>') == 2
    # оглавления md и страница системы
    system = (
        (built / "md" / "ASIS" / "index.md").read_text(encoding="utf-8").split("\n")
    )
    at = system.index("## Объекты")
    assert system[at - 4] == "## Пакеты" and system[at + 5] == "## Процессы"
    assert system[at + 3] == (
        "- [picks](stock/objects/picks.md) — Задание на сборку оплаченного заказа: что"
        " собрать, сколько это весит и собран ли заказ. · stock · в процессах: Доставка"
        " оплаченного заказа"
    )
    stock = (built / "md" / "ASIS" / "stock" / "index.md").read_text(encoding="utf-8")
    heads = [line for line in stock.split("\n") if line.startswith("## ")]
    assert heads[0] == "## Объекты"
    assert "- [picks](objects/picks.md) — Задание на сборку" in stock
    index = pages["ASIS/index.html"]
    table = re.search(
        r'<section class="list-sec" id="objects".*?</section>', index
    ).group(0)
    assert "2 объекта" in table and table.count("<tr>") == 3
    assert 'href="stock/service.html#d-stock-objects-picks"' in table


def test_object_on_change_page_shows_was(tmp_path):
    root = copy_sample(tmp_path / "good")
    asis = root / "md" / "ASIS" / "stock" / "objects" / "picks.md"
    text = asis.read_text(encoding="utf-8")
    text = text.replace("«new» / «picked».", "«new» / «picked» / «lost».")
    text = text.replace(
        "— собрать — кладовщик\n",
        "— собрать — кладовщик\n- `status`: «new» → «lost» — потерять — кладовщик\n",
    )
    text = text.replace(
        "`DELETE /api/v1/picks/{pick_id}` — никто",
        "`DELETE /api/v1/picks/{pick_id}` — кладовщик",
    )
    gone = next(line for line in text.split("\n") if line.startswith("- `picked_at`"))
    text = text.replace(gone + "\n", "")
    tobe = root / "md" / "TOBE" / "stock" / "objects" / "picks.md"
    tobe.parent.mkdir(parents=True)
    tobe.write_text(text, encoding="utf-8")
    block = root / "md" / "TOBE" / "blocks" / "b2.md"
    block.write_text(
        block.read_text(encoding="utf-8").replace(
            "Документы: ", "Документы: [picks](../stock/objects/picks.md) · ", 1
        ),
        encoding="utf-8",
    )
    assert build.main(["--root", str(root)]) == 0
    page = (root / "html" / "TOBE" / "change.html").read_text(encoding="utf-8")
    found = re.search(
        r'id="d-stock-objects-picks" data-type="object" data-state="changes".*?</article>',
        page,
    ).group(0)
    assert '<tr data-state="gone"><td class="m">' in found
    assert '<td class="c gone-t">picked_at</td>' in found
    assert (
        '<tr data-state="new"><td class="m"><span class="chg" data-state="new">'
        in found
    )
    # «было» — пункт без «- » в начале
    assert '<span class="lbl">было:</span>удалить — <code>DELETE' in found
    assert '<span class="lbl">было:</span>- ' not in found


def test_process_page_lanes_arrows_and_steps(pages):
    page = pages["ASIS/_processes/order-delivery.html"]
    assert '<html lang="ru" style="--lanes: 8">' in page
    lanes = re.search(r'<div class="lanes" aria-hidden="true">(.*?)</div>', page).group(
        1
    )
    assert lanes.count("<span") == 8
    numbers = re.findall(
        r'<div class="arrow-h"><span class="num">([\d.]+)</span>', page
    )
    assert numbers == [
        "1.1",
        "1.2",
        "1.3",
        "1.4",
        "1.5",
        "2.1",
        "2.2",
        "2.3",
        "2.4",
        "3.1",
        "3.2",
        "3.3",
    ]
    assert "продолжает шаг «Берёт оплаченные заказы» — стрелка" in page
    assert 'data-mode="brief"' in page and 'class="ref"' in page
    assert 'id="sec-related"' in page
    create = pages["ASIS/_processes/order-create.html"]
    assert '<html lang="ru" style="--lanes: 4">' in create
    assert '<span class="wire self" style="--a:2; --span:0">' in create
    assert '<span class="wire back" style="--a:0; --span:1">' in create
    assert 'id="s-orders-processes-order-create--charge"' in create
    # ключ в шаге ведёт на блок справочника этой же страницы
    assert (
        'href="#d-orders-storage-orders--status" data-ref="d-orders-storage-orders"'
        in create
    )
    assert create.count('data-type="settings"') == 1
    assert "Показаны" in create  # настройки — только те, на которые ссылается процесс


def test_system_page_board_and_lists(pages):
    page = pages["ASIS/index.html"]
    nodes = re.findall(r'<svg class="n" data-n="([^"]+)"', page)
    assert nodes == [
        "human",
        "web",
        "orders",
        "shared-money",
        "catalog",
        "stock",
        "delivery",
        "ext-1",
        "ext-2",
    ]
    edges = set(re.findall(r'<g data-kind="\w+" data-e="([^"]+)"', page))
    assert edges == {
        "human--web",
        "web--orders",
        "web--stock",
        "orders--ext-1",
        "orders--shared-money",
        "stock--catalog",
        "delivery--orders",
        "delivery--stock",
        "delivery--ext-2",
    }
    proc = re.search(
        r'data-proc="order-create" data-nodes="([^"]*)" data-edges="([^"]*)"', page
    )
    assert proc.group(1).split() == ["human", "web", "orders", "ext-1", "shared-money"]
    assert set(proc.group(2).split()) == {
        "human--web",
        "web--orders",
        "orders--ext-1",
        "orders--shared-money",
    }
    assert 'class="svc-table"' in page and 'id="providers"' in page
    assert 'href="../TOBE/change.html">как будет</a>' in page


def test_change_page_states_and_was(pages):
    page = pages["TOBE/change.html"]
    assert (
        '<span class="st" data-state="approved">' in page
        and "Описание утверждено" in page
    )
    assert "Код начинать нельзя" not in page
    assert "Готово 1 из 2 блоков" in page
    assert (
        page.count('<li class="dec"') == 2
        and 'data-state="decided">решено</span>' in page
    )
    assert (
        "«Если шлюз не ответил — повторить, но так, чтобы деньги не списались дважды»"
        in page
    )
    assert 'id="b1" data-type="block" data-state="done"' in page
    assert 'id="b2" data-type="block" data-state="waiting"' in page
    assert page.count('<section class="wave"') == 2
    # документ изменения — в вёрстке своего типа, с отметкой и строкой «было»
    assert re.search(
        r'id="d-orders-jobs-settle" data-type="job" data-state="new"', page
    )
    assert re.search(
        r'id="d-orders-methods-orders-create" data-type="method" data-state="changes"',
        page,
    )
    assert re.search(
        r'id="d-orders-problems-no-retry" data-type="problem" data-state="gone"', page
    )
    assert "Почему уходит" in page
    row = re.search(r'<tr data-state="changes">.*?PAYMENT_FAILED.*?</tr>', page).group(
        0
    )
    assert '<span class="lbl">было:</span>платёжный шлюз не ответил или отказал' in row
    assert re.search(
        r'<tr data-state="new"><td class="m"><span class="chg" data-state="new">новое</span></td>'
        r'<td class="c">202</td>',
        page,
    )
    assert 'id="d-_processes-order-create--a-settle" data-state="new"' in page.replace(
        ' data-kind="external" data-state="new" id="d-_processes-order-create--a-settle"',
        ' id="d-_processes-order-create--a-settle" data-state="new"',
    )
    assert (
        '<span class="chg" data-state="gone">уходит</span><span class="gone-t">проблема'
        in page
    )
    assert 'href="../ASIS/index.html">как есть</a>' in page


# ─── правленые копии ───────────────────────────────────────────────────────────────────────────────


def test_long_table_is_wide_with_search(tmp_path):
    root = copy_sample(tmp_path / "good")
    columns = [
        {"name": f"col_{i:02d}", "type": "integer", "comment": f"счётчик {i}"}
        for i in range(1, 15)
    ]
    columns += [
        {"name": "status", "type": "text"},
        {"name": "amount", "type": "numeric"},
    ]
    facts = {
        "service": "orders",
        "postgres": {"tables": [{"name": "orders", "columns": columns}]},
    }
    facts["fastapi-openapi"] = {
        "methods": [
            {
                "method": "POST",
                "path": "/api/v1/orders",
                "request": [{"name": "customer"}],
                "response": [{"name": "id"}],
            }
        ]
    }
    facts["pydantic-settings"] = {
        "settings": [{"name": "PAYMENTS_API_KEY", "secret": True}]
    }
    (root / "md" / "ASIS" / "orders" / ".facts.json").write_text(
        json.dumps(facts, ensure_ascii=False), encoding="utf-8"
    )
    assert build.main(["--root", str(root)]) == 0
    page = (root / "html" / "ASIS" / "orders" / "service.html").read_text(
        encoding="utf-8"
    )
    block = re.search(
        r'<article class="blk wide" id="d-orders-storage-orders".*?</article>', page
    ).group(0)
    assert "хранилище · таблица · 17 колонок" in block
    assert 'class="colbar"' in block and "показать все 17" in block
    assert block.count('<div class="cr"') == 17 and block.count(" hidden>") == 5
    assert '<div class="cr" id="d-orders-storage-orders--status" hidden>' in block
    assert '<span class="t">integer</span><span>счётчик 1</span>' in block
    assert '<span class="lbl">запрос</span><span class="mono">customer</span>' in page
    assert "секрет, значение не показывается" in page
    # двенадцать и меньше — обычная таблица
    web = (root / "html" / "ASIS" / "web" / "service.html").read_text(encoding="utf-8")
    assert "colbar" not in web


def test_open_questions_close_the_gate(tmp_path):
    root = copy_sample(tmp_path / "good")
    reqs = root.parent / "_backlog" / "payment-retry" / "README.md"
    text = reqs.read_text(encoding="utf-8")
    text = text.replace(
        "- **Покупатель ждёт оплату на экране** {#d-poll}",
        "- (не согласовано) **Покупатель ждёт оплату на экране** {#d-poll}",
    )
    text += "\n- (открыто) **Сколько помнить заказ** {#d-keep}\n  - до оплаты. Цена: номер лежит в браузере\n  - сутки\n"
    reqs.write_text(text, encoding="utf-8")
    assert build.main(["--root", str(root)]) == 0
    page = (root / "html" / "TOBE" / "change.html").read_text(encoding="utf-8")
    assert (
        'data-state="hold">Код начинать нельзя</span>: <a href="#decisions">2 вопроса владельцу</a>'
        in page
    )
    assert "Описание утверждено</span>" not in page.split('class="legend"')[0]
    assert 'data-state="unagreed">не согласовано</span>' in page
    assert "начнётся после «да» на описание" in page


def test_question_in_task_folder_closes_the_gate(tmp_path):
    """Требования — файл по полю «Требования:» и md папки задачи рядом; слова о пометках — не вопросы."""
    root = copy_sample(tmp_path / "good")
    notes = root.parent / "_backlog" / "payment-retry" / "notes.md"
    notes.parent.mkdir(exist_ok=True)
    notes.write_text(
        "# Заметки\n\n- (открыто) Вернуть деньги сразу или по заявке\n"
        "- слово о пометке «(открыто)», `(не согласовано)` и **(открыто)** — не вопрос\n"
        "```\n- (открыто) пример в ограде\n```\n",
        encoding="utf-8",
    )
    assert build.main(["--root", str(root)]) == 0
    page = (root / "html" / "TOBE" / "change.html").read_text(encoding="utf-8")
    assert (
        'data-state="hold">Код начинать нельзя</span>: <a href="#decisions">1 вопрос владельцу</a>'
        in page
    )
    # пункт решения читается из того файла набора, на который ведёт ссылка раздела «Решения»
    notes.write_text(
        "# Заметки\n\n- (не согласовано) **Возврат денег по заявке** {#d-refund}"
        " (сессия): покупатель пишет заявку.\n",
        encoding="utf-8",
    )
    change = root / "md" / "TOBE" / "change.md"
    change.write_text(
        change.read_text(encoding="utf-8").replace(
            "\n## Уходят",
            "- [возврат по заявке](../../../_backlog/payment-retry/notes.md#d-refund)\n\n## Уходят",
        ),
        encoding="utf-8",
    )
    assert build.main(["--root", str(root)]) == 0
    page = (root / "html" / "TOBE" / "change.html").read_text(encoding="utf-8")
    assert "<h3>Возврат денег по заявке</h3>" in page
    assert (
        page.count('data-state="unagreed">не согласовано</span>') == 2
    )  # пункт и легенда
    assert "_backlog/payment-retry/notes.md#d-refund" in page


def test_review_stands_next_to_approved(tmp_path, pages):
    """Поле «Ревью:» change.md — рядом с «Описание утверждено», если оно есть; поля «PR:» больше нет."""
    assert '<span class="lbl">Ревью</span>' not in pages["TOBE/change.html"]
    root = copy_sample(tmp_path / "good")
    change = root / "md" / "TOBE" / "change.md"
    approved = "Описание утверждено: 2026-10-20 · `7c1e4d2` · «да, делаем так»\n"
    text = change.read_text(encoding="utf-8")
    assert approved in text
    review = "Ревью: 2026-10-23 · чиним два замечания из пяти\n"
    change.write_text(text.replace(approved, approved + review), encoding="utf-8")
    assert build.main(["--root", str(root)]) == 0
    model = mapdoc.load(root)
    assert [e for e in model.errors if "change.md" in e] == []
    page = (root / "html" / "TOBE" / "change.html").read_text(encoding="utf-8")
    head = page.split('class="legend"')[0]
    at = head.index("Описание утверждено</span>")
    assert (
        '<div><span class="lbl">Ревью</span> 2026-10-23 · чиним два замечания из пяти</div>'
        in head[at:]
    )
    assert '<span class="lbl">PR</span>' not in page


def test_link_to_a_document_without_home_fails(tmp_path, capsys):
    root = copy_sample(tmp_path / "good")
    lost = root / "md" / "ASIS" / "ghost" / "storage" / "things.md"
    lost.parent.mkdir(parents=True)
    lost.write_text("# things\n\nВещи.\n\nВид: таблица\n", encoding="utf-8")
    doc = root / "md" / "ASIS" / "orders" / "methods" / "orders-get.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "Читает: [orders]",
            "Читает: [things](../../ghost/storage/things.md) · [orders]",
        ),
        encoding="utf-8",
    )
    assert build.main(["--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "md/ASIS/ghost/storage/things.md · у документа нет дома" in err
    assert (
        "md/ASIS/ghost/storage/things.md · документ не стоит ни на одной странице"
        in err
    )
    assert not (root / "html").exists()  # при ошибках ничего не пишется


def test_broken_link_fails(tmp_path, capsys):
    root = copy_sample(tmp_path / "good")
    doc = root / "md" / "ASIS" / "orders" / "jobs" / "close-stale.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "settings.md#stale", "settings.md#nope"
        ),
        encoding="utf-8",
    )
    assert build.main(["--root", str(root)]) == 1
    assert "в md/ASIS/orders/settings.md нет якоря #nope" in capsys.readouterr().err


def test_no_change_no_change_page(tmp_path):
    root = copy_sample(tmp_path / "good")
    shutil.rmtree(root / "md" / "TOBE")
    assert build.main(["--root", str(root)]) == 0
    assert not (root / "html" / "TOBE").exists()
    page = (root / "html" / "ASIS" / "index.html").read_text(encoding="utf-8")
    assert '<span class="off" title="изменения сейчас нет">как будет</span>' in page
    assert "Идёт изменение" not in page


def test_foreign_html_folder_is_not_cleaned(tmp_path):
    root = copy_sample(tmp_path / "good")
    alien = root / "html" / "report.html"
    alien.parent.mkdir()
    alien.write_text("<p>не наше</p>", encoding="utf-8")
    assert build.main(["--root", str(root)]) == 0
    assert alien.exists()  # папку собирали не мы: чужое не трогаем
    assert build.main(["--root", str(root)]) == 0
    assert not alien.exists()  # теперь папка наша: лишнее убирается


def test_empty_and_tiny_maps_build(tmp_path):
    root = tmp_path / "map"
    (root / "md" / "ASIS").mkdir(parents=True)
    (root / "project").mkdir()
    (root / "project" / "settings.yaml").write_text("name: Лавка\n", encoding="utf-8")
    (root / "project" / "services.yaml").write_text("{}\n", encoding="utf-8")
    assert build.main(["--root", str(root)]) == 0  # пустая карта: одна страница системы
    page = (root / "html" / "ASIS" / "index.html").read_text(encoding="utf-8")
    assert "В карте пока нет сервисов." in page and "0 сервисов" in page
    shop = root / "md" / "ASIS" / "shop"
    (shop / "storage").mkdir(parents=True)
    (shop / "service.md").write_text(
        "# shop\n\nЛавка. Продаёт вещи.\n", encoding="utf-8"
    )
    (shop / "storage" / "items.md").write_text(
        "# items\n\nВещи лавки: смотри [лавку](../service.md).\n\nВид: таблица\n",
        encoding="utf-8",
    )
    assert (
        build.main(["--root", str(root)]) == 0
    )  # сервис без процессов, связей и реестра
    assert build.main(["--root", str(root), "--check"]) == 0
    page = (root / "html" / "ASIS" / "shop" / "service.html").read_text(
        encoding="utf-8"
    )
    assert 'id="d-shop-storage-items"' in page and 'href="service.html"' in page
    index = (root / "md" / "ASIS" / "shop" / "index.md").read_text(encoding="utf-8")
    assert "- [items](storage/items.md) — Вещи лавки: смотри лавку." in index


def test_exit_code_without_map(tmp_path, capsys):
    assert build.main(["--root", str(tmp_path)]) == 2
    assert "нет папки md/" in capsys.readouterr().err


# ─── без карты ─────────────────────────────────────────────────────────────────────────────────────


def test_pair_marks_new_changed_and_gone():
    old = ["422 `A` — много", "502 `B` — шлюз не ответил или отказал", "404 `C` — нет"]
    new = ["202 — принято", "422 `A` — много", "502 `B` — шлюз отказал"]
    got = build.pair(new, old, keyed=True, least=0.6)
    assert [(text, mark.state, mark.was) for text, mark in got] == [
        ("202 — принято", "new", ""),
        ("422 `A` — много", "", ""),
        ("502 `B` — шлюз отказал", "changes", "шлюз не ответил или отказал"),
        ("404 `C` — нет", "gone", ""),
    ]
    longer = build.pair(
        ["нажать «Оформить»; потом ждать"], ["нажать «Оформить»"], keyed=True, least=0.6
    )
    assert [(mark.state, mark.was) for _, mark in longer] == [
        ("changes", "нажать «Оформить»")
    ]
    lines = build.pair(
        ["Совсем другой абзац."], ["Прежний текст."], keyed=False, least=0.35
    )
    assert [(mark.state, mark.was) for _, mark in lines] == [
        ("changes", "Прежний текст.")
    ]


def test_plural_and_ids():
    assert [build.count(n, "стрелка") for n in (1, 2, 5, 11, 21, 112)] == [
        "1 стрелка",
        "2 стрелки",
        "5 стрелок",
        "11 стрелок",
        "21 стрелка",
        "112 стрелок",
    ]
    assert build.block_id("orders/storage/orders.md") == "d-orders-storage-orders"
    assert build.spot_id("d-x", "status") == "d-x--status"
    assert build.block_no("b12") == "Б12"


def test_check_links_names_dead_ends():
    files = {
        "html/a.html": '<a id="x" href="b.html#there">1</a><a id="x" href="#nope">2</a><a href="c.html">3</a>',
        "html/b.html": '<p id="there"></p><a href="https://example.com/">4</a>',
    }
    assert build.check_links(files) == [
        "html/a.html · id «x» стоит на странице дважды",
        "html/a.html · ссылка «#nope»: на странице html/a.html нет места #nope",
        "html/a.html · ссылка «c.html»: страницы html/c.html нет",
    ]
