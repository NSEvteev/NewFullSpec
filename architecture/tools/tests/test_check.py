"""Тесты check.py — проверки карты.

Зачем. Проверка, которая перестала срабатывать, молчит так же, как проверка, которой не на что ругаться, —
разницу видно только на порче. А проверка, которая начала срабатывать зря, видна на чистом образце. Две стороны
держат проверки честными.

Что проверяет.
  Чистый образец ../samples/good проходит без ошибок — с фактами сервисов, которые в нём лежат.
  Каждый испорченный образец ../samples/bad/<номер>-<имя>/ ловится своей ошибкой и только ею:
    case.yaml   — правка копии чистого образца (пути — от good/): copy — скопировать файл; remove — удалить
                  файлы; replace — заменить old на new (old встречается в файле ровно один раз); add — новый
                  файл целиком. Шапка-комментарий — что испорчено. Факты сервисов лежат в самом образце;
    expect.txt  — что обязана сказать проверка: строка «код · кусок текста ошибки» или «путь[:раздел] · код ·
                  кусок текста». Номер папки — номер проверки: её код стоит в каждой строке, ошибок с другим
                  кодом на образце быть не должно.
  Суммы: изменившийся текст функции, приём одной записи и всех, суммы документов изменения.
  Пока идёт изменение: документ «как есть» с новой версией в md/TOBE с кодом не сверяется.
  Полнота по фактам: таблицы, колонки, единицы — на маленькой карте.
  Объект: каждое правило шаблона object.md — на маленькой карте, по порче на случай; объект без хранилища.
  Командная строка: вид строки ошибки, коды выхода, --accept, --staged (на своём репо git во временной папке).
  Предупреждения «слово»: ключи words и qualifiers настроек проекта — на маленькой карте: что ловится и что нет,
  место в выводе после ошибок, код выхода, --doc и --staged; без ключей проверка молчит.

Кто пишет: вместе с правкой check.py; новая проверка — с новой папкой в ../samples/bad. В репо тесты ничего не
пишут: образец копируется во временную папку pytest.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_check.py -q
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import check  # noqa: E402
import mapdoc  # noqa: E402

GOOD = TOOLS / "samples" / "good"
BAD = TOOLS / "samples" / "bad"
CASES = sorted(p for p in BAD.iterdir() if (p / "case.yaml").is_file())
MD = "architecture/md"
GET = f"{MD}/ASIS/orders/methods/orders-get.md"


def copy_good(tmp: Path) -> Path:
    """Копия чистого образца во временной папке: возвращает папку good (корень репо образца)."""
    dst = tmp / "good"
    shutil.copytree(GOOD, dst, ignore=shutil.ignore_patterns("html", "__pycache__"))
    return dst


def edit(dst: Path, rel: str, old: str, new: str) -> None:
    path = dst / rel
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (
        f"{rel}: «{old[:40]}» встречается {text.count(old)} раз"
    )
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def spoil(case: Path, dst: Path) -> None:
    """Портит копию образца по case.yaml."""
    spec = yaml.safe_load((case / "case.yaml").read_text(encoding="utf-8")) or {}
    assert set(spec) <= {"copy", "remove", "replace", "add"}, case.name
    for item in spec.get("copy") or []:
        (dst / item["to"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dst / item["from"], dst / item["to"])
    for rel in spec.get("remove") or []:
        (dst / rel).unlink()
    for item in spec.get("replace") or []:
        edit(dst, item["file"], item["old"], item["new"])
    for rel, content in (spec.get("add") or {}).items():
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        (dst / rel).write_text(content, encoding="utf-8", newline="\n")


def expected(case: Path) -> list[tuple[str, str, str]]:
    """Строки expect.txt: (путь[:раздел] или "", код, кусок текста)."""
    out = []
    for line in (case / "expect.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split(" · ", 2)
        if len(parts) == 3 and parts[0].startswith(("md/", "project/")):
            out.append((parts[0], parts[1], parts[2]))
        else:
            code, _, text = line.partition(" · ")
            out.append(("", code, text))
    return out


def place(found: check.Finding) -> str:
    return f"{found.path}:{found.section}" if found.section else found.path


def run(dst: Path) -> list[check.Finding]:
    return check.run(mapdoc.load(dst / "architecture"))


def codes(found: list[check.Finding]) -> set[str]:
    return {item.code for item in found}


def texts(found: list[check.Finding], code: str) -> list[str]:
    return [str(item) for item in found if item.code == code]


# ─── чистый и испорченные образцы ──────────────────────────────────────────────────────────────────


def test_good_sample_is_clean():
    found = check.run(mapdoc.load(GOOD / "architecture"))
    assert [str(item) for item in found] == []


def test_good_sample_with_facts_is_clean(tmp_path):
    dst = copy_good(tmp_path)
    assert [str(item) for item in run(dst)] == []
    # факты читаются: служебный метод и служебные колонки пропущены, остальное описано
    facts = json.loads((dst / MD / "ASIS/orders/.facts.json").read_text("utf-8"))
    lists = check.fact_lists(facts)
    assert sorted(lists) == ["methods", "settings", "tables"]
    assert len(lists["methods"]) == 3 and len(lists["settings"]) == 3


def test_generated_documents_are_not_checked(tmp_path):
    # оглавления собирает сборщик: их разбор, ссылки и шаблон сверяет он сам
    dst = copy_good(tmp_path)
    asis = dst / MD / "ASIS"
    note = "<!-- собрано, руками не править -->\n"
    (asis / "index.md").write_text(
        note
        + "# Магазин\n\n## Сервисы\n\n- [нет такого](nope/service.md)\nКод: мимо\n",
        encoding="utf-8",
    )
    (asis / "orders" / "index.md").write_text(
        note + "# orders — оглавление\n\n- [нет](methods/nope.md#x)\n", encoding="utf-8"
    )
    model = mapdoc.load(dst / "architecture")
    assert model.docs["ASIS/index.md"].type == "система"
    assert model.errors  # разбор о них говорит, проверка — нет
    assert check.run(model) == []


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_bad_sample_fires(case, tmp_path):
    dst = copy_good(tmp_path)
    spoil(case, dst)
    found = run(dst)
    shown = "\n".join(str(item) for item in found)
    code = check.CODES[int(case.name.split("-", 1)[0])]
    wanted = expected(case)
    assert wanted, f"{case.name}: expect.txt пуст"
    for where, name, text in wanted:
        assert name == code, (
            f"{case.name}: в expect.txt код «{name}», а папка — «{code}»"
        )
        hit = [
            item
            for item in found
            if item.code == name
            and text in item.text
            and (not where or where == place(item))
        ]
        assert hit, f"{case.name}: нет ошибки «{where} · {name} · {text}»:\n{shown}"
    assert codes(found) == {code}, f"{case.name}: есть ошибки с другим кодом:\n{shown}"


def test_every_check_has_a_bad_sample():
    covered = {int(case.name.split("-", 1)[0]) for case in CASES}
    assert covered == set(check.CODES)
    assert len(set(check.CODES.values())) == len(check.CODES)
    for case in CASES:
        head = (case / "case.yaml").read_text(encoding="utf-8").splitlines()[0]
        code = check.CODES[int(case.name.split("-", 1)[0])]
        assert head.startswith("# Испорченный образец: проверка"), case.name
        assert f"«{code}»" in head, case.name


# ─── суммы ─────────────────────────────────────────────────────────────────────────────────────────

GET_ORDER = "src/orders/orders/service.py::get_order"


def test_sums_changed_then_accepted(tmp_path, capsys):
    dst = copy_good(tmp_path)
    root = ["--root", str(dst / "architecture")]
    edit(dst, "src/orders/orders/service.py", ").scalar_one_or_none()", ").one()")
    found = run(dst)
    assert codes(found) == {check.SUM}
    assert [place(item) for item in found] == ["md/ASIS/orders/methods/orders-get.md"]
    assert found[0].text.startswith(
        f"сверить: метод «GET /api/v1/orders/{{order_id}}» — изменилась `{GET_ORDER}`"
    )
    assert f"check.py --accept {GET_ORDER}" in found[0].text
    assert check.main(root) == 1
    capsys.readouterr()
    # принять можно только то, на что ведёт «Код:» и что есть в коде
    assert check.main([*root, "--accept", "src/orders/orders/service.py::nope"]) == 1
    assert "не ведёт ни один «Код:»" in capsys.readouterr().err
    assert run(dst) == found
    assert check.main([*root, "--accept", GET_ORDER]) == 0
    assert "всего 22, новых 0, изменённых 1, убрано 0" in capsys.readouterr().out
    assert run(dst) == []
    # сдвиг функции в файле сумму не меняет
    edit(dst, "src/orders/orders/service.py", "MAX_ITEMS = 50", "\n\nMAX_ITEMS = 50")
    assert run(dst) == []


def test_sums_file_missing_and_accept_all(tmp_path, capsys):
    dst = copy_good(tmp_path)
    root = ["--root", str(dst / "architecture")]
    sums = dst / MD / ".sums.json"
    before = json.loads(sums.read_text(encoding="utf-8"))
    assert set(before) == {"about", "sums"} and len(before["sums"]) == 22
    sums.unlink()
    found = run(dst)
    assert [str(item) for item in found] == [
        "md/.sums.json · сумма · файла сумм нет, а ссылок «Код:» на код — 11: сверь"
        " документы с кодом и запиши суммы — check.py --accept"
    ]
    assert check.main([*root, "--accept"]) == 0
    assert "всего 11, новых 11" in capsys.readouterr().out
    # записаны суммы сверяемых документов; суммы кода документов, которые изменение меняет, заново не берутся
    after = json.loads(sums.read_text(encoding="utf-8"))
    assert after["about"] == before["about"] and len(after["sums"]) == 11
    assert after["sums"].items() <= before["sums"].items()
    assert sums.read_bytes().endswith(b"}\n") and b"\r" not in sums.read_bytes()
    sums.write_text("{не json", encoding="utf-8")
    assert [item.path for item in run(dst)] == ["md/.sums.json"]
    assert "не читается" in run(dst)[0].text


def test_accept_all_keeps_sums_of_the_change(tmp_path, capsys):
    # на post_order ведут только документы, которые изменение меняет: его сумму «принять всё» не трогает
    dst = copy_good(tmp_path)
    root = ["--root", str(dst / "architecture")]
    sums = dst / MD / ".sums.json"
    data = json.loads(sums.read_text(encoding="utf-8"))
    data["sums"]["src/orders/orders/api.py::post_order"] = "было"
    data["sums"]["src/orders/orders/api.py::health"] = "никто не ссылается"
    sums.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert run(dst) == []
    assert check.main([*root, "--accept"]) == 0
    assert "всего 22, новых 0, изменённых 0, убрано 1" in capsys.readouterr().out
    after = json.loads(sums.read_text(encoding="utf-8"))["sums"]
    assert after["src/orders/orders/api.py::post_order"] == "было"
    assert "src/orders/orders/api.py::health" not in after
    # поимённо принимается и запись документа изменения
    name = "src/orders/orders/api.py::post_order"
    assert check.main([*root, "--accept", name]) == 0
    after = json.loads(sums.read_text(encoding="utf-8"))["sums"]
    assert after[name] != "было" and len(after[name]) == 16


def test_changed_documents_are_not_checked_against_code(tmp_path):
    # блок переписал код: документ «как есть» с новой версией в md/TOBE и сама новая версия ошибок не дают
    dst = copy_good(tmp_path)
    edit(dst, "src/orders/orders/api.py", "async def post_order(", "async def make(")
    edit(
        dst, "src/orders/orders/startup.py", "async def on_startup()", "async def up()"
    )
    assert run(dst) == []
    # а нетронутый документ «как есть» сверяется
    edit(dst, "src/orders/orders/api.py", "async def read_order(", "async def read(")
    found = run(dst)
    assert codes(found) == {check.SYMBOL}
    assert [place(item) for item in found] == ["md/ASIS/orders/methods/orders-get.md"]
    assert "имени read_order нет в файле" in found[0].text


# ─── маленькие карты ───────────────────────────────────────────────────────────────────────────────


def make_map(tmp_path: Path, files: dict[str, str]) -> Path:
    """Пишет карту во временную папку: ключ — путь от корня репо этой карты; возвращает корень карты."""
    base = {
        "map/project/services.yaml": "shop:\n  kind: service\n  root: src/shop\n",
        "map/project/settings.yaml": (
            "name: Лавка\nunits: [рубли, штуки]\n"
            "service_names:\n  columns: [id]\n  methods: [GET /health]\n"
        ),
        "map/md/ASIS/shop/service.md": "# shop\n\nЛавка.\n",
    }
    for rel, text in {**base, **files}.items():
        path = tmp_path / "repo" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return tmp_path / "repo" / "map"


ITEMS = (
    "# items\n\nТовары.\n\nВид: таблица\nЕдиницы:\n- `price` — рубли\n"
    "Код: `src/shop/models.py::Item`\n\n## price {#price}\n\nЦена.\n\n"
    "## color {#color}\n\nЦвет.\n"
)
SHOP_FACTS = {
    "service": "shop",
    "parts": ["db", "router"],
    "db": {
        "tables": [
            {
                "name": "items",
                "columns": [
                    {"name": "id", "type": "integer"},
                    {"name": "price", "type": "numeric(10,2)"},
                    {"name": "qty", "type": "INTEGER"},
                    {"name": "title", "type": "varchar"},
                ],
            },
            {"name": "carts", "ref": "src/shop/models.py:9", "columns": []},
        ]
    },
    "router": {
        "pages": [{"path": "/items"}],
        "methods": [{"method": "GET", "path": "/health"}],
    },
}


def test_facts_tables_columns_units_and_pages(tmp_path):
    files = {
        "map/md/ASIS/shop/storage/items.md": ITEMS,
        "map/md/ASIS/shop/storage/cache.md": (
            "# cache\n\nКэш.\n\nВид: ключ Redis\nКод: `src/shop/models.py::Item`\n"
        ),
        "map/md/ASIS/shop/.facts.json": json.dumps(SHOP_FACTS, ensure_ascii=False),
        "src/shop/models.py": "class Item:\n    price = 1\n",
    }
    found = check.run(mapdoc.load(make_map(tmp_path, files)))
    got = texts(found, check.FACTS)
    assert len(got) == 4, "\n".join(got)
    assert got[0].startswith(
        "md/ASIS/shop/pages · полнота · экран /items есть в коде, а документа нет"
    )
    assert got[1].startswith(
        "md/ASIS/shop/storage · полнота · таблица carts есть в коде"
        " (src/shop/models.py:9), а документа нет"
    )
    assert got[2].startswith(
        "md/ASIS/shop/storage/items.md · полнота · числовая колонка `qty` без единицы"
    )
    assert got[3].startswith(
        "md/ASIS/shop/storage/items.md:color · полнота · колонки color нет в таблице"
    )
    # хранилище другого вида с фактами не сверяется; списки берутся из раздела любой части
    assert sorted(check.fact_lists(SHOP_FACTS)) == ["methods", "pages", "tables"]
    # битые факты — одна понятная ошибка
    (tmp_path / "repo/map/md/ASIS/shop/.facts.json").write_text("{", encoding="utf-8")
    broken = texts(check.run(mapdoc.load(tmp_path / "repo" / "map")), check.FACTS)
    assert len(broken) == 1 and "факты не читаются" in broken[0]


def test_template_conditions_from_words(tmp_path):
    files = {
        "map/project/services.yaml": (
            "shop:\n  kind: service\n  code: false\nmoney:\n  kind: package\n  code: false\n"
        ),
        "map/md/ASIS/money/service.md": "# money\n\nПакет денег.\n",
        "map/md/ASIS/shop/methods/stream.md": (
            "# GET /stream\n\nПоток событий.\n\nГруппа: Товары\nВид: поток SSE\nДоступ: всем\n"
        ),
        "map/md/ASIS/shop/storage/items.md": (
            "# items\n\nТовары.\n\nВид: таблица\nЕдиницы:\n- `price` — тугрики\n\n"
            "## at {#At}\n\nХранится: в UTC\n\n## без якоря\n\nТекст.\n"
        ),
        "map/md/ASIS/shop/problems/slow.md": (
            "# Медленно\n\nВажность: низкая\nПроверено: по коду\n"
            "Смотри: [другая](../../money/service.md)\n"
        ),
        "map/md/ASIS/shop/settings.md": (
            "# Настройки shop\n\n## Зашито в коде\n\n### LIMIT {#limit}\n\nПредел.\n\n"
            "## Настройки\n\n### URL {#url}\n\nАдрес.\n"
        ),
    }
    found = check.run(mapdoc.load(make_map(tmp_path, files)))
    assert codes(found) == {check.TEMPLATE}
    got = "\n".join(texts(found, check.TEMPLATE))
    assert "money/service.md · шаблон · у общего пакета обязателен раздел" in got
    assert "stream.md · шаблон · у потока (поле «Вид:») обязательны «События:»" in got
    assert "единица «тугрики» у `price` не из списка units" in got
    assert "items.md:At · шаблон · якорь {#At}" in got
    assert (
        "items.md:At · шаблон · у колонки-момента нужны все три поля — нет «Означает:», «Пример:»"
        in got
    )
    assert "items.md:без якоря · шаблон · у раздела «без якоря» нет якоря" in got
    assert "settings.md:limit · шаблон · нет обязательного поля «Значение:»" in got
    assert (
        "settings.md:Настройки · шаблон · раздел «Настройки» стоит после «Зашито в коде»"
        in got
    )
    # у проблемы с «Смотри:» текста нет — это не ошибка
    assert "slow.md" not in got


OBJECT_MAP = {
    "map/project/services.yaml": (
        "shop:\n  kind: service\n  code: false\nweb:\n  kind: frontend\n  code: false\n"
    ),
    "map/md/ASIS/shop/methods/items-list.md": (
        "# GET /items\n\nОтдаёт товары.\n\nГруппа: Товары\nДоступ: всем\n"
    ),
    "map/md/ASIS/shop/storage/items.md": "# items\n\nТовары.\n\nВид: таблица\n",
    "map/md/ASIS/web/service.md": "# web\n\nВитрина.\n",
    "map/md/ASIS/web/storage/cart.md": (
        "# cart\n\nКорзина.\n\nВид: память браузера\nГде: постоянно\n"
    ),
    "map/md/ASIS/web/pages/items.md": (
        "# /items\n\nТовары.\n\nКому виден: всем\nВидит: товары\nМожет: смотреть\n"
    ),
}
ITEM_OBJECT = (
    "# items\n\nТовар лавки.\n\nХранилище: [items](../storage/items.md)\n\n"
    "## Свойства\n\n- `state` — есть ли товар. Задаёт: человек. Значения: «on» / «off».\n\n"
    "## Переходы\n\n- `state`: «on» → «off» — изменить — продавец\n\n"
    "## Действия\n\n"
    "- создать — `POST /items` — никто — нет\n"
    "- список — `GET /items` — все — [GET /items](../methods/items-list.md)\n"
    "- один — `GET /items/{id}` — никто — нет\n"
    "- изменить — `PATCH /items/{id}` — никто — нет\n"
    "- удалить — `DELETE /items/{id}` — никто — нет\n\n"
    "## Где видно\n\n- [/items](../../web/pages/items.md) — список товаров\n"
)
LIST = "- список — `GET /items` — все — [GET /items](../methods/items-list.md)\n"
# Порча документа объекта: (что заменить, на что) → куски строк, которые обязана сказать проверка 3.
OBJECT_SPOILS = {
    "чужое хранилище": (
        ("](../storage/items.md)", "](../../web/storage/cart.md)"),
        ["items.md · шаблон · «Хранилище:» ведёт на хранилище сервиса web"],
    ),
    "хранилище — метод": (
        ("](../storage/items.md)", "](../methods/items-list.md)"),
        [
            "«Хранилище:» ведёт на метод «GET /items»: нужна ссылка на документ хранилища"
        ],
    ),
    "хранилище словами": (
        ("[items](../storage/items.md)", "таблица items"),
        ["«Хранилище:» — «таблица items»: нужна одна ссылка"],
    ),
    "свойство без значений": (
        (" Значения: «on» / «off».", ""),
        [
            "items.md:Свойства · шаблон · у свойства `state` нет «Значения:»",
            "items.md:Переходы · шаблон · переход по свойству `state`, а его значения"
            " — не перечень",
        ],
    ),
    "переход по чужому свойству": (
        ("- `state`: «on»", "- `stat`: «on»"),
        ["переход по свойству `stat`, а в «Свойства» его нет"],
    ),
    "действия не по порядку": (
        (
            "- создать — `POST /items` — никто — нет\n" + LIST,
            LIST + "- создать — `POST /items` — никто — нет\n",
        ),
        [
            "действия идут не по шаблону: сейчас список, создать, один, изменить, удалить"
        ],
    ),
    "действие дважды": (
        (
            "никто — нет\n\n## Где",
            "никто — нет\n- один — `GET /items/x` — все — нет\n\n## Где",
        ),
        ["items.md:Действия · шаблон · действие «один» стоит 2 раза"],
    ),
    "итог словами": (
        (
            "- один — `GET /items/{id}` — никто — нет",
            "- один — `GET /items/{id}` — все — потом",
        ),
        ["действие «один»: итог «потом» — нужна ссылка на документ метода"],
    ),
    "итог — хранилище": (
        ("[GET /items](../methods/items-list.md)", "[items](../storage/items.md)"),
        ["действие «список»: итог ведёт на хранилище «items»"],
    ),
    "экран — метод": (
        ("[/items](../../web/pages/items.md)", "[/items](../methods/items-list.md)"),
        ["items.md:Где видно · шаблон · «/items» ведёт на метод «GET /items»"],
    ),
    "нет в свойствах": (
        ("- `state` — есть ли товар. Задаёт: человек. Значения: «on» / «off».", "нет"),
        [
            "в разделе «Свойства» слово «нет» не пишется",
            "переход по свойству `state`, а в «Свойства» его нет",
        ],
    ),
    "пустые переходы": (
        ("- `state`: «on» → «off» — изменить — продавец\n", ""),
        ["items.md:Переходы · шаблон · раздел «Переходы» пустой: допиши пункты или"],
    ),
    "пометка в карте": (
        ("- создать — `POST", "- (открыто) создать — `POST"),
        [
            "items.md:Действия · шаблон · строка 17: пометка (открыто) в карте не пишется"
        ],
    ),
}


def test_object_rules_on_small_map(tmp_path):
    files = {**OBJECT_MAP, "map/md/ASIS/shop/objects/items.md": ITEM_OBJECT}
    root = make_map(tmp_path, files)
    assert [str(item) for item in check.run(mapdoc.load(root))] == []
    # объект, который не хранится, — «Хранилище: нет»
    edit(
        root.parent,
        "map/md/ASIS/shop/objects/items.md",
        "[items](../storage/items.md)",
        "нет",
    )
    assert [str(item) for item in check.run(mapdoc.load(root))] == []


@pytest.mark.parametrize("name", OBJECT_SPOILS)
def test_object_rules_fire(tmp_path, name):
    (old, new), wanted = OBJECT_SPOILS[name]
    assert ITEM_OBJECT.count(old) == 1, name
    files = {
        **OBJECT_MAP,
        "map/md/ASIS/shop/objects/items.md": ITEM_OBJECT.replace(old, new),
    }
    found = check.run(mapdoc.load(make_map(tmp_path, files)))
    got = texts(found, check.TEMPLATE)
    assert codes(found) == {check.TEMPLATE}, "\n".join(str(item) for item in found)
    for piece in wanted:
        assert any(piece in line for line in got), f"{piece}\n" + "\n".join(got)
    assert len(got) == len(wanted), "\n".join(got)


def test_home_code_and_tobe_world_on_small_map(tmp_path):
    files = {
        "map/md/ASIS/shop/methods/items-get.md": (
            "# GET /items\n\nОтдаёт товары.\n\nГруппа: Товары\nДоступ: всем\n"
            "Читает: [items](../storage/items.md)\nКод: `src/shop/api.py::items`\n"
        ),
        "map/md/ASIS/shop/storage/items.md": (
            "# items\n\nТовары.\n\nВид: таблица\nКод: `src/shop/api.py`\n"
        ),
        "map/md/ASIS/shop/problems/slow.md": (
            "# Медленно\n\nВажность: низкая\nПроверено: по коду\n"
            "Смотри: [товары](../storage/items.md)\nКод: `src/shop/api.py`\n"
        ),
        "map/md/ASIS/_processes/show.md": (
            "# Показ\n\nЧеловек смотрит товары.\n\nКто запускает: человек\n"
            "Чем кончается: видит товары\nРаботает ли сейчас: да\n"
            "Участники: человек · [shop](../shop/service.md)\n\n## Показать {#show}\n\n"
            "| id | кто → кому | что | как | вид | внутри |\n|---|---|---|---|---|---|\n"
            "| get | человек → shop | товары | [GET /items](../shop/methods/items-get.md)"
            " | запрос | |\n"
        ),
        # в «как будет» у метода появляется шаг: его «Читает:» в документе «как есть» станет лишним
        "map/md/TOBE/shop/processes/show.md": (
            "# shop · Показ\n\nОтдаёт товары.\n\n## Отдаёт товары {#give}\n\nЧитает таблицу.\n"
            "Обрабатывает: [GET /items](../methods/items-get.md)\n"
            "Читает: [items](../storage/items.md)\nКод: `src/shop/api.py::give`\n"
        ),
        "src/shop/api.py": "def items():\n    return []\n",
    }
    root = make_map(tmp_path, files)
    assert check.main(["--root", str(root), "--accept"]) == 0
    found = check.run(mapdoc.load(root))
    by_code = {code: texts(found, code) for code in codes(found)}
    assert set(by_code) == {
        check.HOME,
        check.CODE,
        check.RELATION,
        check.STEP,
        check.TOBE,
    }
    assert by_code[check.HOME] == [
        "md/TOBE/shop/processes/show.md · дом · документ не стоит ни на одной странице:"
        " нет md/TOBE/change.md — главного документа страницы изменения"
    ]
    assert len(by_code[check.CODE]) == 1
    assert (
        "slow.md · код · у проблемы с «Смотри:» поля «Код:» нет"
        in by_code[check.CODE][0]
    )
    # ошибка нетронутого документа «как есть», которая появляется только в мире «как будет»
    assert len(by_code[check.RELATION]) == 1
    relation = by_code[check.RELATION][0]
    assert relation.startswith(
        "md/ASIS/shop/methods/items-get.md · связи · у типа «метод» «Читает:»"
    )
    assert "шаг «Отдаёт товары» · срез «shop · Показ»" in relation
    assert relation.endswith(check.AFTER_CHANGE)
    # шаг нового среза не стоит во «внутри» процесса; документ не стоит в блоке
    assert (
        "show.md:give · шаги · шаг не стоит ни в одном «внутри»"
        in by_code[check.STEP][0]
    )
    assert "документ не стоит ни в одном блоке работ" in by_code[check.TOBE][0]


def test_count_phrases():
    count = check.count_phrases
    assert count("") == 0
    assert count("Одна фраза.") == 1
    assert count("Без точки") == 1
    assert count("Первая. Вторая! Третья? Четвёртая…") == 4
    assert count("Цена `a.b. c` — 2.5 доллара. Дальше [x. y](a.md#b.c) текст.") == 2
    assert count("Сказал «да.» И ушёл.") == 2
    assert count("Первая. Вторая без точки") == 2


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def test_cli_lines_and_exit_codes(tmp_path, capsys):
    assert check.main(["--root", str(GOOD / "architecture")]) == 0
    assert capsys.readouterr().out == "ошибок: 0\n"
    dst = copy_good(tmp_path)
    edit(dst, GET, "(../storage/orders.md)", "(../storage/order.md)")
    edit(dst, f"{MD}/ASIS/stock/processes/order-delivery.md", "{#task}", "")
    assert check.main(["--root", str(dst / "architecture")]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == f"ошибок: {len(out) - 1}" and len(out) > 2
    known = "|".join(check.CODES.values())
    for line in out[:-1]:
        assert re.fullmatch(rf"(md|project)/\S+?(:.+?)? · ({known}) · \S.*", line), line
    assert out[0].startswith("md/ASIS/_processes/order-delivery.md:take · ссылка · ")
    assert any(
        line.startswith(
            "md/ASIS/stock/processes/order-delivery.md:Заводит задание · шаблон · "
        )
        for line in out
    )
    # корень без md/ — неверный вызов
    assert check.main(["--root", str(tmp_path)]) == 2
    captured = capsys.readouterr()
    assert "нет папки md/" in captured.err and captured.out == ""
    with pytest.raises(SystemExit) as stop:
        check.main(["--root", str(dst / "architecture"), "--staged", "--accept"])
    assert stop.value.code == 2


def test_cli_as_script_prints_utf8():
    done = subprocess.run(
        [sys.executable, str(TOOLS / "check.py"), "--root", str(GOOD / "architecture")],
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", errors="replace")
    assert done.stdout.decode("utf-8").strip() == "ошибок: 0"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def test_staged_without_git_is_a_wrong_call(monkeypatch, capsys):
    monkeypatch.setattr(check, "staged_files", lambda root: None)
    assert check.main(["--root", str(GOOD / "architecture"), "--staged"]) == 2
    captured = capsys.readouterr()
    assert "git не ответил" in captured.err and captured.out == ""


@pytest.mark.skipif(shutil.which("git") is None, reason="нет git")
def test_staged_shows_changed_documents_and_those_who_link(tmp_path, capsys):
    # свой репо git во временной папке: репо проекта тест не трогает
    dst = copy_good(tmp_path)
    root = ["--root", str(dst / "architecture")]
    git(dst, "init", "-q")
    assert check.main([*root, "--staged"]) == 0
    capsys.readouterr()
    # три порчи: у хранилища пропал якорь, у метода — поле, у экрана — поле
    picks = f"{MD}/ASIS/stock/storage/picks.md"
    edit(dst, picks, "## items {#items}", "## items")
    edit(dst, picks, "## picked_at {#picked_at}", "## picked_at {#picked}")
    edit(dst, GET, "Доступ: без входа\n", "")
    edit(dst, f"{MD}/ASIS/web/pages/picking.md", "Кому виден: всем\n", "")
    assert check.main(root) == 1
    everything = capsys.readouterr().out.splitlines()[:-1]
    assert len(everything) == 4
    # в индексе — только хранилище: видны его ошибка и ошибка среза, который на него ссылается
    git(dst, "add", picks)
    assert check.main([*root, "--staged"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == "ошибок: 2"
    assert out[0].startswith(
        "md/ASIS/stock/processes/order-delivery.md:done · ссылка · "
    )
    assert "якоря #picked_at в цели нет" in out[0]
    assert out[1].startswith("md/ASIS/stock/storage/picks.md:items · шаблон · ")
    model = mapdoc.load(dst / "architecture")
    shown = check.touched(model, ["md/ASIS/stock/storage/picks.md", "project/x.yaml"])
    assert "md/ASIS/stock/storage/picks.md" in shown and "project/x.yaml" in shown
    assert "md/ASIS/stock/processes/order-delivery.md" in shown
    assert "md/ASIS/_processes/order-delivery.md" in shown
    assert "md/ASIS/orders/methods/orders-get.md" not in shown


# ─── один документ: --doc ──────────────────────────────────────────────────────────────────────────


def test_doc_shows_named_documents_and_those_who_link(tmp_path, capsys):
    """--doc — режим хука после правки md: ошибки названных документов и тех, кто на них ссылается."""
    dst = copy_good(tmp_path)
    root = ["--root", str(dst / "architecture")]
    picks = "md/ASIS/stock/storage/picks.md"
    assert check.main([*root, "--doc", picks]) == 0
    assert capsys.readouterr().out == "ошибок: 0\n"
    # те же три порчи, что у --staged: у хранилища пропал якорь, у метода — поле, у экрана — поле
    edit(dst, f"architecture/{picks}", "## items {#items}", "## items")
    edit(
        dst,
        f"architecture/{picks}",
        "## picked_at {#picked_at}",
        "## picked_at {#picked}",
    )
    edit(dst, GET, "Доступ: без входа\n", "")
    edit(dst, f"{MD}/ASIS/web/pages/picking.md", "Кому виден: всем\n", "")
    assert check.main(root) == 1
    assert len(capsys.readouterr().out.splitlines()) == 5
    # назван один документ: видны его ошибка и ошибка среза, который на него ссылается
    assert check.main([*root, "--doc", picks]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == "ошибок: 2"
    assert out[0].startswith(
        "md/ASIS/stock/processes/order-delivery.md:done · ссылка · "
    )
    assert out[1].startswith("md/ASIS/stock/storage/picks.md:items · шаблон · ")
    # путь — как у остальных команд: от папки md, внутри мира, полный путь файла; документов можно несколько
    for spec in (
        "ASIS/stock/storage/picks.md",
        "stock/storage/picks.md",
        str(dst / "architecture" / "md" / "ASIS" / "stock" / "storage" / "picks.md"),
    ):
        assert check.main([*root, "--doc", spec]) == 1
        assert capsys.readouterr().out.splitlines() == out
    assert check.main([*root, "--doc", picks, "md/ASIS/web/pages/picking.md"]) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "ошибок: 3"
    # документ без ошибок, на который никто с ошибкой не ссылается, — чисто, хотя карта с ошибками
    assert check.main([*root, "--doc", "md/ASIS/catalog/service.md"]) == 0
    assert capsys.readouterr().out == "ошибок: 0\n"


def test_doc_wrong_calls(tmp_path, capsys):
    root = ["--root", str(GOOD / "architecture")]
    # файла нет в md/ASIS и md/TOBE этой карты — неверный вызов, а не «ошибок нет»
    assert check.main([*root, "--doc", "md/ASIS/orders/methods/nothing.md"]) == 2
    captured = capsys.readouterr()
    assert "документа нет в карте: md/ASIS/orders/methods/nothing.md" in captured.err
    assert captured.out == ""
    assert check.main([*root, "--doc", "md/notes.md"]) == 2
    capsys.readouterr()
    for extra in (["--staged"], ["--accept"]):
        with pytest.raises(SystemExit) as stop:
            check.main([*root, "--doc", "md/ASIS/orders/service.md", *extra])
        assert stop.value.code == 2
    with pytest.raises(SystemExit):
        check.main([*root, "--doc"])


def test_doc_of_a_document_with_unknown_type(tmp_path, capsys):
    # md лежит в карте не по шаблону пути: документ есть, его ошибка разбора видна
    dst = copy_good(tmp_path)
    odd = dst / MD / "ASIS" / "orders" / "notes.md"
    odd.write_text("# Заметки\n\nТекст.\n", encoding="utf-8", newline="\n")
    assert check.main(["--root", str(dst / "architecture"), "--doc", str(odd)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == (
        "md/ASIS/orders/notes.md · разбор · путь не подходит ни под один тип документа"
    )


# ─── требования изменения и блоки без документов ───────────────────────────────────────────────────


def test_pending_mark_in_task_folder_fires(tmp_path):
    """Проверка 12 читает требования набором: файл по «Требования:» и md папки задачи рядом."""
    dst = copy_good(tmp_path)
    notes = dst / "_backlog" / "payment-retry" / "notes.md"
    notes.parent.mkdir(exist_ok=True)
    notes.write_text(
        "# Заметки\n\n- (не согласовано) Вернуть деньги сразу\n"
        "- слово о пометке **(открыто)** и «(открыто)» — не вопрос\n",
        encoding="utf-8",
        newline="\n",
    )
    found = run(dst)
    assert codes(found) == {check.TOBE}
    assert [item.text for item in found] == [
        "описание утверждено, а в требованиях _backlog/payment-retry/notes.md:3 стоит"
        " пометка (не согласовано): реши пункт с решающим и убери пометку"
    ]
    # не md в папке задачи — не требования
    notes.rename(notes.with_suffix(".txt"))
    assert run(dst) == []


def test_block_without_documents_passes(tmp_path):
    """Блок, который документов не меняет (проверка вживую, исправления по ревью), — без «Документы:»."""
    dst = copy_good(tmp_path)
    live = (
        "# проверка вживую на настоящих данных\n\n"
        "Весь путь заказа на настоящих данных: кода блок не меняет.\n\n"
        "Где: orders, web\nПосле: [web: ожидание оплаты](b2.md)\n\n"
        "## Что в коде\n\n- ничего: блок только проверяет\n\n"
        "## Тесты\n\n- заказ с молчащим шлюзом доходит до `paid` — проверка вживую\n\n"
        "## Готово, когда\n\n- вживую пройден весь путь заказа\n"
    )
    path = dst / MD / "TOBE" / "blocks" / "b3.md"
    path.write_text(live, encoding="utf-8", newline="\n")
    assert run(dst) == []
    model = mapdoc.load(dst / "architecture")
    assert [e for e in model.errors if "b3.md" in e] == []
    block = mapdoc.blocks(model)[-1]
    assert (block.id, block.docs, block.wave) == ("b3", [], 3)
    # проверка 12 прежняя: документ, который не стоит ни в одном блоке, — ошибка
    edit(
        dst,
        f"{MD}/TOBE/blocks/b2.md",
        " · [pending-order](../web/storage/pending-order.md)",
        "",
    )
    found = run(dst)
    assert [place(item) for item in found] == ["md/TOBE/web/storage/pending-order.md"]
    assert "документ не стоит ни в одном блоке работ" in found[0].text


# ─── предупреждения: слова ─────────────────────────────────────────────────────────────────────────

SHOP_MD = "md/ASIS/shop/service.md"


def words_map(tmp_path: Path, settings: str, files: dict[str, str]) -> Path:
    """Маленькая карта без кода: настройки проекта с ключами слов и документы с этими текстами."""
    base = {
        "map/project/services.yaml": "shop:\n  kind: service\n  code: false\n",
        "map/project/settings.yaml": "name: Лавка\n" + settings,
    }
    return make_map(tmp_path, {**base, **files})


def test_words_key_gives_warnings_and_keeps_exit_code(tmp_path, capsys):
    settings = (
        "words:\n  раннер: запускатель\n  API: методы сервиса\n"
        "  CLI: программа командной строки\n  воркер:\n"
    )
    service = (
        "# shop\n\n"
        "Лавка. Раннер зовёт API, а раннеры ждут.\n\n"
        "## Как устроен\n\n"
        "Имя `раннер`, ссылка [раннер API](service.md), путь /api/v1 и web-раннер —"
        " не слова; ApiClient и client_id — тоже.\n\n"
        "Здесь раннер назван дважды: раннер. Воркер один.\n\n"
        "```\nраннер в ограде\n```\n"
    )
    root = words_map(tmp_path, settings, {f"map/{SHOP_MD}": service})
    model = mapdoc.load(root)
    assert check.run(model) == []
    assert [str(item) for item in check.warnings(model)] == [
        f"{SHOP_MD} · слово · «Раннер» — замени: запускатель",
        f"{SHOP_MD} · слово · «раннеры» — замени: запускатель",
        f"{SHOP_MD} · слово · «API» — замени: методы сервиса",
        f"{SHOP_MD}:Как устроен · слово · «раннер» — замени: запускатель",
        f"{SHOP_MD}:Как устроен · слово · «Воркер» — замени простым словом",
    ]
    # предупреждения — после ошибок, итог — последней строкой; код выхода — по ошибкам
    assert check.main(["--root", str(root)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "ошибок: 0" and out[-1] == "предупреждений: 5"
    assert len(out) == 7 and all(" · слово · " in line for line in out[1:-1])
    edit(root.parent, f"map/{SHOP_MD}", "(service.md)", "(nope.md)")
    assert check.main(["--root", str(root)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert " · ссылка · " in out[0] and out[1] == "ошибок: 1"
    assert out[2].endswith("«Раннер» — замени: запускатель")
    assert out[-1] == "предупреждений: 5"


def test_qualifiers_key_wants_a_hint_in_the_same_phrase(tmp_path, capsys):
    settings = "qualifiers:\n  поток: [Redis, SSE]\n"
    service = (
        "# shop\n\n"
        "Лавка. Отдаёт поток заказов. Поток SSE отдаёт цены, а потоки `Redis` —"
        " остатки. Цены идут по SSE. Этого потока не видно!"
        " Ещё [поток](service.md) и многопоточность.\n"
    )
    root = words_map(tmp_path, settings, {f"map/{SHOP_MD}": service})
    model = mapdoc.load(root)
    assert check.run(model) == []
    assert [str(item) for item in check.warnings(model)] == [
        f"{SHOP_MD} · слово · «поток» — уточни в той же фразе: Redis, SSE",
        f"{SHOP_MD} · слово · «потока» — уточни в той же фразе: Redis, SSE",
    ]
    assert check.main(["--root", str(root)]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "предупреждений: 2"


def test_warnings_are_silent_without_keys_and_follow_named_documents(
    tmp_path, capsys, monkeypatch
):
    # ключей words и qualifiers в настройках нет — проверка молчит
    assert check.warnings(mapdoc.load(GOOD / "architecture")) == []
    slow = "md/ASIS/shop/problems/slow.md"
    files = {
        f"map/{SHOP_MD}": "# shop\n\nЛавка с раннером.\n",
        f"map/{slow}": (
            "# Воркер лавки отвечает медленно\n\n"
            "Важность: низкая\nПроверено: по коду\n\n"
            "Виден в [лавке](../service.md).\n"
        ),
    }
    settings = "words: {раннер: запускатель, воркер: фоновая задача}\n"
    root = words_map(tmp_path, settings, files)
    args = ["--root", str(root)]
    assert check.main(args) == 0
    assert capsys.readouterr().out.splitlines() == [
        "ошибок: 0",
        f"{slow} · слово · «Воркер» — замени: фоновая задача",
        f"{SHOP_MD} · слово · «раннером» — замени: запускатель",
        "предупреждений: 2",
    ]
    # --doc: предупреждения только названного документа, хотя проблема на него ссылается
    assert check.main([*args, "--doc", SHOP_MD]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "ошибок: 0",
        f"{SHOP_MD} · слово · «раннером» — замени: запускатель",
        "предупреждений: 1",
    ]
    assert check.main([*args, "--doc", "shop/problems/slow.md"]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        f"{slow} · слово · «Воркер» — замени: фоновая задача",
        "предупреждений: 1",
    ]
    # --staged: предупреждения только документов из индекса
    monkeypatch.setattr(check, "staged_files", lambda root: [slow])
    assert check.main([*args, "--staged"]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        f"{slow} · слово · «Воркер» — замени: фоновая задача",
        "предупреждений: 1",
    ]
