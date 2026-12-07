"""Тесты mapdoc.py — модели документов карты.

Зачем. Сборщик страниц, проверка и команды стоят на этой модели: правка разбора, которая поменяла типы, ссылки
или связи, должна быть видна сразу.

Что проверяет.
  На образце ../samples/good/architecture: все документы разбираются без ошибок разбора; точные проверки —
  только по документам первой половины образца (список FIRST): типы, поля и разделы, обрабатывающие шаги метода,
  кто пишет колонку, участники и стрелки процесса, кто зовёт метод через связь, сверка ссылок с целями.
  Остальные документы образца дописываются отдельно: связи считаются только от документов из FIRST, а ссылка
  на документ не из FIRST, которого ещё нет, пропускается.
  На шаблонах (папку даёт mapdoc.templates_dir): таблица типов TYPES совпадает с шаблонами — пути, поля,
  обязательное, разделы.
  Объект: разбор документа образца (свойства, переходы, действия со ссылками на методы, где видно, разделы «нет»),
  участие в процессах через методы его действий, разбор пунктов по одному и строки, которые разбор не понял.
  На маленьких картах во временной папке pytest: «как будет» (новые, изменённые, уходящие, блоки и волны, блок
  без «Документы:»), битые документы, сверка ссылок, командная строка.
  Требования изменения: каждое правило пометок (открыто) и (не согласовано) — номер строки и текст, обе в строке,
  ограды, кавычки, обратные кавычки, жирное; из каких файлов состоит набор требований; пометки по всему набору
  с именем файла.

Кто пишет: вместе с правкой mapdoc.py. В репо тесты ничего не пишут.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests -q
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import mapdoc  # noqa: E402

SAMPLE = TOOLS / "samples" / "good" / "architecture"
TEMPLATES = mapdoc.templates_dir()

# Первая половина образца: путь в мире ASIS → тип. Точные проверки — только по этим документам.
FIRST = {
    "_processes/order-create.md": "процесс",
    "orders/service.md": "сервис",
    "orders/links/payments.md": "связь",
    "orders/methods/orders-create.md": "метод",
    "orders/methods/orders-get.md": "метод",
    "orders/jobs/close-stale.md": "фоновая работа",
    "orders/storage/orders.md": "хранилище",
    "orders/settings.md": "настройки",
    "orders/problems/no-retry.md": "проблема",
    "orders/processes/order-create.md": "срез",
    "web/service.md": "сервис",
    "web/links/orders.md": "связь",
    "web/pages/orders.md": "экран",
    "web/storage/cart.md": "хранилище",
    "web/processes/order-create.md": "срез",
    "shared-money/service.md": "сервис",
    "shared-money/exports/sum-items.md": "функция пакета",
}


@pytest.fixture(scope="module")
def model() -> mapdoc.Model:
    return mapdoc.load(SAMPLE)


def first(found: list[mapdoc.Link]) -> list[mapdoc.Link]:
    """Только ссылки, которые стоят в документах первой половины образца."""
    return [ln for ln in found if ln.doc.removeprefix("ASIS/") in FIRST]


def spot(found: list[mapdoc.Link]) -> list[tuple[str, str]]:
    """Откуда ссылки: (документ, якорь раздела)."""
    return [(ln.doc, ln.anchor) for ln in found]


# ─── образец ───────────────────────────────────────────────────────────────────────────────────────


def test_sample_parses_without_errors(model):
    assert model.errors == []
    assert len(model.docs) >= len(FIRST)
    for doc in model.docs.values():
        assert doc.type, doc.path
        assert doc.title, doc.path


def test_registry_and_settings(model):
    assert model.repo == SAMPLE.parent
    assert model.services["orders"]["kind"] == "service"
    assert model.services["shared-money"]["root"] == "shared/money"
    assert model.settings["name"] == "Магазин"
    assert model.settings["providers"]["payments"] == "платёжный шлюз"


def test_first_half_types(model):
    got = {rel: model.docs[f"ASIS/{rel}"].type for rel in FIRST}
    assert got == FIRST
    assert model.docs["ASIS/orders/methods/orders-create.md"].service == "orders"
    assert model.docs["ASIS/orders/methods/orders-create.md"].name == "orders-create"
    assert model.docs["ASIS/_processes/order-create.md"].service == ""


def test_method_document_parts(model):
    doc = model.docs["ASIS/orders/methods/orders-create.md"]
    assert doc.world == "ASIS"
    assert doc.title == "POST /api/v1/orders"
    assert doc.paragraph == "Создаёт заказ и сразу списывает за него деньги."
    assert doc.phrase == doc.paragraph
    assert [f.name for f in doc.top.fields] == ["Группа", "Ошибки", "Доступ", "Код"]
    assert doc.top.value("Группа") == "Заказы"
    errors = doc.top.get("Ошибки")
    assert errors.value == "" and len(errors.items) == 2
    assert errors.items[0].startswith("422 `TOO_MANY_ITEMS`")
    assert doc.sections == []
    code = doc.top.code
    assert [(c.path, c.name) for c in code] == [
        ("src/orders/orders/api.py", "post_order")
    ]
    # ссылка из пункта списка под полем — в этом поле, указателем
    (link,) = doc.links
    assert (link.place, link.field, link.kind) == ("поле", "Ошибки", "указатель")
    assert (link.to_path, link.to_anchor) == ("orders/settings.md", "max_items")
    assert (link.found, link.problem) == ("ASIS/orders/settings.md", "")


def test_sections_fields_and_phrase(model):
    storage = model.docs["ASIS/orders/storage/orders.md"]
    assert storage.phrase == "Заказы: кто заказал, сумма, статус и когда оплачен."
    assert [f.name for f in storage.top.fields] == ["Вид", "Единицы", "Код"]
    assert [(s.level, s.title, s.anchor, s.kind) for s in storage.sections] == [
        (2, "status", "status", "колонка"),
        (2, "paid_at", "paid_at", "колонка"),
    ]
    paid_at = storage.section("paid_at")
    assert [f.name for f in paid_at.fields] == ["Хранится", "Означает", "Пример", "Код"]
    assert paid_at.value("Хранится") == "момент в UTC"
    assert storage.section("status").text[0].startswith("Не просто «оплачен или нет».")

    service = model.docs["ASIS/orders/service.md"]
    assert service.phrase == "Сервис заказов."
    built = service.sections[0]
    assert (built.title, built.kind, built.anchor) == ("Как устроен", "Как устроен", "")
    assert [(c.path, c.name) for c in built.code] == [
        ("src/orders/orders/api.py", "router"),
        ("src/orders/orders/db.py", ""),
    ]

    settings = model.docs["ASIS/orders/settings.md"]
    assert settings.paragraph == ""
    max_items = settings.section("max_items")
    assert (max_items.level, max_items.kind) == (3, "число из кода")
    assert settings.sections[max_items.parent].title == "Зашито в коде"
    assert max_items.value("Значение") == "50 позиций"
    assert settings.section("database_url").kind == "настройка"

    problem = model.docs["ASIS/orders/problems/no-retry.md"]
    assert [f.name for f in problem.top.fields] == ["Важность", "Проверено", "Код"]
    assert problem.paragraph.startswith("Шлюз может списать деньги")
    assert problem.phrase.endswith("(../settings.md#_payments_timeout).")

    proxy = model.docs["ASIS/web/service.md"].sections[1].tables[0]
    assert tuple(proxy.columns) == mapdoc.PROXY_COLUMNS
    assert proxy.rows[0]["префикс"] == "`/api/v1/orders`"


def test_code_refs_of_first_half_point_to_files(model):
    found = [(d, p, r) for d, p, r in mapdoc.code_refs(model) if d.rel in FIRST]
    assert len(found) >= 25
    for doc, part, ref in found:
        assert part.live == [], doc.rel
        assert (model.repo / ref.path).is_file(), (doc.rel, ref.path)
    submit = model.docs["ASIS/web/processes/order-create.md"].section("submit")
    assert [(ref.path, ref.name) for ref in submit.code] == [
        ("src/web/src/pages/OrdersPage.tsx", "OrdersPage.submit"),
        ("src/web/src/api.ts", "createOrder"),
    ]
    in_step = [ref for doc, part, ref in found if part is submit]
    assert in_step == submit.code


def test_method_has_three_handling_steps(model):
    found = first(mapdoc.handlers(model, "orders/methods/orders-create.md"))
    slice_path = "ASIS/orders/processes/order-create.md"
    assert spot(found) == [
        (slice_path, "accept"),
        (slice_path, "row"),
        (slice_path, "charge"),
    ]
    assert {mapdoc.source(model, ln)[1].kind for ln in found} == {"шаг"}
    # у метода без шагов обрабатывающих нет, у экрана — два шага web
    assert mapdoc.handlers(model, "orders/methods/orders-get.md") == []
    page = first(mapdoc.handlers(model, "web/pages/orders.md"))
    assert [ln.anchor for ln in page] == ["submit", "show"]


def test_column_writers_and_readers(model):
    found = mapdoc.users(model, "orders/storage/orders.md", "status")
    writers = first(found["пишет"])
    exact = [ln for ln in writers if ln.to_anchor == "status"]
    assert sorted(mapdoc.who(model, ln) for ln in exact) == [
        "фоновая работа «Закрывает брошенные заказы»",
        "шаг «Списывает деньги» · срез «orders · Создание заказа»",
    ]
    # кто пишет строку целиком, задевает и колонку
    whole = [ln for ln in writers if ln.to_anchor == ""]
    assert [ln.section for ln in whole] == ["Записывает заказ"]
    readers = first(found["читает"])
    assert spot(readers) == [("ASIS/orders/methods/orders-get.md", "")]
    assert readers[0].to_anchor == ""

    # у файла хранилища — все, кто пишет его или любую его колонку
    of_file = first(mapdoc.users(model, "orders/storage/orders.md")["пишет"])
    assert {(ln.section or ln.doc, ln.to_anchor) for ln in of_file} == {
        ("ASIS/orders/jobs/close-stale.md", "status"),
        ("Записывает заказ", ""),
        ("Списывает деньги", "status"),
        ("Списывает деньги", "paid_at"),
    }
    cart = mapdoc.users(model, "web/storage/cart.md")
    assert [ln.anchor for ln in first(cart["читает"])] == ["submit"]
    assert [ln.anchor for ln in first(cart["пишет"])] == ["show"]


def test_refs_kinds_and_places(model):
    found = first(mapdoc.refs(model, "orders/problems/no-retry.md"))
    assert {(ln.doc, ln.anchor, ln.kind) for ln in found} == {
        ("ASIS/orders/links/payments.md", "", "проблемы"),
        ("ASIS/orders/jobs/close-stale.md", "", "проблемы"),
        ("ASIS/orders/processes/order-create.md", "charge", "проблемы"),
    }
    to_setting = first(mapdoc.refs(model, "orders/settings.md", "max_items"))
    assert [(ln.place, ln.field, ln.kind) for ln in to_setting] == [
        ("поле", "Ошибки", "указатель"),
        ("текст", "", "указатель"),
        ("поле", "Читает", "читает"),
    ]
    in_table = first(mapdoc.refs(model, "orders/links/payments.md", "charges"))
    arrow = next(ln for ln in in_table if ln.place == "таблица")
    assert (arrow.field, arrow.row, arrow.anchor) == ("как", "charge", "pay")
    assert mapdoc.where(arrow) == "таблица, строка «charge», колонка «как»"
    # только на документ целиком и на всё сразу
    whole = mapdoc.refs(model, "orders/storage/orders.md", "")
    assert whole and all(ln.to_anchor == "" for ln in whole)
    assert len(mapdoc.refs(model, "orders/storage/orders.md")) > len(whole)


def test_process_order_create(model):
    proc = mapdoc.process(model, "order-create")
    assert (proc.key, proc.title) == ("order-create", "Создание заказа")
    assert proc.doc == "ASIS/_processes/order-create.md"
    assert [(p.name, p.kind) for p in proc.participants] == [
        ("человек", "человек"),
        ("web", "сервис"),
        ("orders", "сервис"),
        ("платёжный шлюз", "провайдер"),
    ]
    assert proc.participants[1].link.to_path == "web/service.md"
    assert proc.participants[0].link is None
    assert [(s.number, s.title, s.anchor) for s in proc.stages] == [
        (1, "Оформить заказ", "checkout"),
        (2, "Оплатить", "pay"),
    ]
    arrows = proc.arrows
    assert [(a.number, a.id) for a in arrows] == [
        ("1.1", "click"),
        ("1.2", "submit"),
        ("1.3", "row"),
        ("2.1", "charge"),
        ("2.2", "paid"),
        ("2.3", "show"),
    ]
    assert [(a.src, a.dst) for a in arrows] == [
        (0, 1),
        (1, 2),
        (2, 2),
        (2, 3),
        (2, 2),
        (1, 0),
    ]
    charge = arrows[3]
    assert charge.kind == "внешний провайдер"
    assert (charge.sender, charge.receiver) == ("orders", "платёжный шлюз")
    assert charge.stage == "pay" and charge.what == "списать сумму заказа"
    assert [(ln.to_path, ln.to_anchor) for ln in charge.how_links] == [
        ("orders/links/payments.md", "charges")
    ]
    assert [(ln.to_path, ln.to_anchor) for ln in charge.inside] == [
        ("orders/processes/order-create.md", "charge")
    ]
    submit = arrows[1]
    assert [ln.to_anchor for ln in submit.inside] == ["submit", "accept"]
    assert arrows[0].how.endswith("кнопка «Оформить»")
    assert [ln.to_anchor for ln in arrows[4].how_links] == ["status", "paid_at"]
    assert {a.kind for a in arrows} <= set(mapdoc.ARROW_KINDS)
    assert proc in mapdoc.processes(model)
    assert mapdoc.process(model, "no-such-process") is None


def test_who_calls_method_through_link(model):
    calls = [
        call
        for call in mapdoc.callers(model, "orders/methods/orders-create.md")
        if call.link.doc.removeprefix("ASIS/") in FIRST
    ]
    assert len(calls) == 1
    call = calls[0]
    assert (call.via, call.via_anchor) == ("web/links/orders.md", "orders-create")
    assert (call.link.doc, call.link.anchor) == (
        "ASIS/web/processes/order-create.md",
        "submit",
    )
    assert mapdoc.who(model, call.link) == (
        "шаг «Отправляет заказ» · срез «web · Создание заказа»"
    )
    # функцию общего пакета зовут прямо
    direct = [
        call
        for call in mapdoc.callers(model, "shared-money/exports/sum-items.md")
        if call.link.doc.removeprefix("ASIS/") in FIRST
    ]
    assert [(c.link.anchor, c.via) for c in direct] == [("accept", "")]


def test_documents_in_processes(model):
    def of(rel: str, anchor: str | None = None) -> mapdoc.Participation:
        found = [
            p
            for p in mapdoc.doc_processes(model, rel, anchor)
            if p.process == "order-create"
        ]
        assert len(found) == 1, rel
        return found[0]

    method = of("orders/methods/orders-create.md")
    assert method.title == "Создание заказа"
    assert [a.id for a in method.arrows] == ["submit"]
    assert [ln.anchor for ln in method.steps] == ["accept", "row", "charge"]
    # срез — стрелки, в чьём «внутри» стоят его шаги; один шаг — его стрелки
    assert [a.id for a in of("orders/processes/order-create.md").arrows] == [
        "submit",
        "row",
        "charge",
        "paid",
    ]
    step = of("orders/processes/order-create.md", "charge")
    assert [a.number for a in step.arrows] == ["2.1", "2.2"]
    # хранилище и колонка — по «как»
    assert [a.id for a in of("orders/storage/orders.md").arrows] == ["row", "paid"]
    assert [a.id for a in of("orders/storage/orders.md", "paid_at").arrows] == ["paid"]
    # настройки стрелок не имеют: участвуют через шаг, который их читает
    settings = of("orders/settings.md")
    assert settings.arrows == []
    assert {ln.anchor for ln in settings.steps} == {"accept"}
    # связь web → orders в «как» не стоит: участвует через шаг, который зовёт её раздел
    assert [ln.anchor for ln in of("web/links/orders.md").steps] == ["submit"]
    # метод, которого в процессе нет, в нём не участвует
    taking = mapdoc.doc_processes(model, "orders/methods/orders-get.md")
    assert "order-create" not in [p.process for p in taking]


def test_service_documents_by_type(model):
    docs = mapdoc.service_docs(model, "orders")
    names = [spec.name for spec in mapdoc.TYPES]
    assert list(docs) == sorted(docs, key=names.index)
    got = {doc.rel: kind for kind, found in docs.items() for doc in found}
    want = {rel: kind for rel, kind in FIRST.items() if rel.startswith("orders/")}
    assert want.items() <= got.items()
    assert all(doc.service == "orders" for found in docs.values() for doc in found)
    assert [d.rel for d in mapdoc.service_docs(model, "shared-money")["сервис"]] == [
        "shared-money/service.md"
    ]
    assert mapdoc.service_docs(model, "no-such-service") == {}


def test_first_half_links_resolve(model):
    checked = 0
    for rel in FIRST:
        for link in model.docs[f"ASIS/{rel}"].links:
            assert link.scope == mapdoc.IN_MAP, (rel, link.raw)
            assert link.to_world == "", (rel, link.raw)
            if link.to_path not in FIRST and link.problem == "файла нет":
                continue  # документ второй половины образца ещё не написан
            assert link.problem == "", (rel, link.line, link.raw, link.problem)
            assert link.found == f"ASIS/{link.to_path}", (rel, link.raw)
            checked += 1
    assert checked >= 50


# ─── объект ────────────────────────────────────────────────────────────────────────────────────────


def test_object_of_the_sample(model):
    doc = model.docs["ASIS/stock/objects/picks.md"]
    assert (doc.type, doc.service, doc.name) == ("объект", "stock", "picks")
    item = model.objects[doc.path]
    assert item.storage.found == "ASIS/stock/storage/picks.md"
    assert [p.name for p in item.props] == [
        "order_id",
        "items",
        "qty",
        "weight",
        "status",
        "picked_at",
    ]
    status = item.props[4]
    assert status.choices == ["new", "picked"]
    assert status.sets == "система — при заведении, человек — когда собрал"
    assert item.props[0].choices == [] and item.props[0].about.startswith("номер")
    move = item.moves[0]
    assert (move.prop, move.src, move.dst, move.action, move.who) == (
        "status",
        "new",
        "picked",
        "собрать",
        "кладовщик",
    )
    assert [a.verb for a in item.actions] == [*mapdoc.ACTIONS, "собрать"]
    done = item.actions[-1]
    assert (done.method, done.path) == ("POST", "/api/v1/picks/{pick_id}/done")
    assert done.link.found == "ASIS/stock/methods/picks-done.md"
    assert [a.link for a in item.actions[2:5]] == [None, None, None]
    assert item.seen[0].link.found == "ASIS/web/pages/picking.md"
    assert item.none == [] and item.broken == []
    # ссылки объекта — обычные связи модели: на метод ссылается объект
    found = mapdoc.refs(model, "stock/methods/picks-done.md")
    assert ("ASIS/stock/objects/picks.md", "текст") in [
        (ln.doc, ln.place) for ln in found
    ]
    products = model.objects["ASIS/catalog/objects/products.md"]
    assert products.none == ["Переходы", "Где видно"]
    assert [m.rel for m in mapdoc.object_methods(model, model.docs[products.doc])] == [
        "catalog/methods/products-size.md"
    ]
    assert [o.key for o in mapdoc.objects(model)] == ["products", "picks"]


def test_object_takes_part_through_its_methods(model):
    picks = mapdoc.doc_processes(model, "stock/objects/picks.md")
    assert [p.process for p in picks] == ["order-delivery"]
    # стрелки методов его действий — в порядке процесса, без повторов
    assert [a.id for a in picks[0].arrows] == ["pick", "list", "done", "ready"]
    # шаги, которые обрабатывают эти методы
    assert [(ln.doc, ln.anchor, ln.kind) for ln in picks[0].steps] == [
        ("ASIS/stock/processes/order-delivery.md", anchor, "обрабатывает")
        for anchor in ("weigh", "task", "done")
    ]
    products = mapdoc.doc_processes(model, "catalog/objects/products.md")
    assert [(p.process, [a.id for a in p.arrows]) for p in products] == [
        ("order-delivery", ["weight"])
    ]


def test_object_items_one_by_one():
    prop = mapdoc.parse_prop(
        "`status` — где заказ. Задаёт: система. Значения: «new» / «paid»."
    )
    assert (prop.name, prop.about, prop.sets, prop.values, prop.choices) == (
        "status",
        "где заказ.",
        "система",
        "«new» / «paid»",
        ["new", "paid"],
    )
    # «Значения:» раньше «Задаёт:» и без «Задаёт:» — тоже разбирается; чего нет — пусто
    prop = mapdoc.parse_prop("`paid` — оплачен ли. Значения: есть / нет.")
    assert (prop.sets, prop.values, prop.choices) == ("", "есть / нет", [])
    assert mapdoc.parse_prop("status — без кавычек. Задаёт: система.") is None
    # пометка требований перед пунктом
    prop = mapdoc.parse_prop(
        "(не согласовано) `x` — что-то. Задаёт: человек. Значения: «a»."
    )
    assert (prop.mark, prop.name) == (mapdoc.UNAGREED, "x")

    move = mapdoc.parse_move("`status`: «new» → «paid» — оплатить — шлюз — по ответу")
    assert (move.src, move.dst, move.action, move.who) == (
        "new",
        "paid",
        "оплатить",
        "шлюз — по ответу",
    )
    assert mapdoc.parse_move("`status`: «new» → «paid» — оплатить") is None
    assert mapdoc.parse_move("`status`: new → paid — оплатить — шлюз") is None

    action = mapdoc.parse_action(
        "создать — `POST /orders` — человек — [POST /orders](../methods/a.md)"
    )
    assert (action.verb, action.method, action.path, action.who) == (
        "создать",
        "POST",
        "/orders",
        "человек",
    )
    assert action.result_raw == "../methods/a.md"
    # итог — всё, что после третьего « — »: в нём « — » может встречаться
    action = mapdoc.parse_action(
        "удалить — `DELETE /orders/{id}` — админ — **TODO:** потом — [x](../../x/README.md)"
    )
    assert action.result == "**TODO:** потом — [x](../../x/README.md)"
    assert action.result_raw == ""
    assert (
        mapdoc.parse_action("один — `GET /orders/{id}` — никто — нет").result == "нет"
    )
    # место заготовки разбирается: незаполненное называет проверка
    assert mapdoc.parse_action("<д> — `<МЕТОД> /<р>` — <кто> — <итог>") is not None
    for bad in (
        "создать — POST /orders — человек — нет",
        "создать — `FETCH /orders` — человек — нет",
        "создать — `POST /orders` — человек",
    ):
        assert mapdoc.parse_action(bad) is None, bad

    seen = mapdoc.parse_seen("[/orders](../../web/pages/orders.md) — список заказов")
    assert (seen.text, seen.raw, seen.what) == (
        "/orders",
        "../../web/pages/orders.md",
        "список заказов",
    )
    assert mapdoc.parse_seen("экран [/orders](x.md) — список") is None
    assert mapdoc.parse_seen("[/orders](x.md)") is None


def test_object_document_with_broken_items():
    text = (
        "# orders\n\nЗаказ.\n\nХранилище: нет\n\n"
        "## Свойства\n\nТекст вместо пункта.\n- `status` — где. Задаёт: система."
        " Значения: «a» / «b».\n\n"
        "## Переходы\n\nнет\n\n"
        "## Действия\n\n- создать — POST /orders — все — нет\n"
        "- список — `GET /orders` — все — [GET /orders](../methods/list.md)\n\n"
        "## Где видно\n\n- экран /orders\n"
    )
    doc, errors = mapdoc.parse_doc(text, "ASIS", "shop/objects/orders.md")
    assert errors == [] and doc.type == "объект"
    item, errors = mapdoc.build_object(doc)
    assert errors == [
        "строка 9: в разделе «Свойства» — только пункты «- …» или одно слово «нет»",
        "строка 18: пункт не разобран — нужно «- глагол — `МЕТОД /путь` — кто может — итог»",
        "строка 23: пункт не разобран — нужно «- [экран](../pages/<экран>.md) — что видно»",
    ]
    assert item.storage is None and item.none == ["Переходы"]
    assert item.broken == ["Свойства", "Действия", "Где видно"]
    assert [p.name for p in item.props] == ["status"]
    assert [a.verb for a in item.actions] == ["список"]
    assert item.actions[0].link.raw == "../methods/list.md"


# ─── таблица типов и шаблоны ───────────────────────────────────────────────────────────────────────


def test_type_paths_match_templates_readme():
    readme = (TEMPLATES / "README.md").read_text(encoding="utf-8")
    rows = re.findall(
        r"^\| ([^|]+?) \| `md/(ASIS|TOBE)/([^`]+)`[^|]*\| \[([a-z]+\.md)\]",
        readme,
        flags=re.M,
    )
    assert len(rows) == 15
    by_template = {
        spec.template: spec for spec in mapdoc.TYPES if spec.name != "оглавление"
    }
    assert set(by_template) == {row[3] for row in rows}
    for name, world, path, template in rows:
        spec = by_template[template]
        assert spec.name == name.split(",")[0], template
        assert spec.path == path, template
        assert world in spec.worlds, template
        assert (TEMPLATES / template).is_file()
    # оглавление сервиса описано в шаблоне системы; оба документа собирает сборщик
    contents = mapdoc.TYPE["оглавление"]
    system = (TEMPLATES / "system.md").read_text(encoding="utf-8")
    assert f"`md/ASIS/{contents.path}`" in system
    assert contents.generated and mapdoc.TYPE["система"].generated
    assert mapdoc.TYPE["изменение"].worlds == ("TOBE",)
    assert mapdoc.TYPE["блок работ"].worlds == ("TOBE",)


def template_parts(template: str) -> tuple[list[str], str]:
    """Шаблон → (строки скелета, текст раздела «Поля и разделы»)."""
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    skeleton = text.split("## Скелет", 1)[1].split("```", 2)[1]
    rules = text.split("## Поля и разделы", 1)[1].split("\n## ", 1)[0]
    return skeleton.strip("\n").split("\n"), rules


# В шаблоне названы в обратных кавычках с двоеточием, но это не поля: «Удаляется:» — начало пункта списка,
# «Задаёт:» и «Значения:» — части пункта свойства объекта.
NOT_FIELDS = {"block.md": {"Удаляется"}, "object.md": {"Задаёт", "Значения"}}
# Обязательные по словам шаблона, а не по выделению: «все четыре поля» ограничителя.
REQUIRED_BY_WORDS = {
    "settings.md": {"Сколько", "Где действует", "Где хранится", "При превышении"}
}


@pytest.mark.parametrize(
    "spec", [s for s in mapdoc.TYPES if not s.generated], ids=lambda s: s.template
)
def test_type_fields_match_template(spec):
    skeleton, rules = template_parts(spec.template)
    in_skeleton = {
        found.group(1)
        for line in skeleton
        if (found := re.match(r"^([A-ZА-ЯЁ][^:<>\[\]|`]*):(?: |$)", line))
    }
    spans = re.findall(r"`([^`]*)`", rules)
    in_rules = {span[:-1] for span in spans if span.endswith(":")}
    in_rules -= NOT_FIELDS.get(spec.template, set())
    parts = (spec, *spec.sections)
    assert {name for part in parts for name in part.fields} == in_skeleton | in_rules

    bold = set(re.findall(r"\*\*`([^`]+):`\*\*", rules))
    required = {name for part in parts for name in part.required}
    assert required == bold | REQUIRED_BY_WORDS.get(spec.template, set())
    for part in parts:
        assert set(part.required) <= set(part.fields)

    headings = [
        m.group(1) for line in skeleton if (m := re.match(r"^#{2,} (.+)$", line))
    ]
    fixed = {re.sub(r"\s*\{#.*\}$", "", h) for h in headings if "<" not in h}
    assert {s.title for s in spec.sections if s.title and not s.suffix} == fixed
    assert spec.paragraph == (
        bool(re.search(r"\*\*([Пп]ервый абзац|Текст)\*\*", rules))
    )


def test_field_names_and_link_fields():
    assert set(mapdoc.LINK_FIELDS) <= mapdoc.FIELD_NAMES
    assert {"Код", "Метод", "Участники", "Сделано"} <= mapdoc.FIELD_NAMES
    for spec in mapdoc.TYPES:
        for rule in spec.sections:
            if rule.under:
                assert any(r.kind == rule.under for r in spec.sections)


def test_doc_type_by_path():
    kind = mapdoc.doc_type
    assert kind("ASIS", "index.md") == ("система", "", "index")
    assert kind("ASIS", "orders/index.md") == ("оглавление", "orders", "index")
    assert kind("ASIS", "orders/service.md") == ("сервис", "orders", "service")
    assert kind("ASIS", "orders/settings.md") == ("настройки", "orders", "settings")
    assert kind("ASIS", "_processes/pay.md") == ("процесс", "", "pay")
    assert kind("ASIS", "orders/processes/pay.md") == ("срез", "orders", "pay")
    assert kind("TOBE", "orders/jobs/x.md") == ("фоновая работа", "orders", "x")
    assert kind("TOBE", "change.md") == ("изменение", "", "change")
    assert kind("TOBE", "blocks/b12.md") == ("блок работ", "", "b12")
    # изменение и блоки бывают только в «как будет»; чужая папка — не тип
    assert kind("ASIS", "change.md")[0] == ""
    assert kind("ASIS", "blocks/b1.md")[0] == ""
    assert kind("ASIS", "orders/commands/run.md")[0] == ""
    assert kind("ASIS", "orders/methods/deep/x.md")[0] == ""
    assert kind("ASIS", "_processes/settings.md")[0] == "процесс"


# ─── разбор текста ─────────────────────────────────────────────────────────────────────────────────


def test_parse_fields_lists_and_text():
    text = (
        "# GET /x\n"
        "\n"
        "Отдаёт x. Вторая фраза.\n"
        "\n"
        "Группа: Заказы\n"
        "Ошибки:\n"
        "- 404 `NOT_FOUND` — нет [x](../storage/x.md#id)\n"
        "- 500 `BROKEN`\n"
        "Доступ: без входа\n"
        "Важно: это не поле, а текст с [ссылкой](../settings.md)\n"
        "- пункт текста, а не поля\n"
        "Читает: [x](../storage/x.md) · [LIMIT](../settings.md#limit)\n"
        "Код: `src/a.py::f` · `src/b.py` · `живая база · x: 3 строки · 2026-10-01`\n"
    )
    doc, errors = mapdoc.parse_doc(text, "ASIS", "svc/methods/x.md")
    assert errors == []
    assert (doc.type, doc.service, doc.name) == ("метод", "svc", "x")
    assert doc.phrase == "Отдаёт x."
    names = [f.name for f in doc.top.fields]
    assert names == ["Группа", "Ошибки", "Доступ", "Читает", "Код"]
    assert len(doc.top.get("Ошибки").items) == 2
    assert doc.top.text == [
        "Отдаёт x. Вторая фраза.",
        "Важно: это не поле, а текст с [ссылкой](../settings.md)",
        "- пункт текста, а не поля",
    ]
    assert doc.top.text_at == [3, 10, 11]
    assert [(c.path, c.name) for c in doc.top.code] == [
        ("src/a.py", "f"),
        ("src/b.py", ""),
    ]
    assert doc.top.live == ["живая база · x: 3 строки · 2026-10-01"]
    assert [
        (ln.place, ln.field, ln.kind, ln.to_path, ln.to_anchor) for ln in doc.links
    ] == [
        ("поле", "Ошибки", "указатель", "svc/storage/x.md", "id"),
        ("текст", "", "указатель", "svc/settings.md", ""),
        ("поле", "Читает", "читает", "svc/storage/x.md", ""),
        ("поле", "Читает", "читает", "svc/settings.md", "limit"),
    ]


def test_parse_ignores_links_in_code_and_fences():
    text = (
        "# x\n\nТекст с `[не ссылкой](a.md)` и [ссылкой с `кодом`](b.md).\n\n"
        "```\nКод: не поле\n[не ссылка](c.md)\n## не раздел\n```\n\n"
        "## Раздел {#part}\n\n| a | b |\n|---|---|\n| `x|y` | [z](#part) |\n"
    )
    doc, errors = mapdoc.parse_doc(text, "ASIS", "svc/service.md")
    assert errors == []
    assert [(ln.text, ln.to_path) for ln in doc.links] == [
        ("ссылкой с `кодом`", "svc/b.md"),
        ("z", "svc/service.md"),
    ]
    assert doc.top.fields == [] and len(doc.sections) == 1
    table = doc.sections[0].tables[0]
    assert table.rows == [{"a": "`x|y`", "b": "[z](#part)"}]
    assert (doc.links[1].place, doc.links[1].row, doc.links[1].to_anchor) == (
        "таблица",
        "`x|y`",
        "part",
    )


def test_link_targets():
    aim = mapdoc.link_target
    assert aim("ASIS", "a/links/b.md", "../../b/service.md") == (
        mapdoc.IN_MAP,
        "",
        "b/service.md",
        "",
    )
    assert aim("TOBE", "change.md", "../ASIS/a/x.md#y") == (
        mapdoc.IN_MAP,
        "ASIS",
        "a/x.md",
        "y",
    )
    assert aim("TOBE", "blocks/b1.md", "../a/x.md") == (mapdoc.IN_MAP, "", "a/x.md", "")
    assert aim("ASIS", "a/x.md", "#y") == (mapdoc.IN_MAP, "", "a/x.md", "y")
    assert aim("ASIS", "a/x.md", "https://example.com/a#b")[0] == mapdoc.OUTSIDE
    # файл вне md карты — путь от корня репо
    assert aim("ASIS", "a/x.md", "../../../project/settings.yaml", "map") == (
        mapdoc.IN_REPO,
        "",
        "map/project/settings.yaml",
        "",
    )
    assert aim("TOBE", "change.md", "../../../docs/req.md#d-1", "map") == (
        mapdoc.IN_REPO,
        "",
        "docs/req.md",
        "d-1",
    )


def test_small_helpers():
    assert mapdoc.first_phrase("Цена `a.b` — 2.5 доллара. Дальше.") == (
        "Цена `a.b` — 2.5 доллара."
    )
    assert mapdoc.first_phrase("Без точки") == "Без точки"
    assert mapdoc.split_dots("a · [b · c](x.md) · `d · e` · f") == [
        "a",
        "[b · c](x.md)",
        "`d · e`",
        "f",
    ]
    assert mapdoc.parse_code("`a.py::F.g` · `b.py`") == (
        [("a.py", "F.g"), ("b.py", "")],
        [],
        True,
    )
    assert mapdoc.parse_code("a.py::f")[2] is False
    assert mapdoc.parse_code("`a.py::f` и ещё")[2] is False
    rule = mapdoc.section_spec("настройки", "Другие настройки: из файла")
    assert rule.kind == "Другие настройки" and rule.anchor
    assert mapdoc.section_spec("процесс", "Связанные процессы").kind != "этап"
    assert mapdoc.section_spec("процесс", "Оплатить").kind == "этап"
    assert mapdoc.section_spec("метод", "Любой") is None


# ─── маленькие карты во временной папке ────────────────────────────────────────────────────────────


def make_map(tmp_path: Path, files: dict[str, str]) -> Path:
    """Пишет карту во временную папку: ключ — путь от корня репо этой карты; возвращает корень карты."""
    root = tmp_path / "repo" / "map"
    base = {
        "map/project/services.yaml": "shop:\n  kind: service\n  root: src/shop\n",
        "map/project/settings.yaml": "name: Лавка\n",
    }
    for rel, text in {**base, **files}.items():
        path = tmp_path / "repo" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    (root / "md").mkdir(parents=True, exist_ok=True)
    return root


SHOP = {
    "map/md/ASIS/shop/service.md": "# shop\n\nЛавка.\n",
    "map/md/ASIS/shop/storage/items.md": (
        "# items\n\nТовары.\n\nВид: таблица\n\n## price {#price}\n\nЦена.\n"
    ),
    "map/md/ASIS/shop/methods/items-add.md": (
        "# POST /items\n\nДобавляет товар.\n\nГруппа: Товары\nДоступ: всем\n"
    ),
    "map/md/ASIS/shop/problems/slow.md": (
        "# Медленно\n\nВажность: низкая\nПроверено: по коду\n\nДолго отвечает.\n"
    ),
    "map/md/ASIS/shop/processes/buy.md": (
        "# shop · Покупка\n\nДобавляет товар.\n\n"
        "## Добавляет товар {#add}\n\nПишет строку.\n"
        "Обрабатывает: [POST /items](../methods/items-add.md)\n"
        "Пишет: [items](../storage/items.md)\n"
        "Проблемы: [Медленно](../problems/slow.md)\n"
    ),
    "map/md/ASIS/_processes/buy.md": (
        "# Покупка\n\nЧеловек добавляет товар.\n\n"
        "Участники: человек · [shop](../shop/service.md)\n\n"
        "## Добавить {#add}\n\n"
        "| id | кто → кому | что | как | вид | внутри |\n|---|---|---|---|---|---|\n"
        "| add | человек → shop | товар | [POST /items](../shop/methods/items-add.md) "
        "| запрос | [shop: Добавляет товар](../shop/processes/buy.md#add) |\n"
    ),
}
CHANGE = {
    "docs/req.md": "# Требования\n\n- Цена с пределом {#d-1}\n",
    "map/md/TOBE/change.md": (
        "# Цена с пределом\n\nВводим предел цены.\n\n"
        "Ветка: `change/price-limit`\n"
        "Требования: [docs/req.md](../../../docs/req.md)\n\n"
        "## Решения\n\n- [предел цены](../../../docs/req.md#d-1)\n"
        "- [нет такого](../../../docs/req.md#d-9)\n\n"
        "## Уходят\n\n- [Медленно](../ASIS/shop/problems/slow.md) — починено\n"
    ),
    "map/md/TOBE/shop/settings.md": (
        "# Настройки shop\n\n## Зашито в коде\n\n### LIMIT {#limit}\n\nЗначение: 10\nПредел.\n"
    ),
    "map/md/TOBE/shop/processes/buy.md": (
        "# shop · Покупка\n\nДобавляет товар с проверкой цены.\n\n"
        "## Добавляет товар {#add}\n\nПроверяет цену и пишет её.\n"
        "Обрабатывает: [POST /items](../methods/items-add.md)\n"
        "Читает: [LIMIT](../settings.md#limit)\n"
        "Пишет: [items.price](../storage/items.md#price)\n"
    ),
    "map/md/TOBE/blocks/b1.md": (
        "# shop: предел цены\n\nПредел в настройках.\n\n"
        "Где: shop\nДокументы: [настройки](../shop/settings.md)\n"
        "Уходят: [Медленно](../../ASIS/shop/problems/slow.md)\n\n"
        "## Что в коде\n\n- `src/shop/config.py`: число\n- Удаляется: `slow` — не нужен\n\n"
        "## Тесты\n\n- предел — набор `tests` — новое\n\n"
        "## Готово, когда\n\n- тесты зелёные\n\nСделано: 2026-10-05 · abc1234 · 3 теста\n"
    ),
    "map/md/TOBE/blocks/b2.md": (
        "# shop: проверка цены\n\nШаг проверяет цену.\n\n"
        "Где: shop\nПосле: [b1](b1.md)\nДокументы: [срез](../shop/processes/buy.md)\n\n"
        "## Что в коде\n\n- `src/shop/api.py`: проверка\n\n"
        "## Тесты\n\n- цена — проверка вживую\n\n## Готово, когда\n\n- отказ при цене выше предела\n"
    ),
    "map/md/TOBE/blocks/b10.md": (
        "# shop: уборка\n\nУбирает старое.\n\n"
        "Где: shop\nПосле: [b1](b1.md) · [b2](b2.md)\nДокументы: [срез](../shop/processes/buy.md)\n\n"
        "## Что в коде\n\n- ничего\n\n## Тесты\n\n- нет\n\n## Готово, когда\n\n- чисто\n"
    ),
}


def test_tobe_new_changed_gone(tmp_path):
    model = mapdoc.load(make_map(tmp_path, {**SHOP, **CHANGE}))
    assert model.errors == []
    kinds = {
        doc.rel: mapdoc.tobe_kind(model, doc)
        for doc in model.docs.values()
        if doc.world == "TOBE"
    }
    assert kinds == {
        "change.md": "",
        "blocks/b1.md": "",
        "blocks/b2.md": "",
        "blocks/b10.md": "",
        "shop/settings.md": "новый",
        "shop/processes/buy.md": "меняет",
    }
    assert mapdoc.tobe_kind(model, model.docs["ASIS/shop/service.md"]) == ""
    assert [ln.to_path for ln in mapdoc.gone(model)] == ["shop/problems/slow.md"]
    assert mapdoc.gone(model)[0].found == "ASIS/shop/problems/slow.md"

    # мир «как будет»: документы TOBE, остальное — «как есть», уходящего нет
    asis, tobe = mapdoc.view(model), mapdoc.view(model, "TOBE")
    assert "shop/problems/slow.md" in asis and "shop/problems/slow.md" not in tobe
    assert "shop/settings.md" in tobe and "shop/settings.md" not in asis
    assert tobe["shop/processes/buy.md"].world == "TOBE"
    assert tobe["shop/storage/items.md"].world == "ASIS"
    assert "change.md" in tobe and "change.md" not in asis

    # цель ссылки из «как будет»: сначала TOBE, потом ASIS по тому же пути
    step = model.docs["TOBE/shop/processes/buy.md"]
    found = {ln.field: (ln.found, ln.problem) for ln in step.links}
    assert found == {
        "Обрабатывает": ("ASIS/shop/methods/items-add.md", ""),
        "Читает": ("TOBE/shop/settings.md", ""),
        "Пишет": ("ASIS/shop/storage/items.md", ""),
    }
    # несменившийся документ «как есть» в мире «как будет» ведёт на новую версию цели
    arrow = model.docs["ASIS/_processes/buy.md"].links[-1]
    assert mapdoc.target(model, arrow).path == "ASIS/shop/processes/buy.md"
    assert mapdoc.target(model, arrow, "TOBE").path == "TOBE/shop/processes/buy.md"

    # связи считаются в своём мире
    price = "shop/storage/items.md"
    assert spot(mapdoc.users(model, price, "price")["пишет"]) == [
        ("ASIS/shop/processes/buy.md", "add")
    ]
    assert mapdoc.users(model, price, "price")["пишет"][0].to_anchor == ""
    will = mapdoc.users(model, price, "price", "TOBE")["пишет"]
    assert spot(will) == [("TOBE/shop/processes/buy.md", "add")]
    assert will[0].to_anchor == "price"
    assert spot(mapdoc.handlers(model, "shop/methods/items-add.md", "TOBE")) == [
        ("TOBE/shop/processes/buy.md", "add")
    ]
    assert mapdoc.refs(model, "shop/settings.md") == []
    assert {ln.doc for ln in mapdoc.refs(model, "shop/settings.md", None, "TOBE")} == {
        "TOBE/shop/processes/buy.md",
        "TOBE/blocks/b1.md",
    }
    assert [
        p.process for p in mapdoc.doc_processes(model, "shop/settings.md", None, "TOBE")
    ] == ["buy"]
    assert mapdoc.process(model, "buy", "TOBE").doc == "ASIS/_processes/buy.md"


def test_tobe_requirements_links(tmp_path):
    # требования лежат вне карты: путь ссылки — от своего файла, как у всех ссылок, цель — файл репо
    model = mapdoc.load(make_map(tmp_path, {**SHOP, **CHANGE}))
    change = model.docs["TOBE/change.md"]
    assert change.top.value("Ветка") == "`change/price-limit`"
    got = [
        (ln.field or ln.section, ln.scope, ln.to_path, ln.to_anchor, ln.problem)
        for ln in change.links
    ]
    assert got == [
        ("Требования", mapdoc.IN_REPO, "docs/req.md", "", ""),
        ("Решения", mapdoc.IN_REPO, "docs/req.md", "d-1", ""),
        ("Решения", mapdoc.IN_REPO, "docs/req.md", "d-9", "якоря нет"),
        ("Уходят", mapdoc.IN_MAP, "shop/problems/slow.md", "", ""),
    ]
    assert change.links[-1].to_world == "ASIS"


def test_tobe_blocks_and_waves(tmp_path):
    model = mapdoc.load(make_map(tmp_path, {**SHOP, **CHANGE}))
    found = mapdoc.blocks(model)
    assert [(b.id, b.after, b.wave, b.done) for b in found] == [
        ("b1", [], 1, True),
        ("b2", ["b1"], 2, False),
        ("b10", ["b1", "b2"], 3, False),
    ]
    b1 = found[0]
    assert (b1.doc, b1.title, b1.where) == (
        "TOBE/blocks/b1.md",
        "shop: предел цены",
        "shop",
    )
    assert b1.done_text == "2026-10-05 · abc1234 · 3 теста"
    assert [(ln.to_path, ln.found) for ln in b1.docs] == [
        ("shop/settings.md", "TOBE/shop/settings.md")
    ]
    assert [(ln.to_world, ln.to_path) for ln in b1.gone] == [
        ("ASIS", "shop/problems/slow.md")
    ]
    assert found[1].done_text == ""
    # «Сделано:» стоит в конце документа — в разделе «Готово, когда»; пункт «- Удаляется:» — текст
    doc = model.docs[b1.doc]
    assert doc.sections[-1].kind == "Готово, когда"
    assert doc.sections[-1].get("Сделано") is not None
    assert doc.sections[0].fields == []
    assert mapdoc.blocks(mapdoc.load(make_map(tmp_path / "plain", SHOP))) == []


def test_tobe_blocks_cycle_has_no_wave(tmp_path):
    def block(after: str) -> str:
        return (
            f"# shop: блок\n\nБлок.\n\nГде: shop\nПосле: [блок]({after}.md)\n"
            "Документы: [срез](../shop/processes/buy.md)\n\n"
            "## Что в коде\n\n- x\n\n## Тесты\n\n- x\n\n## Готово, когда\n\n- x\n"
        )

    files = {
        **SHOP,
        "map/md/TOBE/blocks/b1.md": block("b2"),
        "map/md/TOBE/blocks/b2.md": block("b1"),
        "map/md/TOBE/blocks/b3.md": block("b9"),
    }
    found = mapdoc.blocks(mapdoc.load(make_map(tmp_path, files)))
    assert [(b.id, b.wave) for b in found] == [("b1", 0), ("b2", 0), ("b3", 1)]


def test_broken_documents_do_not_stop_loading(tmp_path):
    files = {
        **SHOP,
        "map/project/services.yaml": "shop: [не закрыто\n",
        "map/md/ASIS/shop/methods/no-title.md": "Текст без заголовка.\n\nГруппа: x\n",
        "map/md/ASIS/shop/commands/run.md": "# run\n\nКоманда.\n",
        "map/md/ASIS/shop/storage/twice.md": (
            "# twice\n\nДва якоря.\n\n## a {#same}\n\nA.\n\n## b {#same}\n\nB.\n\n# ещё заголовок\n"
        ),
        "map/md/ASIS/shop/methods/bad-code.md": (
            "# GET /bad\n\nМетод.\n\nКод: src/shop/api.py::bad\n\n```\nне закрыто\n"
        ),
        "map/md/ASIS/_processes/bad.md": (
            "# Плохой\n\nПроцесс.\n\nУчастники: человек · [shop](../shop/service.md)\n\n"
            "## Этап {#one}\n\n| id | кто → кому | что | как | вид |\n|---|---|---|---|---|\n"
            "| a | человек, shop | x | y | запрос |\n| b | shop → кто-то | x |\n"
        ),
    }
    root = make_map(tmp_path, files)
    (root / "md" / "ASIS" / "shop" / "methods" / "binary.md").write_bytes(
        b"\xff\xfe\xff"
    )
    model = mapdoc.load(root)

    def has(path: str, what: str) -> bool:
        return any(e.startswith(f"{path} · ") and what in e for e in model.errors)

    assert has("project/services.yaml", "не читается")
    assert has("md/ASIS/shop/methods/no-title.md", "первая строка — не заголовок")
    assert has("md/ASIS/shop/methods/no-title.md", "нет заголовка")
    assert has("md/ASIS/shop/commands/run.md", "путь не подходит ни под один тип")
    assert has("md/ASIS/shop/storage/twice.md", "строка 9: якорь {#same} повторяется")
    assert has("md/ASIS/shop/storage/twice.md", "строка 13: второй заголовок")
    assert has("md/ASIS/shop/methods/bad-code.md", "строка 5: «Код:» не разобран")
    assert has("md/ASIS/shop/methods/bad-code.md", "строка 7: ограда ``` не закрыта")
    assert has("md/ASIS/shop/methods/binary.md", "не читается")
    assert has("md/ASIS/_processes/bad.md", "нет колонок: внутри")
    assert has("md/ASIS/_processes/bad.md", "строка 11: у стрелки «a»")
    assert has(
        "md/ASIS/_processes/bad.md", "строка 12: в строке таблицы ячеек 3, колонок 5"
    )
    assert all(" · " in error for error in model.errors)
    # остальное загружено, битое — насколько разобралось
    assert model.services == {}
    assert model.settings == {"name": "Лавка"}
    assert model.docs["ASIS/shop/service.md"].title == "shop"
    assert "ASIS/shop/methods/binary.md" not in model.docs
    assert model.docs["ASIS/shop/methods/no-title.md"].top.value("Группа") == "x"
    assert model.docs["ASIS/shop/commands/run.md"].type == ""
    bad = mapdoc.process(model, "bad")
    assert [(a.id, a.src, a.dst, a.kind) for a in bad.arrows] == [
        ("a", -1, -1, "запрос"),
        ("b", 1, -1, ""),
    ]
    good = mapdoc.process(model, "buy")
    assert [(a.number, a.src, a.dst) for a in good.arrows] == [("1.1", 0, 1)]
    # документ без типа в запросах не мешает
    assert "shop/commands/run.md" in mapdoc.view(model)
    assert mapdoc.refs(model, "shop/service.md")


def test_link_problems(tmp_path):
    files = {
        **SHOP,
        "map/md/ASIS/shop/methods/links.md": (
            "# GET /links\n\nСсылки: [нет файла](../storage/nope.md), "
            "[нет якоря](../storage/items.md#nope), [есть](../storage/items.md#price), "
            "[сам](#nope), [сеть](https://example.com/x#y), [папка](../storage/), "
            "[реестр](../../../../project/services.yaml), [нет в репо](../../../../../nope.txt), "
            "[вне репо](../../../../../../x.md), [чужой мир](../../../TOBE/shop/settings.md).\n"
        ),
    }
    model = mapdoc.load(make_map(tmp_path, files))
    assert model.errors == []
    got = {
        ln.text: (ln.scope, ln.found, ln.problem)
        for ln in model.docs["ASIS/shop/methods/links.md"].links
    }
    items = "ASIS/shop/storage/items.md"
    assert got == {
        "нет файла": (mapdoc.IN_MAP, "", "файла нет"),
        "нет якоря": (mapdoc.IN_MAP, items, "якоря нет"),
        "есть": (mapdoc.IN_MAP, items, ""),
        "сам": (mapdoc.IN_MAP, "ASIS/shop/methods/links.md", "якоря нет"),
        "сеть": (mapdoc.OUTSIDE, "", ""),
        "папка": (mapdoc.IN_MAP, "", ""),
        "реестр": (mapdoc.IN_REPO, "", ""),
        "нет в репо": (mapdoc.IN_REPO, "", "файла нет"),
        "вне репо": (mapdoc.IN_REPO, "", "файла нет"),
        "чужой мир": (mapdoc.IN_MAP, "", "файла нет"),
    }


def test_generated_pages_do_not_count_as_referrers(tmp_path):
    files = {
        **SHOP,
        "map/md/ASIS/index.md": "# Лавка\n\n## Сервисы\n\n- [shop](shop/service.md) — Лавка.\n",
        "map/md/ASIS/shop/index.md": "# shop — оглавление\n\n- [items](storage/items.md)\n",
    }
    model = mapdoc.load(make_map(tmp_path, files))
    assert model.errors == []
    assert model.docs["ASIS/index.md"].type == "система"
    assert model.docs["ASIS/shop/index.md"].type == "оглавление"
    assert model.docs["ASIS/index.md"].links[0].found == "ASIS/shop/service.md"
    assert {ln.doc for ln in mapdoc.refs(model, "shop/service.md")} == {
        "ASIS/_processes/buy.md"
    }
    assert "оглавление" in mapdoc.service_docs(model, "shop")


def test_comment_line_is_not_document_text():
    text = (
        "<!-- собрано, руками не править -->\n# Лавка\n\n<!-- заметка -->\nЧто это.\n"
    )
    doc, errors = mapdoc.parse_doc(text, "ASIS", "index.md")
    assert errors == []
    assert (doc.title, doc.paragraph, doc.top.text) == (
        "Лавка",
        "Что это.",
        ["Что это."],
    )


def test_job_inside_arrow_is_a_process_step(tmp_path):
    files = {
        **SHOP,
        "map/md/ASIS/shop/settings.md": (
            "# Настройки shop\n\n## Зашито в коде\n\n### EVERY {#every}\n\n"
            "Значение: 5 минут\nКак часто.\n"
        ),
        "map/md/ASIS/shop/jobs/sweep.md": (
            "# Убирает старое\n\nУдаляет старые товары.\n\nКогда: по расписанию\n\n"
            "## Отбирает {#pick}\n\nБерёт старые.\nЧитает: [EVERY](../settings.md#every)\n"
        ),
        "map/md/ASIS/shop/jobs/ping.md": (
            "# Будит\n\nБудит сервис.\n\nКогда: по расписанию\n"
            "Читает: [EVERY](../settings.md#every)\n"
        ),
        "map/md/ASIS/_processes/clean.md": (
            "# Уборка\n\nСервис убирает старое.\n\n"
            "Участники:\n- расписание\n- [shop](../shop/service.md)\n- провайдер: почта\n\n"
            "## Убрать {#clean}\n\n"
            "| id | кто → кому | что | как | вид | внутри |\n|---|---|---|---|---|---|\n"
            "| tick | расписание → shop | запуск | [items](../shop/storage/items.md) "
            "| внутри сервиса | [shop: Отбирает](../shop/jobs/sweep.md#pick) "
            "· [shop: Будит](../shop/jobs/ping.md) |\n"
        ),
    }
    model = mapdoc.load(make_map(tmp_path, files))
    assert model.errors == []
    # участники списком под полем — то же, что через « · » в строке
    clean = mapdoc.process(model, "clean")
    assert [(p.name, p.kind) for p in clean.participants] == [
        ("расписание", "расписание"),
        ("shop", "сервис"),
        ("почта", "провайдер"),
    ]
    assert clean.participants[1].link.found == "ASIS/shop/service.md"
    assert [(a.src, a.dst) for a in clean.arrows] == [(0, 1)]
    # настройку читают шаг работы и работа без шагов, которые стоят во «внутри» стрелки
    (taking,) = mapdoc.doc_processes(model, "shop/settings.md")
    assert (taking.process, taking.arrows) == ("clean", [])
    assert spot(taking.steps) == [
        ("ASIS/shop/jobs/ping.md", ""),
        ("ASIS/shop/jobs/sweep.md", "pick"),
    ]
    by_arrow = mapdoc.doc_processes(model, "shop/jobs/sweep.md", "pick")
    assert [(p.process, [a.id for a in p.arrows]) for p in by_arrow] == [
        ("clean", ["tick"])
    ]
    both = mapdoc.doc_processes(model, "shop/storage/items.md")
    assert [(p.process, len(p.arrows), len(p.steps)) for p in both] == [
        ("buy", 0, 1),
        ("clean", 1, 0),
    ]


def test_block_without_documents_is_a_block(tmp_path):
    # блок, который документов не меняет (проверка вживую, исправления по ревью): поля «Документы:» нет
    rule = mapdoc.TYPE["блок работ"]
    assert rule.required == ("Где",) and "Документы" in rule.fields
    live = (
        "# проверка вживую\n\nВесь путь на настоящих данных.\n\n"
        "Где: shop\nПосле: [b2](b2.md)\n\n"
        "## Что в коде\n\n- ничего: код не меняется\n\n"
        "## Тесты\n\n- весь путь — проверка вживую\n\n## Готово, когда\n\n- заказ дошёл\n"
    )
    files = {**SHOP, **CHANGE, "map/md/TOBE/blocks/b11.md": live}
    model = mapdoc.load(make_map(tmp_path, files))
    assert model.errors == []
    block = mapdoc.blocks(model)[-1]
    assert (block.id, block.docs, block.gone, block.after) == ("b11", [], [], ["b2"])
    assert block.wave == 3 and not block.done


# ─── требования изменения ──────────────────────────────────────────────────────────────────────────


def marks_of(text: str) -> list[tuple[int, str]]:
    return [(mark.line, mark.mark) for mark in mapdoc.text_marks(text)]


def test_mark_line_number_mark_and_text():
    text = "# Задача\n\n- **Сколько ждать** (открыто) {#d-wait}: 60 с или 120 с.\n  - 60 с\n"
    found = mapdoc.text_marks(text, "_backlog/promt-x.md")
    assert found == [
        mapdoc.Mark(
            file="_backlog/promt-x.md",
            line=3,
            mark="открыто",
            text="- **Сколько ждать** (открыто) {#d-wait}: 60 с или 120 с.",
            plain="- **Сколько ждать** {#d-wait}: 60 с или 120 с.",
        )
    ]
    assert marks_of("  - (не согласовано) Показывать таймер.\n") == [
        (1, "не согласовано")
    ]
    assert mapdoc.text_marks("x (не согласовано)")[0].file == ""
    # другие слова в скобках — не пометки вопроса
    assert (
        marks_of("- (по рекомендации) Так.\n- (решено) Так.\n- (открыт) Так.\n") == []
    )


def test_mark_both_in_one_line_is_open():
    assert marks_of("- (не согласовано) Таймер (открыто): сколько секунд.\n") == [
        (1, "открыто")
    ]
    found = mapdoc.text_marks("- (не согласовано) Таймер (открыто): сколько.\n")
    assert found[0].plain == "- Таймер : сколько."


def test_mark_inside_fence_is_not_a_mark():
    text = "- (открыто) до ограды\n```\n- (открыто) пример\n```\n- (не согласовано) после\n"
    assert marks_of(text) == [(1, "открыто"), (5, "не согласовано")]
    assert marks_of("   ```md\n- (открыто) пример\n   ```\n") == []


def test_mark_in_quotes_is_a_word_about_a_mark():
    assert marks_of("- пометка «(открыто)» ставится у вопроса\n") == []
    assert marks_of("- владелец: «оставим (не согласовано) как есть»\n") == []
    assert marks_of("- «он сказал «пока (открыто)» и ушёл» — слова\n") == []
    # кавычки не закрыты — работает правило «сразу после кавычки»; пометка вне кавычек — пометка
    assert marks_of("- «(открыто) без пары\n") == []
    assert marks_of("- (открыто) Что значит «быстро»\n") == [(1, "открыто")]


def test_mark_in_backticks_is_a_word_about_a_mark():
    assert marks_of("- пометка `(открыто)` и `пункт (не согласовано)`\n") == []
    assert marks_of("- ``(открыто)`` в двойных кавычках кода\n") == []
    assert marks_of("- `код` (открыто) Вопрос\n") == [(1, "открыто")]


def test_bold_mark_is_a_word_about_a_mark():
    assert marks_of("- пометки — **(не согласовано)**, **(открыто)**\n") == []
    assert marks_of("- **Сколько ждать** (открыто)\n") == [(1, "открыто")]


def test_marks_survive_bom_and_crlf():
    text = "﻿# Задача\r\n\r\n- (открыто) Вопрос\r\n- (не согласовано) Мысль\r\n"
    assert marks_of(text) == [(3, "открыто"), (4, "не согласовано")]


def put(base: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8", newline="\n")


TASK = {
    "_backlog/pay/README.md": "# Оплата\n\n- (открыто) Сколько попыток {#d-tries}\n",
    "_backlog/pay/notes.md": "# Заметки\n\n- (не согласовано) Ждать минуту\n",
    "_backlog/pay/deep/more.md": "# Ещё\n\n- решено {#d-deep}\n",
    "_backlog/pay/objects/attempts.md": "# attempts\n\n- (открыто) удалить — `DELETE /attempts/{id}`\n",
    "_backlog/pay/mockups/screen.html": "<p>(открыто)</p>\n",
    "_backlog/other/README.md": "# Другая\n\n- (открыто) Чужой вопрос\n",
    "_backlog/other/x.md": "# Чужое\n",
    "_backlog/CLAUDE.md": "# Бэклог\n",
}


def test_requirement_files_are_task_readme_and_its_folder(tmp_path):
    put(tmp_path, TASK)
    backlog = tmp_path / "_backlog"

    def names(target: Path) -> list[str]:
        found = mapdoc.requirement_files(target)
        return [path.relative_to(backlog).as_posix() for path in found]

    # README.md задачи — первым, за ним все md её папки с подпапками, объекты тоже; не md и чужая задача
    # не входят
    mine = [
        "pay/README.md",
        "pay/deep/more.md",
        "pay/notes.md",
        "pay/objects/attempts.md",
    ]
    assert names(backlog / "pay" / "README.md") == mine
    assert names(backlog / "pay") == mine
    # другой md — он один; чего нет, того нет
    assert names(backlog / "pay" / "notes.md") == ["pay/notes.md"]
    assert names(backlog / "gone" / "README.md") == []
    (backlog / "pay" / "README.md").unlink()  # README.md нет, папка есть — её md
    assert names(backlog / "pay" / "README.md") == mine[1:]


def change_to(target: str) -> dict[str, str]:
    text = (
        "# Оплата\n\nЧто меняем.\n\nВетка: `change/pay`\n"
        f"Требования: [{target}](../../../{target})\n\n"
        "## Решения\n\n- [попытки](../../../_backlog/pay/README.md#d-tries)\n"
        "- [глубже](../../../_backlog/pay/deep/more.md#d-deep)\n"
    )
    return {"map/md/TOBE/change.md": text}


def test_change_requirements_and_marks_over_the_set(tmp_path):
    root = make_map(tmp_path, {**SHOP, **change_to("_backlog/pay/README.md")})
    put(root.parent, TASK)
    model = mapdoc.load(root)
    files, lost = mapdoc.change_requirements(model)
    assert lost == []
    assert [path.relative_to(model.repo).as_posix() for path in files] == [
        "_backlog/pay/README.md",
        "_backlog/pay/deep/more.md",
        "_backlog/pay/notes.md",
        "_backlog/pay/objects/attempts.md",
    ]
    marks = mapdoc.requirement_marks(files, model.repo)
    assert [(mark.file, mark.line, mark.mark) for mark in marks] == [
        ("_backlog/pay/README.md", 3, "открыто"),
        ("_backlog/pay/notes.md", 3, "не согласовано"),
        ("_backlog/pay/objects/attempts.md", 3, "открыто"),
    ]
    # якорь решения стоит в любом файле набора: ссылка «Решения» ведёт на тот файл, где он записан
    change = model.docs["TOBE/change.md"]
    assert [ln.problem for ln in change.links if ln.section == "Решения"] == ["", ""]


def test_change_requirements_say_what_is_lost(tmp_path):
    root = make_map(tmp_path, {**SHOP, **change_to("_backlog/none/README.md")})
    model = mapdoc.load(root)
    assert mapdoc.change_requirements(model) == (
        [],
        ["файла требований нет: _backlog/none/README.md"],
    )
    # старый вид задачи — файл promt-<тема>.md — больше не читается, даже если он есть
    root = make_map(tmp_path / "old", {**SHOP, **change_to("_backlog/promt-pay.md")})
    put(root.parent, {"_backlog/promt-pay.md": "# Оплата\n\n- (открыто) Вопрос\n"})
    assert mapdoc.change_requirements(mapdoc.load(root)) == (
        [],
        [
            "«Требования:» ведёт на старый вид задачи _backlog/promt-pay.md: задача —"
            " папка <тема>/ с README.md (backlog.py migrate)"
        ],
    )
    text = change_to("x")["map/md/TOBE/change.md"]
    text = text.replace("Требования: [x](../../../x)\n", "")
    model = mapdoc.load(make_map(tmp_path / "bare", {"map/md/TOBE/change.md": text}))
    assert mapdoc.change_requirements(model) == (
        [],
        ["в change.md нет поля «Требования:» со ссылкой md"],
    )
    # изменения нет — требований нет
    plain = mapdoc.load(make_map(tmp_path / "plain", SHOP))
    assert mapdoc.change_requirements(plain) == ([], [])


# ─── где лежит набор ───────────────────────────────────────────────────────────────────────────────


def test_templates_and_standard_are_found_beside_or_inside_tools():
    # до переноса набора шаблоны лежат в папке инструментов, после — рядом с ней: функция находит оба
    folder = mapdoc.templates_dir()
    assert folder in (TOOLS / "templates", TOOLS.parent / "templates")
    assert (folder / "README.md").is_file()
    for spec in mapdoc.TYPES:
        assert (folder / spec.template).is_file(), spec.template
    standard = mapdoc.standard_path()
    assert standard in (TOOLS / "STANDARD.md", TOOLS.parent / "STANDARD.md")
    assert standard.is_file()


def test_load_without_md_folder(tmp_path):
    (tmp_path / "project").mkdir()
    with pytest.raises(mapdoc.MapError, match="нет папки md/"):
        mapdoc.load(tmp_path)


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def test_cli_list(capsys):
    assert mapdoc.main(["--root", str(SAMPLE), "--list"]) == 0
    out = capsys.readouterr().out
    assert re.search(r"^ASIS — документов \d+$", out, flags=re.M)
    assert re.search(r"^  метод — \d+$", out, flags=re.M)
    assert "    orders/methods/orders-create.md · POST /api/v1/orders" in out
    assert "ошибок разбора: 0" in out


def test_cli_dump(capsys):
    path = "md/ASIS/_processes/order-create.md"
    assert mapdoc.main(["--root", str(SAMPLE), "--dump", path]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["path"] == "ASIS/_processes/order-create.md"
    assert (data["type"], data["title"]) == ("процесс", "Создание заказа")
    assert [f["name"] for f in data["top"]["fields"]][:2] == [
        "Кто запускает",
        "Чем кончается",
    ]
    assert data["sections"][0]["tables"][0]["rows"][0]["id"] == "click"
    assert len(data["process"]["participants"]) == 4
    assert data["process"]["stages"][1]["arrows"][0]["number"] == "2.1"
    assert all("to_path" in link for link in data["links"])


def test_cli_refs(capsys):
    spec = "md/ASIS/orders/storage/orders.md#status"
    assert mapdoc.main(["--root", str(SAMPLE), "--refs", spec]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0] == (
        "ASIS/orders/storage/orders.md#status · колонка «status» · хранилище «orders»"
    )
    # номер строки в выводе есть, но тест к нему не привязан: строки документа могут сдвинуться
    step = (
        r"  пишет · шаг «Списывает деньги» · срез «orders · Создание заказа»"
        r" · ASIS/orders/processes/order-create\.md#charge:\d+ · поле «Пишет»"
    )
    assert any(re.fullmatch(step, ln) for ln in lines)
    assert any(
        ln.startswith("  пишет · фоновая работа «Закрывает брошенные заказы»")
        for ln in lines
    )
    whole = lines.index(
        next(ln for ln in lines if ln.startswith("ссылаются на документ"))
    )
    assert any("шаг «Записывает заказ»" in ln for ln in lines[whole:])
    assert any(ln.startswith("  «Создание заказа» (order-create)") for ln in lines)

    # путь внутри мира — «как есть»; у метода видно, кто зовёт его через связь
    assert (
        mapdoc.main(
            ["--root", str(SAMPLE), "--refs", "orders/methods/orders-create.md"]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "зовут через связь:" in out
    assert "· через web/links/orders.md#orders-create" in out


def test_cli_exit_codes(tmp_path, capsys):
    assert mapdoc.main(["--root", str(SAMPLE), "--dump", "md/ASIS/nope.md"]) == 1
    assert "документа нет в карте" in capsys.readouterr().err
    assert mapdoc.main(["--root", str(SAMPLE), "--refs", "orders/service.md#nope"]) == 1
    assert "якоря #nope нет" in capsys.readouterr().err
    # корень без md/ — понятная ошибка, код 2
    assert mapdoc.main(["--root", str(tmp_path), "--list"]) == 2
    captured = capsys.readouterr()
    assert "нет папки md/" in captured.err and captured.out == ""
    # ошибки разбора — код 1 у --list
    root = make_map(tmp_path, {"map/md/ASIS/shop/odd/x.md": "# x\n"})
    assert mapdoc.main(["--root", str(root), "--list"]) == 1
    out = capsys.readouterr().out
    assert "тип не определён — 1" in out
    assert "md/ASIS/shop/odd/x.md · путь не подходит" in out


def test_cli_as_script_prints_utf8():
    assert (mapdoc.default_root() / "project" / "settings.yaml").is_file()
    run = subprocess.run(
        [
            sys.executable,
            str(TOOLS / "mapdoc.py"),
            "--root",
            str(SAMPLE),
            "--dump",
            "ASIS/orders/jobs/close-stale.md",
        ],
        capture_output=True,
    )
    assert run.returncode == 0, run.stderr.decode("utf-8", errors="replace")
    data = json.loads(run.stdout.decode("utf-8"))
    assert data["title"] == "Закрывает брошенные заказы"
    assert [f["name"] for f in data["top"]["fields"]] == [
        "Когда",
        "Читает",
        "Пишет",
        "Проблемы",
        "Код",
    ]
