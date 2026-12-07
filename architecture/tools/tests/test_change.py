"""Тесты change.py — команд изменения: start, tobe, new, block, block-done, approve, land, rm, refs.

Зачем. Команды пишут в карту и переносят «как будет» в «как есть»: ошибка здесь — потерянный документ, битая
ссылка или «да», записанное поверх открытых вопросов.

Что проверяет. На копии образца ../samples/good во временной папке pytest, всегда с --no-git:
  весь путь изменения образца — «блоки» → block-done → «сдача» → land → «Изменения нет»: md/TOBE пуст, ушедший
  документ удалён, перенесённые документы побайтно те же, все ссылки md сверяются через mapdoc;
  документы «как будет» ссылаются на соседей теми же путями, что и после переноса;
  start на чистой копии, заготовки new и block из шаблонов, tobe, block-done, approve — что пишут и когда
  отказывают; отказы land и то, что отказ ничего не меняет; вызов check.py после переноса — на подставном
  скрипте; refs — кто ссылается и какие шаги и процессы проходят через документ;
  block-done и ссылки «Код:» документов блока: отказ со списком на образце (код блока b2 в образце не написан,
  поэтому остальные тесты отмечают его с --no-code), успех, когда имена в коде есть, блок без «Документы:»;
  start и бэклог: задача, не готовая к /dev (backlog.py ready), — отказ с причинами и ничего не записано;
  строка «в работе» в списке, а без списка — предупреждение; rm — что удаляет и когда отказывает.
Настоящие git и check.py тесты не зовут: git подменён, change.CHECK ведёт на файл во временной папке.

Кто пишет: вместе с правкой change.py. Образец тесты не меняют.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_change.py -q
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import change  # noqa: E402
import mapdoc  # noqa: E402
import where  # noqa: E402

SAMPLE = TOOLS / "samples" / "good"
REQUIREMENTS = "_backlog/payment-retry/README.md"
APPROVED = "Описание утверждено: 2026-10-20 · `7c1e4d2` · «да, делаем так»\n"
TODAY = date.today().isoformat()
NO_RETRY = "orders/problems/no-retry.md"
# Типы, которые заводит new: всё, что пишут руками в «как есть».
NEW_TYPES = [s for s in mapdoc.TYPES if not s.generated and "ASIS" in s.worlds]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Копия образца: корень репо; корень карты — repo / "architecture"."""
    skip = shutil.ignore_patterns("html", "__pycache__")
    return Path(shutil.copytree(SAMPLE, tmp_path / "repo", ignore=skip))


