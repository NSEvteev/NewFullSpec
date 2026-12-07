"""Тесты backlog.py — бэклога задач и требований.

Зачем. Бэклог держит места задачи вместе, считает, сколько осталось решить, и отвечает, готова ли задача к /dev:
ошибка здесь — задача, которую взяли в код с открытым вопросом или с действием объекта без решения, или удалённые
требования, на которые ещё ссылаются документы карты.

Что проверяет.
  Самопроверка --selftest проходит: весь путь задачи на своём временном репо git — новая, остаток, объект,
  готовность, страховка пометок, в работу, удалить, расхождения мест, перенос старого вида.
  Пометки читает mapdoc: вопрос в md папки задачи и в объекте считается так же, как в README.md; слово
  о пометке — не вопрос.
  ready: задача образца готова; не готова — по строке на причину: разделы, «<заполнить: …>», вопросы, «Объекты»
  против файлов objects/, вид объекта — поля, свойства, переходы, пять действий и решение у каждого,
  **TODO:** на задачу, которой нет, битый макет, короткая задача.
  new — папка с README.md и раздел списка; new --later — короткая задача «потом».
  migrate — промт и папка старого вида становятся папкой с README.md, промт «потом» — короткой задачей без
  приставки tobe-, ссылки md папки бэклога ведут на новые места; check после переноса сходится.
  drop ищет ссылки на задачу в документах карты md/ASIS и md/TOBE — на копии образца: пока идёт изменение,
  на требования ссылается md/TOBE/change.md.
  Команды с --root: список, status, ready, take; ошибки вызова.
От старой модели карты инструмент не зависит: читает только mapdoc.

Кто пишет: вместе с правкой backlog.py. Репо проекта тесты не трогают: git зовётся только во временных папках,
перенос — только на копиях образца.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_backlog.py -q
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import backlog  # noqa: E402

SAMPLE = TOOLS / "samples" / "good"
TASK = "_backlog/payment-retry"
OBJECT = f"{TASK}/objects/orders.md"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Копия образца с его бэклогом: корень репо; корень карты — repo / "architecture"."""
    skip = shutil.ignore_patterns("html", "__pycache__")
    return Path(shutil.copytree(SAMPLE, tmp_path / "repo", ignore=skip))


@pytest.fixture
def run(repo: Path, capsys: pytest.CaptureFixture):
    """backlog.py на копии образца: (код выхода, напечатанное)."""

    def call(*args: str) -> tuple[int, str]:
        code = backlog.main(["--root", str(repo / "architecture"), *args])
        got = capsys.readouterr()
        return code, got.out + got.err

    return call


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"в {path.name} нет «{old}»"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def reasons(repo: Path, theme: str = "payment-retry") -> list[str]:
    return backlog.ready(repo / "architecture", theme)


@pytest.mark.skipif(shutil.which("git") is None, reason="нет git")
def test_selftest_passes(capsys):
    assert backlog.main(["--selftest"]) == 0
    assert capsys.readouterr().out == "Самопроверка: всё сходится.\n"


def test_does_not_depend_on_old_map_model():
    source = (TOOLS / "backlog.py").read_text(encoding="utf-8")
    assert "import mapmodel" not in source and "from mapmodel" not in source
    assert "mapdoc.requirement_marks" in source and "mapdoc.requirement_files" in source


def test_sample_list_and_status(run):
    code, text = run()
    assert code == 0
    assert "1. Оплата с повтором [payment-retry] — готово к /dev" in text
    assert "2. Отмена заказа [order-cancel] — короткая, шаг 2 из 6" in text
    code, text = run("status", "payment-retry/README.md")
    assert code == 0 and "«Оплата с повтором» — готово к /dev" in text
    assert "✅ 3. Объекты" in text and "✅ 6. Готово к /dev" in text


