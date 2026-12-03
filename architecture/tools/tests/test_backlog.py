"""Тесты backlog.py — бэклога задач и требований.

Зачем. Бэклог держит три места задачи вместе и считает, сколько осталось решить: ошибка здесь — задача, которую
взяли в код с открытым вопросом, или удалённые требования, на которые ещё ссылаются документы карты.

Что проверяет.
  Самопроверка --selftest проходит: весь путь задачи на своём временном репо git — новая, остаток, страховка
  пометок, в работу, удалить, расхождения мест.
  Пометки читает mapdoc: вопрос в md папки задачи считается так же, как в промте; слово о пометке — не вопрос.
  drop ищет ссылки на задачу в документах карты md/ASIS и md/TOBE — на копии образца: пока идёт изменение,
  на требования ссылается md/TOBE/change.md.
  Команды с --root: список, status, take; ошибки вызова.
От старой модели карты инструмент не зависит: читает только mapdoc.

Кто пишет: вместе с правкой backlog.py. Репо проекта тесты не трогают: git зовётся только во временных папках.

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
LIST = """# Бэклог — задачи и требования

## Задачи

### Оплата с повтором → [`promt-payment-retry.md`](promt-payment-retry.md), материалы — [`payment-retry/`](payment-retry/)

- **Сейчас.** Шлюз может списать деньги и не ответить.
- **Получим.** Заказ не теряется.
- **С чего начать.** `/backlog` или `/dev` с этой задачей.
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Копия образца со списком бэклога и папкой задачи: корень репо; корень карты — repo / "architecture"."""
    skip = shutil.ignore_patterns("html", "__pycache__")
    dst = Path(shutil.copytree(SAMPLE, tmp_path / "repo", ignore=skip))
    (dst / "_backlog" / "CLAUDE.md").write_text(LIST, encoding="utf-8", newline="\n")
    (dst / "_backlog" / "payment-retry").mkdir(exist_ok=True)
    return dst


@pytest.fixture
def run(repo: Path, capsys: pytest.CaptureFixture):
    """backlog.py на копии образца: (код выхода, напечатанное)."""

    def call(*args: str) -> tuple[int, str]:
        code = backlog.main(["--root", str(repo / "architecture"), *args])
        got = capsys.readouterr()
        return code, got.out + got.err

    return call


@pytest.mark.skipif(shutil.which("git") is None, reason="нет git")
def test_selftest_passes(capsys):
    assert backlog.main(["--selftest"]) == 0
    assert capsys.readouterr().out == "Самопроверка: всё сходится.\n"


def test_does_not_depend_on_old_map_model():
    source = (TOOLS / "backlog.py").read_text(encoding="utf-8")
    assert "import mapmodel" not in source and "from mapmodel" not in source
    assert "mapdoc.requirement_marks" in source and "mapdoc.requirement_files" in source


def test_questions_come_from_promt_and_task_folder(repo, run):
    root = repo / "architecture"
    assert backlog.questions(root, "payment-retry") == []
    notes = repo / "_backlog" / "payment-retry" / "notes.md"
    notes.write_text(
        "# Заметки\n\n- (открыто) **Вернуть деньги** сразу или по заявке\n"
        "- слово о пометке «(открыто)» и `(не согласовано)` — не вопрос\n"
        "```\n- (открыто) пример\n```\n",
        encoding="utf-8",
        newline="\n",
    )
    promt = repo / "_backlog" / "promt-payment-retry.md"
    with promt.open("a", encoding="utf-8", newline="\n") as file:
        file.write("\n- (не согласовано) Показывать таймер ожидания.\n")
    found = backlog.questions(root, "payment-retry")
    assert [(q.file, q.line, q.mark) for q in found] == [
        ("_backlog/promt-payment-retry.md", 45, "не согласовано"),
        ("_backlog/payment-retry/notes.md", 3, "открыто"),
    ]
    code, text = run("status", "payment-retry")
    assert code == 0
    assert "не согласовано: 1 · открыто: 1" in text
    assert "  _backlog/payment-retry/notes.md:3 — (открыто) Вернуть деньги" in text
    assert (
        "  _backlog/promt-payment-retry.md:45 — (не согласовано) Показывать таймер"
        " ожидания." in text
    )
    code, text = run()
    assert code == 0 and "1. Оплата с повтором [payment-retry]" in text
    assert "не согласовано: 1 · открыто: 1" in text


def test_take_marks_the_task_in_the_list(repo, run):
    code, text = run("take", "payment-retry", "change/payment-retry")
    assert (code, text) == (
        0,
        "payment-retry: в работе, ветка change/payment-retry\n",
    )
    listing = (repo / "_backlog" / "CLAUDE.md").read_text(encoding="utf-8")
    assert "- **С чего начать.** в работе: ветка `change/payment-retry`" in listing
    code, text = run()
    assert "   в работе: ветка `change/payment-retry`" in text
    code, text = run("take", "no-such", "change/x")
    assert code == 1 and "задачи «no-such» нет в списке CLAUDE.md" in text


def test_drop_sees_links_from_map_documents(repo, run):
    """Пока идёт изменение, на требования ссылается md/TOBE/change.md: задача удаляется после переноса."""
    root = repo / "architecture"
    it = backlog.resolve(repo / "_backlog", "payment-retry")
    assert backlog.links_to(root, it) == [
        "architecture/md/TOBE/change.md:6 — ссылка на"
        " ../../../_backlog/promt-payment-retry.md",
        "architecture/md/TOBE/change.md:11 — ссылка на"
        " ../../../_backlog/promt-payment-retry.md#d-retry",
        "architecture/md/TOBE/change.md:12 — ссылка на"
        " ../../../_backlog/promt-payment-retry.md#d-poll",
    ]
    code, text = run("drop", "payment-retry", "--force")
    assert code == 1 and "на файлы задачи ссылаются (3)" in text
    assert (repo / "_backlog" / "promt-payment-retry.md").is_file()
    # документ «как есть» со ссылкой на папку задачи — тоже назван
    service = root / "md" / "ASIS" / "catalog" / "service.md"
    with service.open("a", encoding="utf-8", newline="\n") as file:
        file.write("\nСм. [макеты](../../../../_backlog/payment-retry/).\n")
    found = backlog.links_to(root, it)
    assert len(found) == 4
    assert found[0].startswith("architecture/md/ASIS/catalog/service.md:")
    assert found[0].endswith("— ссылка на ../../../../_backlog/payment-retry/")
    # изменение перенесено: в md/TOBE пусто — мешает только ссылка «как есть»
    shutil.rmtree(root / "md" / "TOBE")
    (root / "md" / "TOBE").mkdir()
    assert len(backlog.links_to(root, it)) == 1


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
    code, text = run("drop", "1")
    assert code == 1 and "удалять только по теме" in text
    code, text = run("status", "9")
    assert code == 1 and "задачи с номером 9 нет" in text
