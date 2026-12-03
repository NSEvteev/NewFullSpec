"""Тесты live.py — живая проверка: факты кода заново против записанных и все проверки карты одной командой.

Зачем. Живая проверка — последний сторож перед сдачей: она обязана замолчать только тогда, когда сошлись и факты,
и карта, и назвать общее число ошибок одной строкой. Тесты держат итог, код выхода и каждый режим вызова.

Что проверяет. На копии образца ../samples/good:
  --no-facts — только проверка карты: чисто — код 0; испорченный документ — код 1 и его строка;
  без флагов — факты и карта: чисто — 0; новый метод в коде — расхождение фактов входит в общий счёт;
  --service — факты одного сервиса, проверка карты вся; сервис с code: false и сервис не из реестра — код 2;
  факты, вынутые при живом окружении, без него — подсказка поднять окружение или звать --no-facts;
  нет карты, --service вместе с --no-facts — код 2; команда из оболочки печатает итог последней строкой.

Кто пишет: вместе с правкой live.py. В репо тесты ничего не пишут: образец копируется во временную папку pytest.

Как прогнать (из корня репо):  python -m pytest architecture/tools/new/tests/test_live.py -q
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import live  # noqa: E402

GOOD = TOOLS / "samples" / "good"
MD = "architecture/md"
GET = f"{MD}/ASIS/orders/methods/orders-get.md"
API = "src/orders/orders/api.py"


@pytest.fixture
def good(tmp_path) -> Path:
    """Копия чистого образца: папка good — корень репо образца."""
    dst = tmp_path / "good"
    shutil.copytree(GOOD, dst, ignore=shutil.ignore_patterns("html", "__pycache__"))
    return dst


def run(dst: Path, service: str | None = None, facts: bool = True):
    lines: list[str] = []
    code, errors = live.run(
        dst / "architecture", service, facts=facts, out=lines.append, err=lines.append
    )
    return code, errors, lines


def spoil_document(dst: Path) -> None:
    """Ссылка md в никуда: проверка карты обязана её назвать."""
    path = dst / GET
    text = path.read_text(encoding="utf-8")
    assert "(../storage/orders.md)" in text
    text = text.replace("(../storage/orders.md)", "(../storage/nope.md)")
    path.write_text(text, encoding="utf-8", newline="\n")


def test_no_facts_on_clean_sample(good):
    assert run(good, facts=False) == (
        0,
        0,
        ["Проверка карты:", "ошибок: 0", "живая проверка: ошибок 0"],
    )


def test_no_facts_names_spoiled_document(good):
    spoil_document(good)
    code, errors, lines = run(good, facts=False)
    assert code == 1 and errors >= 1
    assert any(
        line.startswith("md/ASIS/orders/methods/orders-get.md · ссылка · ")
        for line in lines
    )
    assert lines[-2:] == [f"ошибок: {errors}", f"живая проверка: ошибок {errors}"]


def test_facts_and_map_together(good):
    code, errors, lines = run(good)
    assert (code, errors) == (0, 0), lines
    assert lines == [
        "Факты кода против записанных:",
        "web: фактов нет (facts: []) — описан одними документами",
        "orders: совпадает",
        "shared-money: совпадает",
        "факты: расхождений 0",
        "Проверка карты:",
        "ошибок: 0",
        "живая проверка: ошибок 0",
    ]
    # новый метод в коде и испорченный документ: в общем счёте — и расхождения фактов, и ошибки карты
    with (good / API).open("a", encoding="utf-8", newline="\n") as file:
        file.write(
            '\n\n@router.put("/orders/{order_id}")\nasync def put_order(order_id: str):\n'
        )
        file.write("    return None\n")
    spoil_document(good)
    code, errors, lines = run(good)
    assert code == 1
    assert "orders: расхождений 2" in lines and "факты: расхождений 2" in lines
    found = int(lines[-2].removeprefix("ошибок: "))
    assert found >= 1 and errors == 2 + found
    assert lines[-1] == f"живая проверка: ошибок {errors}"


def test_one_service_and_wrong_service(good):
    code, errors, lines = run(good, "shared-money")
    assert (code, errors) == (0, 0)
    assert lines[:3] == [
        "Факты кода против записанных:",
        "shared-money: совпадает",
        "факты: расхождений 0",
    ]
    assert not any(line.startswith("orders:") for line in lines)
    code, _, lines = run(good, "stock")
    assert code == 2 and lines == [
        "stock: кода в этом репо нет (code: false в реестре) — вынимать нечего"
    ]
    code, _, lines = run(good, "nope")
    assert code == 2 and lines == ["нет в реестре: nope"]


def test_hint_when_live_sources_are_gone(good):
    path = good / MD / "ASIS/orders/.facts.json"
    facts = json.loads(path.read_text(encoding="utf-8"))
    facts["postgres"]["live"] = True  # будто факты вынимали при поднятой базе
    path.write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
    code, errors, lines = run(good, "orders")
    assert code == 1 and errors == 1
    assert "  postgres.live: true → false" in lines
    assert live.HINT in lines and "--no-facts" in live.HINT


def test_wrong_calls(good, tmp_path, capsys):
    assert live.main(["--root", str(tmp_path), "--no-facts"]) == 2
    assert "нет папки md/" in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        live.main(
            ["--root", str(good / "architecture"), "--service", "orders", "--no-facts"]
        )
    assert stop.value.code == 2
    capsys.readouterr()
    assert (
        live.main(["--root", str(good / "architecture"), "--service", "delivery"]) == 2
    )
    assert "delivery: кода в этом репо нет" in capsys.readouterr().err


def test_command_line(good):
    command = [
        sys.executable,
        str(TOOLS / "live.py"),
        "--root",
        str(good / "architecture"),
    ]
    done = subprocess.run([*command, "--no-facts"], capture_output=True, check=False)
    out = done.stdout.decode("utf-8").splitlines()
    assert done.returncode == 0 and out[-1] == "живая проверка: ошибок 0"
    spoil_document(good)
    done = subprocess.run(command, capture_output=True, check=False)
    out = done.stdout.decode("utf-8").splitlines()
    assert done.returncode == 1
    assert "факты: расхождений 0" in out and out[-1].startswith(
        "живая проверка: ошибок "
    )
    assert out[-1] != "живая проверка: ошибок 0"