def test_questions_come_from_readme_objects_and_task_folder(repo, run):
    root = repo / "architecture"
    assert backlog.questions(root, "payment-retry") == []
    notes = repo / TASK / "notes.md"
    notes.write_text(
        "# Заметки\n\n- (открыто) **Вернуть деньги** сразу или по заявке\n"
        "- слово о пометке «(открыто)» и `(не согласовано)` — не вопрос\n"
        "```\n- (открыто) пример\n```\n",
        encoding="utf-8",
        newline="\n",
    )
    readme = repo / TASK / "README.md"
    with readme.open("a", encoding="utf-8", newline="\n") as file:
        file.write("\n- (не согласовано) Показывать таймер ожидания.\n")
    edit(repo / OBJECT, "- удалить", "- (открыто) удалить")
    found = backlog.questions(root, "payment-retry")
    assert [(q.file, q.line, q.mark) for q in found] == [
        (f"{TASK}/README.md", 54, "не согласовано"),
        (f"{TASK}/notes.md", 3, "открыто"),
        (OBJECT, 27, "открыто"),
    ]
    code, text = run("status", "payment-retry")
    assert code == 0
    assert (
        "шаг 2 из 6: Кто и что" not in text
    )  # вопрос в README — в конце, не в «Кто и что»
    assert "▶ 3. Объекты" in text  # вопрос в объекте держит шаг «Объекты»
    assert "не согласовано: 1 · открыто: 2" in text
    assert f"  {TASK}/notes.md:3 — (открыто) Вернуть деньги" in text
    assert (
        f"  {TASK}/README.md:54 — (не согласовано) Показывать таймер ожидания." in text
    )
    code, text = run()
    assert code == 0 and "1. Оплата с повтором [payment-retry] — шаг 3 из 6" in text
    assert "не согласовано: 1 · открыто: 2" in text


# ─── ready ─────────────────────────────────────────────────────────────────────────────────────────


def test_ready_on_sample_task(run):
    assert run("ready", "payment-retry") == (0, "payment-retry: готова к /dev\n")
    assert run("ready", "1") == (0, "payment-retry: готова к /dev\n")
    code, text = run("ready", "order-cancel")
    assert code == 1
    assert text.splitlines() == [
        "order-cancel: не готова к /dev — причин 1; довести: /backlog",
        "  _backlog/order-cancel/README.md — короткая задача («Вид: короткая»):"
        " дополнить до полной — /backlog",
    ]
    code, text = run("ready", "no-such")
    assert (
        code == 1 and "_backlog/no-such/README.md нет — задачу сначала записать" in text
    )


def test_ready_names_every_reason(repo, run):
    readme, obj = repo / TASK / "README.md", repo / OBJECT
    edit(readme, "## Не будет", "## Не будет никогда")
    edit(
        readme,
        "- **TODO:** отмена заказа, который ждёт оплаты, — [order-cancel](../order-cancel/README.md)",
        "- Таймер на экране",
    )
    edit(readme, "оплата проверяется.\n", "оплата проверяется. <заполнить: что ещё>\n")
    edit(readme, "не нужен: на экране", "- (открыто) **Нужен ли макет**: на экране")
    edit(readme, "## Критерии", "См. [экран](mockups/orders.html).\n\n## Критерии")
    edit(obj, " Значения: больше нуля, в долларах.", "")
    edit(obj, "«new» → «failed»", "«new» → «lost»")
    edit(
        obj,
        "- изменить — `PATCH /api/v1/orders/{order_id}` — никто — не будет — статус"
        " меняет только оплата\n",
        "",
    )
    edit(obj, "— покупатель без входа — сейчас", "— покупатель без входа — потом")
    edit(obj, "../../order-cancel/", "../../order-gone/")
    code, text = run("ready", "payment-retry")
    assert code == 1
    # порядок: README.md — разделы, незаполненное, «Что потянет за собой», вопросы; объекты; макеты
    assert text.splitlines() == [
        "payment-retry: не готова к /dev — причин 10; довести: /backlog",
        *(
            f"  {line}"
            for line in (
                f"{TASK}/README.md — нет раздела «## Не будет»",
                f"{TASK}/README.md:9 — не заполнено: Сейчас платёжный шлюз может списать"
                " деньги и не успеть ответить — тогд",
                f"{TASK}/README.md:36 — «Что потянет за собой»: пункт без **TODO:** —"
                " отложенное пунктом **TODO:** со ссылкой на задачу, сделанное сейчас —"
                " в требования",
                f"{TASK}/README.md:44 — (открыто) Нужен ли макет",
                f"{OBJECT}:12 — у свойства `amount` нет значений: «Значения: …»",
                f"{OBJECT}:19 — переход `status`: «lost» нет среди его значений",
                f"{OBJECT}:23 — действие «создать»: " + backlog.DECISION,
                f"{OBJECT}:21 — нет действия «изменить»: пять стандартных — всегда",
                f"{OBJECT}:26 — **TODO:** ведёт на задачу, которой нет:"
                " ../../order-gone/README.md",
                f"{TASK}/README.md:27 — макета нет: mockups/orders.html",
            )
        ),
    ]