@pytest.fixture(autouse=True)
def no_real_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Настоящий check.py тесты не зовут: по умолчанию «рядом его нет»."""
    monkeypatch.setattr(change, "CHECK", tmp_path / "check-absent.py")


@pytest.fixture
def run(repo: Path, capsys: pytest.CaptureFixture):
    """change.py на копии образца: (код выхода, напечатанное)."""

    def call(*args: str) -> tuple[int, str]:
        code = change.main(["--root", str(repo / "architecture"), *args])
        got = capsys.readouterr()
        return code, got.out + got.err

    return call


@pytest.fixture
def ask(repo: Path, capsys: pytest.CaptureFixture):
    """where.py на копии образца без git: напечатанное."""

    def call(*args: str) -> str:
        where.main(["--root", str(repo / "architecture"), "--no-git", *args])
        return capsys.readouterr().out

    return call


class FakeGit:
    """Подставной git: помнит вызовы, отвечает именем ветки; switch удаётся или нет."""

    def __init__(self, branch: str = "main", switch: bool = True):
        self.branch, self.switch, self.calls = branch, switch, []

    def __call__(self, repo: Path, *args: str, timeout: int = 10) -> tuple[bool, str]:
        self.calls.append(args)
        if args == ("branch", "--show-current"):
            return True, self.branch
        if args == ("status", "--porcelain"):
            return True, ""
        if args[0] == "switch":
            return self.switch, "" if self.switch else "fatal: ветка уже есть"
        return False, f"неизвестная команда: {args}"


def md(repo: Path, world: str = "") -> Path:
    return repo / "architecture" / "md" / world


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"в {path.name} нет «{old}»"
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def append(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(text)


def snapshot(folder: Path) -> dict[str, bytes]:
    """Все файлы папки: путь → содержимое. По нему видно, что отказ ничего не изменил."""
    files = [p for p in folder.rglob("*") if p.is_file()]
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in files}


def clean(repo: Path) -> None:
    """Карта без идущего изменения: md/TOBE пуст."""
    shutil.rmtree(md(repo, "TOBE"))
    md(repo, "TOBE").mkdir()
    (md(repo, "TOBE") / ".gitkeep").touch()


def all_done(run) -> None:
    code, text = run(
        "block-done", "b2", "--commits", "1a2b3c4", "--summary", "вживую", "--no-code"
    )
    assert code == 0, text


# ─── весь путь изменения образца ───────────────────────────────────────────────────────────────────


def test_sample_change_goes_to_asis_without_touching_links(repo, run, ask):
    tobe, asis = md(repo, "TOBE"), md(repo, "ASIS")
    moving = {
        rel: data
        for rel, data in snapshot(tobe).items()
        if rel != "change.md" and not rel.startswith("blocks/")
    }
    assert len(moving) == 14 and (asis / NO_RETRY).is_file()

    assert "Шаг: блоки" in ask()
    code, text = run("land", "--no-git")
    assert code == 1 and "нельзя: не сделаны: b2" in text

    code, text = run(
        "block-done",
        "b2",
        "--commits",
        "1a2b3c4",
        "--summary",
        "вживую три пути",
        "--no-code",
    )
    assert code == 0
    assert "блоки: сделаны все 2 — шаг «сдача»" in text
    assert "Шаг: сдача" in ask()

    before = snapshot(md(repo))
    code, text = run("land", "--no-git")
    assert code == 0
    assert "  изменит: md/ASIS/orders/storage/orders.md" in text
    assert "  добавит: md/ASIS/orders/jobs/settle.md" in text
    assert f"  удалит из «как есть»: md/ASIS/{NO_RETRY}" in text
    assert "  удалит из md/TOBE: change.md" in text
    assert "в md/ASIS переедет 14 — изменённых 12, новых 2; уйдёт из md/ASIS 1" in text
    assert "ничего не изменено" in text
    assert snapshot(md(repo)) == before

    code, text = run("land", "--yes", "--no-git")
    assert code == 0, text
    assert "перенесено: md/TOBE пуст" in text and "без цели 0" in text
    assert "check.py рядом нет" in text
    assert [p.name for p in tobe.iterdir()] == [".gitkeep"]
    assert not (asis / NO_RETRY).exists()
    assert not (asis / "orders" / "problems").exists()  # опустевшая папка убрана
    # документы переехали как были: ни команда, ни руки ссылок не правили
    assert {rel: (asis / rel).read_bytes() for rel in moving} == moving

    model = mapdoc.load(repo / "architecture")
    assert [doc.path for doc in model.docs.values() if doc.world == "TOBE"] == []
    assert [e for e in model.errors if e.split(" · ")[0][8:] in moving] == []
    landed = [ln for rel in moving for ln in model.docs[f"ASIS/{rel}"].links]
    assert len(landed) > 50
    assert [f"{ln.doc}:{ln.line} {ln.raw}" for ln in landed if ln.problem] == []
    everywhere = mapdoc.links(model, "ASIS")
    assert [f"{ln.doc}:{ln.line} {ln.raw}" for ln in everywhere if ln.problem] == []
    assert mapdoc.refs(model, NO_RETRY) == []

    assert ask().startswith("Изменения нет")
    code, text = run("land", "--no-git")
    assert code == 1 and "изменения нет" in text


def test_whole_path_from_start_to_landing_by_commands(repo, run, ask):
    """Изменение образца заново, командами: что сессия написала бы руками, берётся из md/TOBE образца."""
    root, tobe, asis = repo / "architecture", md(repo, "TOBE"), md(repo, "ASIS")
    written = snapshot(tobe)
    clean(repo)
    assert ask().startswith("Изменения нет")
    name = "payment-retry"
    assert run("start", name, "Оплата с повтором", name, "--no-git")[0] == 0
    assert "Шаг: старт" in ask()

    for rel, data in written.items():
        if rel == "change.md":
            data = data.replace(APPROVED.encode(), b"")
        elif rel.startswith("blocks/"):
            assert run("block", Path(rel).stem, "заготовка")[0] == 0
            data = data.split("\nСделано:".encode())[0]
        elif (asis / rel).exists():
            code, text = run("tobe", f"md/ASIS/{rel}")
            assert code == 0 and "уже утверждено" not in text
        else:
            kind, service, stem = mapdoc.doc_type("TOBE", rel)
            assert run("new", kind, service, stem)[0] == 0
        assert (tobe / rel).is_file()
        (tobe / rel).write_bytes(data)
    assert "Шаг: описание" in ask()
    assert where.gate(where.read(root), "ready") == (True, "описание готово к «да»")

    assert run("approve", "--commit", "7c1e4d2", "--words", "да, делаем так")[0] == 0
    assert "Шаг: блоки" in ask() and "Можно делать одновременно: только b1" in ask()
    for block in ("b1", "b2"):
        code, _ = run(
            "block-done",
            block,
            "--commits",
            "3f9c2ab",
            "--summary",
            "тесты",
            "--no-code",
        )
        assert code == 0
    assert "Шаг: сдача" in ask()

    code, text = run("land", "--yes", "--no-git")
    assert code == 0, text
    assert ask().startswith("Изменения нет")
    assert [p.name for p in tobe.iterdir()] == [".gitkeep"]
    assert not (asis / NO_RETRY).exists()
    for rel, data in written.items():
        if rel != "change.md" and not rel.startswith("blocks/"):
            assert (asis / rel).read_bytes() == data
    model = mapdoc.load(root)
    assert [ln.raw for ln in mapdoc.links(model, "ASIS") if ln.problem] == []


def test_tobe_documents_link_as_they_will_after_landing():
    model = mapdoc.load(SAMPLE / "architecture")
    docs = [
        doc
        for doc in model.docs.values()
        if doc.world == "TOBE" and doc.type not in ("изменение", "блок работ")
    ]
    links = [(doc, link) for doc in docs for link in doc.links]
    assert len(docs) == 14 and len(links) > 50
    for doc, link in links:
        here = mapdoc.link_target("TOBE", doc.rel, link.raw)
        there = mapdoc.link_target("ASIS", doc.rel, link.raw)
        assert here == there, (
            f"{doc.path}:{link.line} {link.raw} — после переноса иначе"
        )
        assert link.to_world == "" and not link.problem
    assert where.broken_after(model) == []


# ─── start ─────────────────────────────────────────────────────────────────────────────────────────


def test_start_on_clean_map(repo, run, ask):
    clean(repo)
    code, text = run(
        "start", "payment-retry", "Оплата с повтором", "payment-retry", "--no-git"
    )
    assert code == 0, text
    assert "ветка change/payment-retry записана в change.md" in text
    tobe = md(repo, "TOBE")
    assert (tobe / "blocks").is_dir()
    assert (tobe / "change.md").read_text(encoding="utf-8").split("\n")[:7] == [
        "# Оплата с повтором",
        "",
        "<Что меняем и зачем — 2–4 фразы.>",
        "",
        "Ветка: `change/payment-retry`",
        f"Требования: [{REQUIREMENTS}](../../../{REQUIREMENTS})",
        "",
    ]
    model = mapdoc.load(repo / "architecture")
    doc = model.docs["TOBE/change.md"]
    assert doc.type == "изменение" and doc.title == "Оплата с повтором"
    assert [e for e in model.errors if e.startswith("md/TOBE/")] == []
    assert [f.name for f in doc.top.fields] == ["Ветка", "Требования"]
    assert [s.title for s in doc.sections] == [
        "Решения",
        "Уходят",
        "Не задеты",
        "Последствия",
    ]
    assert [ln.problem for ln in doc.links] == [""]  # ссылка на требования на месте
    state = where.read(repo / "architecture")
    assert state.step == "старт" and state.branch == "change/payment-retry"
    assert state.unread == [] and state.questions == []
    assert "Шаг: старт" in ask()

    code, text = run("start", "again", "Ещё одно", "payment-retry", "--no-git")
    assert code == 1 and "изменение уже идёт: «Оплата с повтором»" in text


def test_start_small(repo, run):
    clean(repo)
    code, _ = run(
        "start", "fix", "Мелкая правка", "payment-retry", "--small", "--no-git"
    )
    assert code == 0
    state = where.read(repo / "architecture")
    assert state.value("Размер") == "маленькое"
    assert [f.name for f in state.change.top.fields] == [
        "Ветка",
        "Требования",
        "Размер",
    ]


def test_start_refuses(repo, run):
    clean(repo)
    before = snapshot(md(repo))
    code, text = run("start", "pay", "Оплата", "no-such-theme", "--no-git")
    assert code == 1
    assert "_backlog/no-such-theme/README.md нет — задачу сначала записать" in text
    code, text = run("start", "Pay_1", "Оплата", "payment-retry", "--no-git")
    assert code == 2 and "латиницей" in text
    code, text = run("start", "pay", "  ", "payment-retry", "--no-git")
    assert code == 2 and "название изменения" in text
    assert snapshot(md(repo)) == before


def test_start_refuses_task_not_ready_for_dev(repo, run):
    """Та же проверка, что backlog.py ready: не готовую задачу в работу не берут, ничего не пишут."""
    clean(repo)
    before = snapshot(repo)
    code, text = run("start", "cancel", "Отмена заказа", "order-cancel", "--no-git")
    assert (code, text.splitlines()) == (
        1,
        [
            "нельзя: ворота start закрыты: изменения нет; задача order-cancel не готова"
            " к /dev — причин 1; довести: /backlog (python architecture/tools/backlog.py"
            " ready order-cancel)",
            "  _backlog/order-cancel/README.md — короткая задача («Вид: короткая»):"
            " дополнить до полной — /backlog",
        ],
    )
    # у объекта задачи пропало действие, а в требованиях — вопрос: обе причины названы
    obj = repo / "_backlog" / "payment-retry" / "objects" / "orders.md"
    edit(obj, "- изменить — `PATCH", "- поправить — `PATCH")
    append(repo / REQUIREMENTS, "\n- (открыто) **Сколько ждать**\n")
    code, text = run("start", "pay", "Оплата с повтором", "payment-retry", "--no-git")
    assert code == 1
    assert "задача payment-retry не готова к /dev — причин 2" in text
    assert (
        "  _backlog/payment-retry/objects/orders.md:21 — нет действия «изменить»"
        in text
    )
    assert f"  {REQUIREMENTS}:54 — (открыто) Сколько ждать" in text
    assert snapshot(md(repo)) == before_map(before)


def before_map(files: dict[str, bytes]) -> dict[str, bytes]:
    """Снимок папки карты md/ из снимка всего репо."""
    prefix = "architecture/md/"
    return {
        rel[len(prefix) :]: data
        for rel, data in files.items()
        if rel.startswith(prefix)
    }


def test_start_makes_branch_with_git(repo, run, monkeypatch):
    clean(repo)
    fake = FakeGit("main")
    monkeypatch.setattr(where, "git", fake)
    code, text = run("start", "pay", "Оплата", "payment-retry")
    assert code == 0 and "ветка change/pay — от текущей" in text
    assert fake.calls[-1] == ("switch", "-c", "change/pay")
    assert (md(repo, "TOBE") / "change.md").is_file()


def test_start_writes_nothing_when_branch_fails(repo, run, monkeypatch):
    clean(repo)
    before = snapshot(md(repo))
    monkeypatch.setattr(where, "git", FakeGit("main", switch=False))
    code, text = run("start", "pay", "Оплата", "payment-retry")
    assert code == 1 and "ветка change/pay не создана: fatal" in text
    monkeypatch.setattr(where, "git", FakeGit("change/old"))
    code, text = run("start", "pay", "Оплата", "payment-retry")
    assert code == 1 and "ворота start закрыты" in text
    assert snapshot(md(repo)) == before


# ─── tobe, new, block ──────────────────────────────────────────────────────────────────────────────


def test_tobe_copies_once(repo, run):
    rel = "orders/methods/orders-get.md"
    source, copy = md(repo, "ASIS") / rel, md(repo, "TOBE") / rel
    code, text = run("tobe", f"md/ASIS/{rel}")
    assert code == 0 and f"md/TOBE/{rel} — копия md/ASIS/{rel}" in text
    # в образце «да» уже есть: новое после него утверждается заново
    assert "описание уже утверждено: новое после «да»" in text
    assert copy.read_bytes() == source.read_bytes()
    append(copy, "правка\n")
    edited = copy.read_bytes()
    for spec in (
        f"md/ASIS/{rel}",
        f"ASIS/{rel}",
        rel,
        f"architecture\\md\\ASIS\\{rel}",
    ):
        code, text = run("tobe", spec)
        assert (
            code == 0
            and text == f"копия уже есть: md/TOBE/{rel} — ничего не изменено\n"
        )
    assert copy.read_bytes() == edited


def test_tobe_refuses(repo, run):
    before = snapshot(md(repo))
    code, text = run("tobe", "md/ASIS/orders/methods/nothing.md")
    assert code == 1 and "документа нет в «как есть»" in text
    code, text = run("tobe", "md/TOBE/orders/jobs/settle.md")
    assert code == 1 and "путь ведёт в md/TOBE" in text
    code, text = run("tobe", f"md/ASIS/{NO_RETRY}")
    assert code == 1 and "записан в «Уходят»" in text
    assert snapshot(md(repo)) == before
    clean(repo)
    code, text = run("tobe", "md/ASIS/orders/methods/orders-get.md")
    assert code == 1 and "изменения нет" in text


@pytest.mark.parametrize("spec", NEW_TYPES, ids=lambda spec: spec.template[:-3])
def test_new_gives_document_of_its_type(repo, run, spec):
    slots = [part for part in spec.path.split("/") if part.startswith("<")]
    parts = ["billing", "order-cancel"] if len(slots) == 2 else ["order-cancel"]
    rel = spec.path
    for slot, value in zip(slots, parts):
        rel = rel.replace(slot.removesuffix(".md"), value)
    code, text = run("new", spec.template.removesuffix(".md"), *parts)
    assert code == 0, text
    assert f"md/TOBE/{rel} из шаблона «{spec.name}»" in text
    model = mapdoc.load(repo / "architecture")
    doc = model.docs[f"TOBE/{rel}"]
    assert doc.type == spec.name
    # ошибка разбора у заготовки одна и только у настроек: два незаполненных якоря {#<имя>}
    errors = [e for e in model.errors if e.startswith(f"md/TOBE/{rel}")]
    assert all("{#<имя>} повторяется" in e for e in errors)
    assert len(errors) == (1 if spec.name == "настройки" else 0)
    assert doc.title and "<" in "".join(doc.top.text + [s.title for s in doc.sections])
    assert mapdoc.tobe_kind(model, doc) == "новый"
    code, text = run("new", spec.name, *parts)
    assert code == 1 and "уже есть" in text


def test_new_fills_what_is_known(repo, run):
    code, text = run("new", "срез", "stock", "order-create")
    assert code == 0
    assert "сервиса" not in text  # stock есть в реестре
    path = md(repo, "TOBE") / "stock" / "processes" / "order-create.md"
    assert path.read_text(encoding="utf-8").startswith("# stock · Создание заказа\n")
    code, text = run("new", "фоновая работа", "billing", "close-month")
    assert code == 0
    assert "сервиса billing нет в реестре project/services.yaml" in text
    code, text = run("new", "service", "billing")
    assert (
        (md(repo, "TOBE") / "billing" / "service.md")
        .read_text(encoding="utf-8")
        .startswith("# billing\n")
    )


def test_new_refuses(repo, run):
    before = snapshot(md(repo))
    code, text = run("new", "метод", "orders", "orders-get")
    assert code == 1 and "change.py tobe md/ASIS/orders/methods/orders-get.md" in text
    code, text = run("new", "метод", "orders")
    assert code == 2 and "ждёт: <сервис> <имя>" in text
    code, text = run("new", "процесс", "orders", "order-cancel")
    assert code == 2 and "ждёт: <процесс>" in text
    code, text = run("new", "изменение", "x")
    assert code == 2 and "нет типа «изменение»" in text
    code, text = run("new", "метод", "orders", "Orders_Get")
    assert code == 2 and "имя файла" in text
    assert snapshot(md(repo)) == before


def test_block_blank_is_not_done(repo, run):
    code, text = run("block", "3", "orders: отмена заказа")
    assert code == 0 and "md/TOBE/blocks/b3.md из шаблона" in text
    path = md(repo, "TOBE") / "blocks" / "b3.md"
    assert path.read_text(encoding="utf-8").startswith("# orders: отмена заказа\n")
    model = mapdoc.load(repo / "architecture")
    assert [e for e in model.errors if "blocks/b3.md" in e] == []
    block = next(b for b in mapdoc.blocks(model) if b.id == "b3")
    assert not block.done and block.title == "orders: отмена заказа"
    assert [s.title for s in model.docs[block.doc].sections] == [
        "Что в коде",
        "Тесты",
        "Готово, когда",
    ]
    code, text = run("block", "b3", "orders: ещё раз")
    assert code == 1 and "уже есть" in text
    code, text = run("block", "0", "orders: ноль")
    assert code == 2 and "номер блока" in text


def test_every_type_template_has_skeleton():
    for spec in [*NEW_TYPES, mapdoc.TYPE["изменение"], mapdoc.TYPE["блок работ"]]:
        lines = change.skeleton(spec.template)
        assert lines and lines[0].startswith("# "), spec.template


# ─── block-done, approve ───────────────────────────────────────────────────────────────────────────


def test_block_done_writes_last_line(repo, run):
    path = md(repo, "TOBE") / "blocks" / "b2.md"
    before = path.read_text(encoding="utf-8")
    code, text = run(
        "block-done",
        "b2",
        "--commits",
        "`1a2b3c4`, 5d6e7f8",
        "--summary",
        " вживую:\n три пути ",
        "--no-code",
    )
    assert code == 0
    done = f"Сделано: {TODAY} · `1a2b3c4`, `5d6e7f8` · вживую: три пути"
    assert f"md/TOBE/blocks/b2.md: {done}" in text
    assert path.read_text(encoding="utf-8") == f"{before.rstrip()}\n\n{done}\n"
    block = mapdoc.blocks(mapdoc.load(repo / "architecture"))[1]
    assert block.done and block.done_text == done.removeprefix("Сделано: ")


def test_block_done_refuses(repo, run):
    before = snapshot(md(repo))
    code, text = run("block-done", "b1", "--commits", "1a2b3c4", "--summary", "тесты")
    assert code == 1 and "блок b1 уже сделан: Сделано: 2026-10-21" in text
    code, text = run("block-done", "b7", "--commits", "1a2b3c4", "--summary", "тесты")
    assert code == 1 and "блока b7 нет в md/TOBE/blocks/: b1, b2" in text
    code, text = run("block-done", "b2", "--commits", "готово", "--summary", "тесты")
    assert code == 2 and "хеш коммита «готово»" in text
    code, text = run("block-done", "b2", "--commits", "1a2b3c4", "--summary", " ")
    assert code == 2 and "--summary" in text
    assert snapshot(md(repo)) == before
    edit(md(repo, "TOBE") / "change.md", APPROVED, "")
    code, text = run("block-done", "b2", "--commits", "1a2b3c4", "--summary", "тесты")
    assert code == 1 and "описание не утверждено" in text


def test_block_done_keeps_line_endings(repo, run):
    path = md(repo, "TOBE") / "blocks" / "b2.md"
    text = path.read_text(encoding="utf-8")
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    code, _ = run(
        "block-done", "b2", "--commits", "1a2b3c4", "--summary", "тесты", "--no-code"
    )
    assert code == 0
    data = path.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n")
    assert data.endswith(f"\r\n\r\nСделано: {TODAY} · `1a2b3c4` · тесты\r\n".encode())


def test_approve_writes_line_in_its_place(repo, run):
    path = md(repo, "TOBE") / "change.md"
    edit(path, APPROVED, "Размер: маленькое\n")
    code, text = run("approve", "--commit", "`9f8e7d6`", "--words", "«да, начинай»")
    assert code == 0, text
    line = f"Описание утверждено: {TODAY} · `9f8e7d6` · «да, начинай»"
    assert f"md/TOBE/change.md: {line}" in text
    assert "код можно начинать: блоки b2" in text
    lines = path.read_text(encoding="utf-8").split("\n")
    assert lines[4:9] == [
        "Ветка: `change/payment-retry`",
        f"Требования: [{REQUIREMENTS}](../../../{REQUIREMENTS})",
        "Размер: маленькое",
        line,
        "",
    ]
    state = where.read(repo / "architecture")
    assert where.gate(state, "approved")[0] and state.step == "блоки"

    code, text = run("approve", "--commit", "0a1b2c3", "--words", "да, и с новым")
    assert code == 0 and f"прежняя строка заменена: {line}" in text
    lines = path.read_text(encoding="utf-8").split("\n")
    assert [x for x in lines if x.startswith("Описание утверждено:")] == [
        f"Описание утверждено: {TODAY} · `0a1b2c3` · «да, и с новым»"
    ]


def test_approve_refuses_while_questions_are_open(repo, run):
    edit(md(repo, "TOBE") / "change.md", APPROVED, "")
    for mark in ("(открыто)", "(не согласовано)"):
        append(repo / REQUIREMENTS, f"\n- {mark} Показывать таймер ожидания.\n")
        before = snapshot(md(repo))
        code, text = run("approve", "--commit", "9f8e7d6", "--words", "да")
        assert code == 1 and "описание не готово к «да»" in text and mark in text
        assert snapshot(md(repo)) == before
        edit(repo / REQUIREMENTS, f"- {mark} ", "- ")
    code, text = run("approve", "--commit", "тут", "--words", "да")
    assert code == 2 and "хеш коммита" in text
    assert run("approve", "--commit", "9f8e7d6", "--words", "да")[0] == 0


def test_approve_needs_description(repo, run):
    edit(md(repo, "TOBE") / "change.md", APPROVED, "")
    shutil.rmtree(md(repo, "TOBE") / "blocks")
    code, text = run("approve", "--commit", "9f8e7d6", "--words", "да")
    assert code == 1 and "блоков работ нет" in text


# ─── land: отказы и проверка после переноса ────────────────────────────────────────────────────────


def test_land_refuses_and_changes_nothing(repo, run):
    edit(md(repo, "TOBE") / "change.md", APPROVED, "")
    before = snapshot(md(repo))
    code, text = run("land", "--yes", "--no-git")
    assert code == 1
    assert "нельзя: в change.md нет строки «Описание утверждено:»" in text
    assert "нельзя: не сделаны: b2" in text
    assert snapshot(md(repo)) == before


def test_land_refuses_link_to_leaving_document(repo, run):
    all_done(run)
    stale = md(repo, "TOBE") / "orders" / "jobs" / "close-stale.md"
    append(stale, "\nСмотри [проблему](../problems/no-retry.md).\n")
    before = snapshot(md(repo))
    code, text = run("land", "--yes", "--no-git")
    assert code == 1
    assert (
        "нельзя: после переноса без цели: md/TOBE/orders/jobs/close-stale.md:10"
        " · ссылка ../problems/no-retry.md — документ уходит"
    ) in text
    assert snapshot(md(repo)) == before


def test_land_refuses_when_untouched_document_would_break(repo, run):
    all_done(run)
    # копию убрали, а документ «как есть» ссылается на уходящую проблему
    (md(repo, "TOBE") / "orders" / "jobs" / "close-stale.md").unlink()
    code, text = run("land", "--yes", "--no-git")
    assert code == 1
    assert "после переноса без цели: md/ASIS/orders/jobs/close-stale.md" in text
    assert "документ уходит" in text


def test_land_refuses_document_both_leaving_and_staying(repo, run):
    all_done(run)
    target = md(repo, "TOBE") / NO_RETRY
    target.parent.mkdir(parents=True)
    shutil.copyfile(md(repo, "ASIS") / NO_RETRY, target)
    code, text = run("land", "--yes", "--no-git")
    assert code == 1
    assert f"документ и уходит, и лежит в «как будет»: md/TOBE/{NO_RETRY}" in text


def test_land_refuses_after_new_question(repo, run):
    all_done(run)
    append(repo / REQUIREMENTS, "\n- (не согласовано) Показывать таймер ожидания.\n")
    code, text = run("land", "--yes", "--no-git")
    assert code == 1 and "после «да» в требованиях появилось без «да»" in text


def test_land_checks_branch_with_git(repo, run, monkeypatch):
    all_done(run)
    before = snapshot(md(repo))
    monkeypatch.setattr(where, "git", FakeGit("main"))
    code, text = run("land", "--yes")
    assert code == 1
    assert "нельзя: стою на main, а ветка изменения — change/payment-retry" in text
    assert snapshot(md(repo)) == before
    fake = FakeGit("change/payment-retry")
    monkeypatch.setattr(where, "git", fake)
    code, text = run("land", "--yes")
    assert code == 0, text
    assert fake.calls == [("branch", "--show-current")]


def test_land_no_git_never_calls_git(repo, run, monkeypatch):
    all_done(run)
    fake = FakeGit("main")
    monkeypatch.setattr(where, "git", fake)
    assert run("land", "--yes", "--no-git")[0] == 0
    assert fake.calls == []


@pytest.mark.parametrize("status", [0, 1])
def test_land_calls_check_next_to_it(repo, run, tmp_path, monkeypatch, status):
    script = tmp_path / "check.py"
    script.write_text(
        "import pathlib, sys\n"
        "args = pathlib.Path(__file__).with_suffix('.args')\n"
        "args.write_text(' '.join(sys.argv[1:]), encoding='utf-8')\n"
        "print('md/ASIS/orders/service.md · link · ссылка без цели')\n"
        f"print('ошибок: {status}')\n"
        "print('md/ASIS/orders/service.md · слово · «раннер» — замени: запускатель')\n"
        "print('предупреждений: 1')\n"
        f"sys.exit({status})\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(change, "CHECK", script)
    all_done(run)
    code, text = run("land", "--yes", "--no-git")
    assert code == (3 if status else 0)
    assert f"check.py после переноса: код {status}" in text
    assert f"  ошибок: {status}" in text
    # предупреждения о словах идут у check.py после итога ошибок: перенос их не показывает
    assert "предупреждений" not in text and "· слово ·" not in text
    assert ("  md/ASIS/orders/service.md · link" in text) == bool(status)
    assert [p.name for p in md(repo, "TOBE").iterdir()] == [".gitkeep"]
    called = script.with_suffix(".args").read_text(encoding="utf-8")
    assert called == f"--root {(repo / 'architecture').resolve()}"


def test_land_shows_head_and_total_of_long_check(repo, run, tmp_path, monkeypatch):
    script = tmp_path / "check.py"
    script.write_text(
        "import sys\n"
        "for n in range(1, 31):\n"
        "    print(f'md/ASIS/a.md · сумма · ошибка {n}')\n"
        "print('ошибок: 30')\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(change, "CHECK", script)
    all_done(run)
    code, text = run("land", "--yes", "--no-git")
    assert code == 3
    lines = text.split("\n")
    at = lines.index("check.py после переноса: код 1")
    assert lines[at + 1] == "  md/ASIS/a.md · сумма · ошибка 1"
    assert lines[at + 19] == "  md/ASIS/a.md · сумма · ошибка 19"
    assert (
        lines[at + 20]
        == "  … ещё строк 11: python architecture/tools/check.py --root <карта>"
    )
    assert lines[at + 21] == "  ошибок: 30"
    assert lines[at + 22].startswith("дальше: поправить названное выше")


# ─── refs ──────────────────────────────────────────────────────────────────────────────────────────


def test_refs_on_orders_table_names_steps_and_process(run):
    code, text = run("refs", "md/ASIS/orders/storage/orders.md")
    assert code == 0
    lines = text.split("\n")
    assert lines[0] == "md/ASIS/orders/storage/orders.md · хранилище «orders»"
    assert lines[1] == "ссылаются напрямую: 9"
    place = "md/ASIS/orders/processes/order-create.md"
    slice_name = "срез «orders · Создание заказа»"
    assert f"  пишет · шаг «Записывает заказ» · {slice_name} · {place}#row:17" in lines
    assert (
        f"  пишет · шаг «Списывает деньги» · {slice_name} · {place}#charge:24 → #status"
        in lines
    )
    assert (
        "  читает · шаг «Берёт оплаченные заказы» · срез «delivery · Доставка"
        " оплаченного заказа» · md/ASIS/delivery/processes/order-delivery.md#take:8"
        " → #status"
    ) in lines
    assert "проходят процессы: 2" in lines
    assert (
        "  «Создание заказа» · md/ASIS/_processes/order-create.md · стрелки:"
        " 1.3 row, 2.2 paid"
    ) in lines
    assert (
        f"    шаг «Записывает заказ» · orders · {place}#row · пишет, стрелка 1.3"
        in lines
    )
    assert (
        f"    шаг «Списывает деньги» · orders · {place}#charge · пишет, стрелка 2.2"
        in lines
    )
    assert (
        "  «Доставка оплаченного заказа» · md/ASIS/_processes/order-delivery.md"
        " · стрелки: нет"
    ) in lines
    assert "правка заденет: документов 6, процессов 2" in lines
    assert (
        "в идущем изменении документ меняется: md/TOBE/orders/storage/orders.md"
        in lines
    )
    # по строке на место: каждая ссылка — одна строка
    assert (
        len([x for x in lines if x.startswith(("  пишет", "  читает", "  указатель"))])
        == 9
    )


def test_refs_on_column(run):
    code, text = run("refs", "orders/storage/orders.md#status")
    assert code == 0
    assert "#status · колонка «status» · хранилище «orders»" in text
    assert "ссылаются напрямую: 4" in text
    assert "ссылаются на документ целиком: 3" in text
    assert (
        "  «Создание заказа» · md/ASIS/_processes/order-create.md · стрелки: 2.2 paid"
        in text
    )


def test_refs_on_method_names_callers_through_link(run):
    code, text = run("refs", "md/ASIS/orders/methods/orders-create.md")
    assert code == 0
    assert "зовут через связь: 1" in text
    assert (
        "  зовёт · шаг «Отправляет заказ» · срез «web · Создание заказа» ·"
        " md/ASIS/web/processes/order-create.md#submit:10 · через"
        " md/ASIS/web/links/orders.md#orders-create"
    ) in text
    assert (
        "    шаг «Отправляет заказ» · web · md/ASIS/web/processes/order-create.md#submit"
        " · зовёт через связь, стрелка 1.2"
    ) in text
    assert "· обрабатывает, стрелка 1.2" in text


def test_refs_on_screen(run):
    code, text = run("refs", "md/ASIS/web/pages/orders.md")
    assert code == 0
    assert "экран «/orders»" in text
    assert (
        "  обрабатывает · шаг «Показывает итог» · срез «web · Создание заказа»" in text
    )
    assert "стрелки: 1.1 click, 2.3 show" in text


def test_refs_in_tobe_world(run):
    code, text = run("refs", "md/TOBE/orders/jobs/settle.md")
    assert code == 0
    assert "md/TOBE/orders/jobs/settle.md · фоновая работа «Доводит оплату»" in text
    assert "указатель · блок работ «orders: повтор оплаты" in text
    assert "документ новый: в «как есть» его ещё нет" in text
    code, text = run("refs", "orders/storage/orders.md", "--tobe")
    assert code == 0 and text.startswith("md/TOBE/orders/storage/orders.md")
    code, text = run("refs", NO_RETRY, "--tobe")
    assert code == 0
    assert "указатель · раздел «Уходят» · изменение «Оплата с повтором»" in text
    assert "в идущем изменении документ уходит" in text


def test_refs_refuses(run):
    code, text = run("refs", "md/ASIS/orders/storage/nothing.md")
    assert code == 1 and "документа нет в карте" in text
    code, text = run("refs", "md/ASIS/orders/storage/orders.md#nothing")
    assert code == 1 and "якоря #nothing нет" in text
    code, text = run("refs", "md/TOBE/orders/service.md")
    assert code == 1 and "документа нет в карте" in text


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def test_runs_as_a_script_with_root_after_command(repo):
    command = [sys.executable, str(TOOLS / "change.py"), "refs"]
    command += [
        "md/ASIS/orders/storage/orders.md",
        "--root",
        str(repo / "architecture"),
    ]
    res = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0, res.stderr
    assert "хранилище «orders»" in res.stdout
    res = subprocess.run(
        [sys.executable, str(TOOLS / "change.py"), "--root", str(repo), "refs", "x.md"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert res.returncode == 2 and "нет папки md/" in res.stderr


# ─── block-done: ссылки на код ─────────────────────────────────────────────────────────────────────

LIVE_BLOCK = """# проверка вживую на настоящих данных

