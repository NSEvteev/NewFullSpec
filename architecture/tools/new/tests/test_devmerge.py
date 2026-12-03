"""Тесты devMerge.py — доставки ветки изменения в main.

Зачем. Скрипт решает, готова ли ветка к PR, и двигает main: проверка, которая перестала останавливать, выпустит
в PR ветку без переноса, с ошибками карты или с несобранными страницами.

Что проверяет.
  Самопроверка --selftest проходит: чистый путь check → merge и каждая порча — на своих временных репо git
  с подставным gh: не та ветка, неотправленный коммит main, перенос не сделан, ошибка карты, несобранные
  страницы, грязная рабочая папка, PR не слит, чужой коммит.
  Без git, на копии образца: «перенос сделан» читается через where.py; карта проверена и собрана — настоящими
  check.py и build.py --check.
  Ошибки вызова.

Кто пишет: вместе с правкой devMerge.py. Репо проекта тесты не трогают: git зовётся только во временных папках
самопроверки.

Как прогнать (из корня репо):  python -m pytest architecture/tools/new/tests/test_devmerge.py -q
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import build  # noqa: E402
import devMerge  # noqa: E402

SAMPLE = TOOLS / "samples" / "good"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Копия образца без собранного: корень репо; корень карты — repo / "architecture"."""
    skip = shutil.ignore_patterns("html", "index.md", "__pycache__")
    return Path(shutil.copytree(SAMPLE, tmp_path / "repo", ignore=skip))


@pytest.mark.skipif(shutil.which("git") is None, reason="нет git")
def test_selftest_passes(capsys):
    assert devMerge.main(["--selftest"]) == 0
    assert capsys.readouterr().out == "Самопроверка: всё сходится.\n"


def test_landed_is_read_from_the_map(repo):
    said: list[str] = []
    delivery = devMerge.Delivery(repo, say=said.append)
    root = repo / "architecture"
    # в образце изменение идёт: change.md на месте — перенос не сделан
    assert not delivery.landed(root)
    assert said == [
        "стоп: перенос не сделан — идёт шаг «блоки» изменения «Оплата с повтором»,"
        " md/TOBE/change.md на месте: сначала python architecture/tools/change.py land"
        " --yes и коммит"
    ]
    said.clear()
    shutil.rmtree(root / "md" / "TOBE")
    (root / "md" / "TOBE").mkdir()
    assert delivery.landed(root)
    assert said == ["перенос: сделан — md/TOBE/change.md нет"]
    # состояние, в котором шаг не узнать, — тоже стоп
    said.clear()
    (root / "md" / "TOBE" / "blocks").mkdir()
    (root / "md" / "TOBE" / "blocks" / "b1.md").write_text("# блок\n", "utf-8")
    assert not delivery.landed(root)
    assert said[0].startswith("стоп: состояние изменения не прочитать — ")


def test_map_must_be_checked_and_built(repo, capsys):
    said: list[str] = []
    delivery = devMerge.Delivery(repo, say=said.append)
    root = repo / "architecture"
    # страницы не собраны
    assert not delivery.map_is_clean(root)
    assert said[0] == "check.py: ошибок: 0"
    assert said[1].startswith("стоп: собранное устарело или не собирается")
    assert "python architecture/tools/build.py" in said[1]
    # собраны — чисто
    assert build.main(["--root", str(root)]) == 0
    capsys.readouterr()
    said.clear()
    assert delivery.map_is_clean(root)
    assert said == ["check.py: ошибок: 0", "build --check: собранное свежо"]
    # ошибка в документе — стоп с первыми строками проверки
    doc = root / "md" / "ASIS" / "orders" / "methods" / "orders-get.md"
    text = doc.read_text(encoding="utf-8")
    doc.write_text(text.replace("Доступ: без входа\n", ""), "utf-8", newline="\n")
    said.clear()
    assert not delivery.map_is_clean(root)
    assert said[0].startswith("стоп: check.py нашёл ошибки (код 1):\n")
    assert "md/ASIS/orders/methods/orders-get.md · шаблон · " in said[0]


def test_wrong_calls(capsys):
    assert devMerge.main([]) == 2
    assert devMerge.main(["pr"]) == 2
    assert devMerge.main(["merge"]) == 2
    err = capsys.readouterr().err
    assert "check, pr, merge или --selftest" in err
    assert "у pr нужны --title и --body-file" in err
    assert "у merge нужен номер PR" in err