def test_ready_checks_objects_list_against_files(repo):
    readme = repo / TASK / "README.md"
    extra = repo / TASK / "objects" / "carts.md"
    extra.write_text((repo / OBJECT).read_text(encoding="utf-8"), encoding="utf-8")
    found = reasons(repo)
    assert f"{TASK}/README.md:23 — objects/carts.md не назван в «Объекты»" in found
    assert (
        f"{TASK}/objects/carts.md:1 — заголовок «# orders» — не имя файла carts:"
        in " ".join(found)
    )
    extra.unlink()
    edit(readme, "objects/orders.md)", "objects/order.md)")
    found = reasons(repo)
    assert f"{TASK}/README.md:25 — «Объекты»: файла objects/order.md нет" in found
    assert f"{TASK}/README.md:23 — objects/orders.md не назван в «Объекты»" in found
    edit(
        readme,
        "- [orders](objects/order.md) — заказ покупателя и чем кончилась его оплата;"
        " сервис — orders",
        "нет",
    )
    found = reasons(repo)
    assert f"{TASK}/README.md:23 — «Объекты»: «нет — <почему>»" in found
    assert (
        f"{TASK}/README.md:23 — «Объекты»: сказано «нет», а в objects/ есть orders.md"
        in found
    )
    (repo / OBJECT).unlink()
    edit(readme, "\nнет\n", "\nнет — меняется только поведение\n")
    assert reasons(repo) == []


def test_ready_reads_object_parts(repo):
    obj = repo / OBJECT
    text = obj.read_text(encoding="utf-8")
    obj.write_text(
        text.replace("Карта: новый", "Карта: [как есть](../../../nowhere.md)")
        .replace("Сервис: orders\n", "")
        .replace("## Где видно", "## Где ещё")
        .replace(
            "- `amount` — сумма заказа до центов. Задаёт: система.",
            "- amount — сумма <заполнить>.",
        )
        .replace(
            "- один — `GET /api/v1/orders/{order_id}`",
            "- один — GET /api/v1/orders/{order_id}",
        )
        .replace(
            " — никто — не будет — покупатель видит только свой заказ по номеру",
            " — никто — не будет",
        ),
        encoding="utf-8",
    )
    found = reasons(repo)
    # строка «Сервис:» убрана: ниже неё номера на одну меньше, чем в образце
    for part in (
        f"{OBJECT} — нет поля «Сервис:»",
        f"{OBJECT}:5 — «Карта:» ведёт в никуда: ../../../nowhere.md",
        f"{OBJECT} — нет раздела «## Где видно»",
        f"{OBJECT}:11 — свойство — «`<имя>` — <что это>. Задаёт: … Значения: …»",
        f"{OBJECT}:11 — не заполнено: - amount — сумма <заполнить>. Значения: больше"
        " нуля, в долларах.",
        f"{OBJECT}:23 — действие «список»: «не будет» — и почему: «не будет —"
        " <почему>»",
        f"{OBJECT}:24 — действие «один»: запрос — в обратных кавычках, «`POST /<путь>`»",
    ):
        assert part in found
    assert len(found) == 7
    # порядок пяти действий
    obj.write_text(
        text.replace(
            "- создать — `POST /api/v1/orders` — покупатель без входа — сейчас\n", ""
        ).replace(
            "- удалить",
            "- создать — `POST /api/v1/orders` — покупатель — сейчас\n- удалить",
        ),
        encoding="utf-8",
    )
    assert reasons(repo) == [
        f"{OBJECT}:21 — пять стандартных действий — первыми и по порядку: создать,"
        " список, один, изменить, удалить"
    ]


def test_todo_must_lead_to_a_task(repo):
    readme = repo / TASK / "README.md"
    edit(
        readme,
        "## Макет\n\n",
        "## Макет\n\n- **TODO:** таймер на экране\n\n**TODO:** макет — [сайт](https://x)\n\n",
    )
    assert reasons(repo) == [
        f"{TASK}/README.md:42 — **TODO:** без ссылки на задачу бэклога: - **TODO:**"
        " таймер на экране",
        f"{TASK}/README.md:44 — **TODO:** ведёт не на задачу бэклога (<тема>/README.md):"
        " https://x",
    ]
    # в коде и в ограде — слово, а не дело
    edit(readme, "- **TODO:** таймер на экране\n", "- пункт `**TODO:** что-то`\n")
    edit(readme, "**TODO:** макет — [сайт](https://x)", "```\n**TODO:** пример\n```")
    assert reasons(repo) == []


# ─── new, take ─────────────────────────────────────────────────────────────────────────────────────