Весь путь заказа на настоящих данных: кода блок не меняет.

Где: orders, web
После: [web: ожидание оплаты](b2.md)

## Что в коде

- ничего: блок только проверяет

## Тесты

- заказ с молчащим шлюзом доходит до `paid` — проверка вживую

## Готово, когда

- вживую пройден весь путь заказа
"""


def test_block_done_refuses_code_links_without_target(repo, run):
    """В образце код блока b2 не написан: ссылки «Код:» его документов ведут на имена, которых нет."""
    before = snapshot(md(repo))
    code, text = run("block-done", "b2", "--commits", "1a2b3c4", "--summary", "вживую")
    assert code == 1
    lines = text.splitlines()
    assert lines[0] == "нельзя: у блока b2 ссылки «Код:» без цели — 8:"
    assert lines[1:9] == [
        "  md/TOBE/web/links/orders.md — нет src/web/src/api.ts::getOrder",
        "  md/TOBE/web/links/orders.md:orders-get — нет src/web/src/api.ts::getOrder",
        "  md/TOBE/web/storage/pending-order.md — нет"
        " src/web/src/pages/OrdersPage.tsx::PENDING_KEY",
        "  md/TOBE/web/settings.md:_poll_every — нет"
        " src/web/src/pages/OrdersPage.tsx::_POLL_EVERY",
        "  md/TOBE/web/settings.md:_poll_for — нет"
        " src/web/src/pages/OrdersPage.tsx::_POLL_FOR",
        "  md/TOBE/web/processes/order-create.md:show — нет"
        " src/web/src/pages/OrdersPage.tsx::OrdersPage.show",
        "  md/TOBE/web/processes/order-create.md:poll — нет"
        " src/web/src/pages/OrdersPage.tsx::OrdersPage.poll",
        "  md/TOBE/web/processes/order-create.md:poll — нет src/web/src/api.ts::getOrder",
    ]
    assert lines[9] == "поправь „Код:“ по написанному коду или повтори с --no-code"
    assert snapshot(md(repo)) == before
    # файла нет вовсе — тоже без цели
    edit(md(repo, "TOBE") / "web" / "storage" / "cart.md", "OrdersPage.tsx", "No.tsx")
    code, text = run("block-done", "b2", "--commits", "1a2b3c4", "--summary", "вживую")
    assert (
        code == 1
        and "md/TOBE/web/storage/cart.md — нет src/web/src/pages/No.tsx" in text
    )


def test_block_done_passes_when_code_links_lead_somewhere(repo, run):
    """Ссылки «Код:» документов блока ведут на существующие файлы и имена — блок отмечается без флага."""
    sums = md(repo) / ".sums.json"
    before = sums.read_bytes()
    # на копии код «написан»: имена, которых ждут документы блока, появляются в файлах
    api = repo / "src" / "web" / "src" / "api.ts"
    append(
        api,
        "\nexport async function getOrder(orderId: string) {\n  return orderId;\n}\n",
    )
    page = repo / "src" / "web" / "src" / "pages" / "OrdersPage.tsx"
    edit(
        page,
        "export default function OrdersPage() {",
        'const PENDING_KEY = "pending-order";\nconst _POLL_EVERY = 2000;\n'
        "const _POLL_FOR = 60000;\n\nexport default function OrdersPage() {\n"
        "  function show(status: string) {\n    return status;\n  }\n"
        "  function poll(orderId: string) {\n    return orderId;\n  }",
    )
    model = mapdoc.load(repo / "architecture")
    assert change.code_gaps(model, mapdoc.blocks(model)[1]) == []
    code, text = run("block-done", "b2", "--commits", "1a2b3c4", "--summary", "вживую")
    assert code == 0, text
    assert "блоки: сделаны все 2 — шаг «сдача»" in text
    assert sums.read_bytes() == before  # суммы принимают после переноса


def test_code_gaps_skip_services_without_code(repo):
    # у сервиса с code: false ссылок «Код:» нет — сверять нечего, даже если поле написали по ошибке
    stock = md(repo, "ASIS") / "stock" / "methods" / "picks-done.md"
    copy = md(repo, "TOBE") / "stock" / "methods" / "picks-done.md"
    copy.parent.mkdir(parents=True)
    copy.write_text(
        stock.read_text(encoding="utf-8") + "Код: `src/stock/api.py::done`\n",
        encoding="utf-8",
        newline="\n",
    )
    edit(
        md(repo, "TOBE") / "blocks" / "b2.md",
        "Документы: ",
        "Документы: [POST](../stock/methods/picks-done.md) · ",
    )
    model = mapdoc.load(repo / "architecture")
    gaps = change.code_gaps(model, mapdoc.blocks(model)[1])
    assert gaps and not any("stock" in gap for gap in gaps)


def test_block_without_documents_is_done_without_no_code(repo, run):
    """У блока без «Документы:» сверять нечего: block-done проходит без --no-code."""
    path = md(repo, "TOBE") / "blocks" / "b3.md"
    path.write_text(LIVE_BLOCK, encoding="utf-8", newline="\n")
    code, text = run("block-done", "b3", "--commits", "1a2b3c4", "--summary", "вживую")
    assert code == 0, text
    assert f"md/TOBE/blocks/b3.md: Сделано: {TODAY} · `1a2b3c4` · вживую" in text
    assert "блоки: сделано 2 из 3; можно делать: b2" in text


# ─── start и бэклог ────────────────────────────────────────────────────────────────────────────────

BACKLOG_LIST = """# Бэклог — задачи и требования