def test_new_makes_task_folder_and_later_task(repo, run):
    code, text = run("new", "order-history", "История заказов")
    assert (code, text) == (
        0,
        "_backlog/order-history/README.md\nраздел в _backlog/CLAUDE.md: заполнить через Edit\n",
    )
    readme = repo / "_backlog" / "order-history" / "README.md"
    lines = readme.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# История заказов"
    heads = [line[3:] for line in lines if line.startswith("## ")]
    assert heads == list(backlog.SECTIONS)
    listing = (repo / "_backlog" / "CLAUDE.md").read_text(encoding="utf-8")
    assert (
        "### История заказов → [`order-history/README.md`](order-history/README.md)"
        in listing
    )
    code, text = run("ready", "order-history")
    assert code == 1 and "не заполнено: <заполнить: что сейчас не так" in text
    code, text = run("status", "3")
    assert "«История заказов» — шаг 1 из 6: Записать" in text

    code, text = run("new", "order-repeat", "Повтор заказа", "--later", "order-history")
    assert code == 0
    assert text.splitlines() == [
        "_backlog/order-repeat/README.md",
        "в задаче-родителе order-history: пункт «**TODO:** <что> —"
        " [order-repeat](../order-repeat/README.md)»",
        "раздел в _backlog/CLAUDE.md: заполнить через Edit",
    ]
    later = repo / "_backlog" / "order-repeat" / "README.md"
    lines = later.read_text(encoding="utf-8").splitlines()
    assert lines[:3] == ["# Повтор заказа", "", "Вид: короткая"]
    assert [line for line in lines if line.startswith("## ")] == [
        "## Откуда",
        "## Что надо будет сделать",
    ]
    assert "Из задачи `order-history`." in later.read_text(encoding="utf-8")
    code, text = run("ready", "order-repeat")
    assert code == 1 and "короткая задача" in text
    code, text = run("new", "order-repeat", "Ещё раз")
    assert code == 1 and "order-repeat/README.md уже есть" in text
    code, text = run("new", "x", "Икс", "--later", "no-parent")
    assert code == 1 and "задачи-родителя no-parent/README.md нет" in text
    code, text = run("check")
    assert code == 0 and "ошибка" not in text


def test_take_marks_the_task_in_the_list(repo, run):
    code, text = run("take", "order-cancel", "change/order-cancel")
    assert (code, text) == (0, "order-cancel: в работе, ветка change/order-cancel\n")
    listing = (repo / "_backlog" / "CLAUDE.md").read_text(encoding="utf-8")
    assert "- **С чего начать.** в работе: ветка `change/order-cancel`" in listing
    code, text = run()
    assert "   в работе: ветка `change/order-cancel`" in text
    code, text = run("take", "no-such", "change/x")
    assert code == 1 and "задачи «no-such» нет в списке CLAUDE.md" in text


# ─── check ─────────────────────────────────────────────────────────────────────────────────────────


def test_check_places_and_objects(repo, run):
    code, text = run("check")
    assert code == 0 and "ошибка" not in text
    # объект — пометки, а не цитаты: страховка его строк не показывает
    assert f"{OBJECT}:" not in text
    folder = repo / "_backlog"
    (folder / "orphan").mkdir()
    (folder / "lost").mkdir()
    (folder / "lost" / "README.md").write_text("# Потеряна\n", encoding="utf-8")
    (folder / "promt-old.md").write_text("# Задача: Старая\n", encoding="utf-8")
    edit(repo / OBJECT, "- удалить", "- стереть")
    code, text = run("check")
    assert code == 1
    for part in (
        "ошибка: promt-old.md: старый вид задачи — перенести: backlog.py migrate",
        "ошибка: lost/README.md: нет в списке CLAUDE.md",
        "ошибка: orphan/: папка без README.md",
        f"предупреждение: {OBJECT}:21 — нет действия «удалить»: пять стандартных — всегда",
    ):
        assert part in text
    shutil.rmtree(folder / "payment-retry")
    code, text = run("check", "payment-retry")
    assert (
        code == 1
        and "payment-retry: в списке есть, а payment-retry/README.md нет" in text
    )


# ─── migrate ───────────────────────────────────────────────────────────────────────────────────────

OLD_LIST = """# Бэклог — задачи и требования

Вступление.

## Задачи

### Оплата → [`promt-pay.md`](promt-pay.md), материалы — [`pay/`](pay/)

- **Сейчас.** См. [макет](pay/mockups/a.html) и [потом](promt-tobe-refund.md).
- **С чего начать.** `/backlog` с этой задачей.

### Возврат денег → [`promt-tobe-refund.md`](promt-tobe-refund.md), материалы — [`tobe-refund/`](tobe-refund/)

- **С чего начать.** `/backlog` с этой задачей.

### Отчёт → [`promt-tobe-report.md`](promt-tobe-report.md), материалы — [`tobe-report/`](tobe-report/)

- **С чего начать.** `/dev` с этой задачей.
"""
OLD_FILES = {
    "promt-pay.md": "# Задача: Оплата\r\n\r\nвладелец, 2026-10-01: «платить»\r\n\r\n## Что хотим\r\n\r\n"
    "Платить. Макет — [`pay/mockups/a.html`](pay/mockups/a.html), карта —"
    " [заказы](../architecture/md/ASIS/orders/service.md#x), потом —"
    " [`promt-tobe-refund.md`](promt-tobe-refund.md), код `[не ссылка](promt-pay.md)`.\r\n",
    "pay/mockups/a.html": "<p>макет</p>\n",
    "pay/notes.md": "# Заметки\n\n[назад](../promt-pay.md#что-хотим), [возврат](../tobe-refund/x.md)\n",
    "promt-tobe-refund.md": "# Задача: Возврат денег\n\nВыросла из задачи `pay`.\n\n## Что делали\n\n"
    "Оплату.\n\n## Что надо будет сделать\n\n- Вернуть. См. [x](tobe-refund/x.md)\n",
    "tobe-refund/x.md": "# X\n\n[задача](../promt-tobe-refund.md), [оплата](/_backlog/promt-pay.md)\n",
    "promt-tobe-report.md": "# Задача: Отчёт\n\n## Что делали\n\nx\n\n## Что надо будет сделать\n\ny\n\n"
    "## Что хотим\n\nОтчёт.\n",
    "_shared/words.md": "# Слова\n\n[оплата](../promt-pay.md) и ```[в ограде](../promt-pay.md)```\n"
    "```\n[пример](../promt-pay.md)\n```\n",
}


def old_backlog(repo: Path) -> Path:
    folder = repo / "_backlog"
    shutil.rmtree(folder)
    folder.mkdir()
    (folder / "CLAUDE.md").write_text(OLD_LIST, encoding="utf-8", newline="\n")
    for rel, text in OLD_FILES.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(text.encode("utf-8"))
    (folder / "tobe-report").mkdir()
    (folder / "tobe-report" / ".gitkeep").touch()
    return folder


def test_migrate_moves_old_tasks_into_folders(repo, run):
    folder = old_backlog(repo)
    code, text = run("migrate")
    assert code == 0, text
    lines = text.splitlines()
    assert lines[:3] == [
        "перенесено: promt-pay.md → pay/README.md",
        "перенесено: promt-tobe-refund.md → refund/README.md · папка tobe-refund/ → refund/"
        " · короткая",
        "перенесено: promt-tobe-report.md → report/README.md · папка tobe-report/ → report/",
    ]
    assert "CLAUDE.md: разделов списка — на <тема>/README.md: 3" in lines
    assert lines[-1].startswith("дальше: backlog.py check")
    assert sorted(p.name for p in folder.iterdir()) == [
        "CLAUDE.md",
        "_shared",
        "pay",
        "refund",
        "report",
    ]
    assert [p.name for p in (folder / "report").iterdir()] == ["README.md"]

    pay = (folder / "pay" / "README.md").read_bytes().decode("utf-8")
    assert pay.startswith("# Оплата\r\n\r\nвладелец")  # перевод строки файла сохранён
    assert "Макет — [`mockups/a.html`](mockups/a.html)" in pay
    assert "[заказы](../../architecture/md/ASIS/orders/service.md#x)" in pay
    assert "[`../refund/README.md`](../refund/README.md)" in pay
    assert "`[не ссылка](promt-pay.md)`" in pay
    refund = (folder / "refund" / "README.md").read_text(encoding="utf-8")
    assert refund.startswith(
        "# Возврат денег\n\nВид: короткая\n\nВыросла из задачи `pay`."
    )
    assert "[x](x.md)" in refund
    report = (folder / "report" / "README.md").read_text(encoding="utf-8")
    assert "Вид: короткая" not in report  # дополнен до полного: «Что хотим» есть
    assert (folder / "pay" / "notes.md").read_text(encoding="utf-8") == (
        "# Заметки\n\n[назад](README.md#что-хотим), [возврат](../refund/x.md)\n"
    )
    assert (folder / "refund" / "x.md").read_text(encoding="utf-8") == (
        "# X\n\n[задача](README.md), [оплата](/_backlog/pay/README.md)\n"
    )
    words = (folder / "_shared" / "words.md").read_text(encoding="utf-8")
    assert words.startswith(
        "# Слова\n\n[оплата](../pay/README.md) и ```[в ограде](../promt-pay.md)```"
    )
    assert "\n[пример](../promt-pay.md)\n" in words
    listing = (folder / "CLAUDE.md").read_text(encoding="utf-8")
    assert "### Оплата → [`pay/README.md`](pay/README.md)\n" in listing
    assert "### Возврат денег → [`refund/README.md`](refund/README.md)\n" in listing
    assert "См. [макет](pay/mockups/a.html) и [потом](refund/README.md)." in listing

    code, text = run("check")
    assert code == 0 and "ошибка" not in text
    code, text = run()
    assert "2. Возврат денег [refund] — короткая" in text
    assert run("migrate") == (0, "переносить нечего: promt-*.md в папке бэклога нет\n")