## Задачи

### Оплата с повтором → [`payment-retry/README.md`](payment-retry/README.md)

- **Сейчас.** Шлюз может списать деньги и не ответить.
- **С чего начать.** `/backlog` или `/dev` с этой задачей.
"""


def test_start_marks_backlog_task_as_taken(repo, run):
    clean(repo)
    listing = repo / "_backlog" / "CLAUDE.md"
    listing.write_text(BACKLOG_LIST, encoding="utf-8", newline="\n")
    code, text = run("start", "pay", "Оплата с повтором", "payment-retry", "--no-git")
    assert code == 0, text
    assert text.splitlines()[-1] == "бэклог: payment-retry: в работе, ветка change/pay"
    assert (
        "- **С чего начать.** в работе: ветка `change/pay`"
        in listing.read_text(encoding="utf-8").splitlines()
    )


def test_start_without_backlog_list_only_warns(repo, run):
    # списка бэклога нет: изменение начинается, отметку ставят руками
    clean(repo)
    (repo / "_backlog" / "CLAUDE.md").unlink()
    code, text = run("start", "pay", "Оплата с повтором", "payment-retry", "--no-git")
    assert code == 0, text
    assert text.splitlines()[-1] == (
        "предупреждение: задача бэклога не отмечена «в работе» — задачи"
        " «payment-retry» нет в списке CLAUDE.md"
    )
    assert (md(repo, "TOBE") / "change.md").is_file()
    assert not (repo / "_backlog" / "CLAUDE.md").exists()


# ─── rm ────────────────────────────────────────────────────────────────────────────────────────────


def test_rm_removes_tobe_copy_and_names_what_is_left(repo, run):
    tobe = md(repo, "TOBE")
    # копия «как будет», взятая зря: «как будет» снова читает документ «как есть»
    code, text = run("rm", "md/TOBE/web/storage/cart.md")
    assert code == 0, text
    assert text.splitlines()[0] == "удалён: md/TOBE/web/storage/cart.md"
    assert "ссылок md без цели не осталось" in text
    assert "«как будет» снова читает md/ASIS/web/storage/cart.md" in text
    assert not (tobe / "web" / "storage" / "cart.md").exists()
    assert (md(repo, "ASIS") / "web" / "storage" / "cart.md").is_file()
    # новый документ: на него ссылаются — ссылки названы
    code, text = run("rm", "TOBE/orders/jobs/settle.md")
    assert code == 0, text
    assert "без цели остались ссылки — " in text
    assert "  md/TOBE/blocks/b1.md:6 · ../orders/jobs/settle.md" in text
    # опустевшая папка типа убрана
    assert run("rm", "md/TOBE/web/storage/pending-order.md")[0] == 0
    assert not (tobe / "web" / "storage").exists()


def test_rm_refuses(repo, run):
    before = snapshot(md(repo))
    code, text = run("rm", "orders/storage/orders.md")
    assert code == 2 and "назови мир документа" in text
    code, text = run("rm", "md/TOBE/orders/methods/nothing.md")
    assert code == 1 and "документа нет: md/TOBE/orders/methods/nothing.md" in text
    code, text = run("rm", "md/ASIS/orders/index.md")
    assert code == 1 and "собирает сборщик" in text
    code, text = run("rm", "md/TOBE/change.md")
    assert (
        code == 1
        and "change.md удаляется последним: в md/TOBE ещё документов 16" in text
    )
    assert snapshot(md(repo)) == before


def test_rm_of_asis_document_and_of_lonely_change(repo, run):
    # мелкая правка без «как будет»: документ «как есть» уходит вместе с кодом
    clean(repo)
    code, text = run("rm", "md/ASIS/orders/problems/no-retry.md")
    assert code == 0, text
    assert not (md(repo, "ASIS") / "orders" / "problems").exists()
    assert "  md/ASIS/orders/jobs/close-stale.md:8 · ../problems/no-retry.md" in text
    # начатое и брошенное изменение: change.md один — удаляется, в md/TOBE остаётся .gitkeep
    assert run("start", "pay", "Оплата", "payment-retry", "--no-git")[0] == 0
    (md(repo, "TOBE") / "blocks").rmdir()
    (md(repo, "TOBE") / ".gitkeep").unlink()
    assert run("rm", "md/TOBE/change.md")[0] == 0
    assert [p.name for p in md(repo, "TOBE").iterdir()] == [".gitkeep"]
    assert where.read(repo / "architecture").step == where.NO_CHANGE