def test_migrate_refuses_when_target_exists(repo, run):
    folder = old_backlog(repo)
    (folder / "refund").mkdir()
    before = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))
    code, text = run("migrate")
    assert (
        code == 1
        and "папка refund/ уже есть: tobe-refund/ в неё не переименовать" in text
    )
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")) == before


# ─── drop, настройки, вызовы ───────────────────────────────────────────────────────────────────────


def test_drop_sees_links_from_map_documents(repo, run):
    """Пока идёт изменение, на требования ссылается md/TOBE/change.md: задача удаляется после переноса."""
    root = repo / "architecture"
    it = backlog.resolve(repo / "_backlog", "payment-retry")
    assert backlog.links_to(root, it) == [
        "architecture/md/TOBE/change.md:6 — ссылка на"
        " ../../../_backlog/payment-retry/README.md",
        "architecture/md/TOBE/change.md:11 — ссылка на"
        " ../../../_backlog/payment-retry/README.md#d-retry",
        "architecture/md/TOBE/change.md:12 — ссылка на"
        " ../../../_backlog/payment-retry/README.md#d-poll",
    ]
    code, text = run("drop", "payment-retry", "--force")
    assert code == 1 and "на файлы задачи ссылаются (3)" in text
    assert (repo / TASK / "README.md").is_file()
    # документ «как есть» со ссылкой на папку задачи — тоже назван
    service = root / "md" / "ASIS" / "catalog" / "service.md"
    with service.open("a", encoding="utf-8", newline="\n") as file:
        file.write("\nСм. [задачу](../../../../_backlog/payment-retry/).\n")
    found = backlog.links_to(root, it)
    assert len(found) == 4
    assert found[0].startswith("architecture/md/ASIS/catalog/service.md:")
    assert found[0].endswith("— ссылка на ../../../../_backlog/payment-retry/")
    # изменение перенесено: в md/TOBE пусто — мешает только ссылка «как есть»
    shutil.rmtree(root / "md" / "TOBE")
    (root / "md" / "TOBE").mkdir()
    assert len(backlog.links_to(root, it)) == 1
    # на короткую задачу ведёт **TODO:** задачи и её объекта
    later = backlog.links_to(root, backlog.resolve(repo / "_backlog", "order-cancel"))
    assert [line.split(" — ")[0] for line in later] == [
        f"{OBJECT}:27",
        f"{TASK}/README.md:34",
    ]


def test_backlog_folder_comes_from_map_settings(repo):
    root = repo / "architecture"
    assert backlog.backlog_dir(root) == repo / "_backlog"
    settings = root / "project" / "settings.yaml"
    with settings.open("a", encoding="utf-8", newline="\n") as file:
        file.write("backlog: docs/tasks\n")
    assert backlog.backlog_dir(root) == repo / "docs" / "tasks"
    assert backlog.show_list(root) == ["Бэклог пуст."]


def test_wrong_calls(repo, run):
    code, text = run("take", "payment-retry")
    assert code == 2 and "take: нужно аргументов — 2" in text
    code, text = run("ready")
    assert code == 2 and "ready: нужно аргументов — 1" in text
    code, text = run("drop", "1")
    assert code == 1 and "удалять только по теме" in text
    code, text = run("status", "9")
    assert code == 1 and "задачи с номером 9 нет" in text
    code, text = run("ready", "9")
    assert code == 1 and "задачи с номером 9 нет" in text
