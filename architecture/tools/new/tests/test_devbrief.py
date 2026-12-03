"""Тесты devBrief.py — брифа агенту блока.

Зачем. Бриф — единственное, что агент блока знает о задаче: пропущенный документ в списке «что прочитать» — код
не по описанию, а бриф с незаполненным местом — агент, который угадывает.

Что проверяет. На копии образца ../samples/good и своём маленьком шаблоне во временной папке pytest (шаблон
скилла тесты не читают): подстановки для блока b2 — блок, название, изменение, ветка, документ блока и список
{{читать}}: документ блока, его документы с «было» и «новый», change.md, требования, блок из «После:», стандарт,
шаблоны задетых типов; у блока b1 — уходящий документ; у блока без «Документы:» — только документ блока,
change.md, требования и стандарт. Неизвестное место шаблона — код 2; файл уже есть — отказ, --force — заново.
--check: угловые скобки вне кода — незаполненное, в коде — только места самого шаблона, адрес и раздел «Формат
ответа» не считаются.

Кто пишет: вместе с правкой devBrief.py. Образец тесты не меняют.

Как прогнать (из корня репо):  python -m pytest architecture/tools/new/tests/test_devbrief.py -q
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import devBrief  # noqa: E402
import mapdoc  # noqa: E402

SAMPLE = TOOLS / "samples" / "good"
TEMPLATE = """<!-- Шаблон брифа для тестов: комментарий в бриф не попадает. -->
Ты — агент блока **{{блок}} «{{название блока}}»** изменения «{{изменение}}». Репо <путь>, ветка `{{ветка}}`.

## Задание
Твоё задание — документ блока {{документ блока}}: сделай правдой его документы.

## Прочитать целиком
{{читать}}

## Граница
1. `<путь>` — <что именно>.

## Проверки
1. `<команда>` → ожидается <число>; ожидаемое время — ~<N> минут.

## Формат ответа
```
STATUS: COMPLETED | PARTIAL
FILES: <путь> — что сделано
```
"""
LIVE_BLOCK = """# проверка вживую на настоящих данных

Весь путь заказа на настоящих данных: кода блок не меняет.

Где: orders, web

## Что в коде

- ничего: блок только проверяет

## Тесты

- заказ с молчащим шлюзом доходит до `paid` — проверка вживую

## Готово, когда

- вживую пройден весь путь заказа
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Копия образца: корень репо; корень карты — repo / "architecture"."""
    skip = shutil.ignore_patterns("html", "__pycache__")
    return Path(shutil.copytree(SAMPLE, tmp_path / "repo", ignore=skip))


@pytest.fixture
def template(tmp_path: Path) -> Path:
    path = tmp_path / "brief-block.md"
    path.write_text(TEMPLATE, encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def run(repo: Path, template: Path, capsys: pytest.CaptureFixture):
    """devBrief.py на копии образца со своим шаблоном: (код выхода, напечатанное)."""

    def call(*args: str) -> tuple[int, str]:
        root = ["--root", str(repo / "architecture"), "--template", str(template)]
        code = devBrief.main([*args, *root])
        got = capsys.readouterr()
        return code, got.out + got.err

    return call


def kit(path: Path, repo: Path) -> str:
    """Путь файла набора, как его пишет бриф: файл лежит вне копии образца — путь полный."""
    return devBrief.kit_path(path, repo.resolve())


def reading(text: str) -> list[str]:
    """Строки {{читать}} собранного брифа."""
    body = text.split("## Прочитать целиком\n", 1)[1].split("\n\n## Граница", 1)[0]
    return body.split("\n")


def test_brief_of_block_b2(repo, run, tmp_path):
    out = tmp_path / "out" / "brief_b2.md"
    code, said = run("b2", "--out", str(out))
    assert code == 0, said
    assert f"{out}: бриф блока из шаблона, заполнить мест: 5" in said
    assert f"python architecture/tools/devBrief.py --check {out}" in said
    text = out.read_text(encoding="utf-8")
    assert text.startswith(
        "Ты — агент блока **b2 «web: ожидание оплаты»** изменения «Оплата с повтором»."
        " Репо <путь>, ветка `change/payment-retry`.\n"
    )
    assert "документ блока architecture/md/TOBE/blocks/b2.md: сделай" in text
    assert "{{" not in text and "<!--" not in text
    card = "architecture/md"
    assert reading(text) == [
        f"- {card}/TOBE/blocks/b2.md — документ блока: что в коде, тесты, «Готово, когда»",
        f"- {card}/TOBE/web/pages/orders.md — экран «/orders» — как будет; было:"
        f" {card}/ASIS/web/pages/orders.md",
        f"- {card}/TOBE/web/links/orders.md — связь «web → orders» — как будет; было:"
        f" {card}/ASIS/web/links/orders.md",
        f"- {card}/TOBE/web/storage/cart.md — хранилище «cart» — как будет; было:"
        f" {card}/ASIS/web/storage/cart.md",
        f"- {card}/TOBE/web/storage/pending-order.md — хранилище «pending-order» —"
        " как будет; новый",
        f"- {card}/TOBE/web/settings.md — настройки «Настройки web» — как будет; было:"
        f" {card}/ASIS/web/settings.md",
        f"- {card}/TOBE/web/processes/order-create.md — срез «web · Создание заказа» —"
        f" как будет; было: {card}/ASIS/web/processes/order-create.md",
        f"- {card}/TOBE/_processes/order-create.md — процесс «Создание заказа» —"
        f" как будет; было: {card}/ASIS/_processes/order-create.md",
        f"- {card}/TOBE/change.md — изменение: что меняем и зачем, решения",
        "- _backlog/promt-payment-retry.md — требования изменения: решения решающего",
        f"- {card}/TOBE/blocks/b1.md — блок b1 «orders: повтор оплаты, ответ 202"
        " и доводка фоном» — идёт раньше, сделан",
        f"- {kit(mapdoc.standard_path(), repo)} — стандарт письма документов карты",
        *(
            f"- {kit(mapdoc.templates_dir() / name, repo)} — шаблон типа «{kind}»"
            for name, kind in (
                ("link.md", "связь"),
                ("page.md", "экран"),
                ("storage.md", "хранилище"),
                ("settings.md", "настройки"),
                ("process.md", "процесс"),
                ("slice.md", "срез"),
            )
        ),
    ]


def test_brief_names_leaving_documents_and_task_folder(repo, run, tmp_path):
    # требования — файл и md папки задачи рядом с ним: в бриф идут все
    notes = repo / "_backlog" / "payment-retry" / "notes.md"
    notes.parent.mkdir()
    notes.write_text("# Заметки\n", encoding="utf-8", newline="\n")
    out = tmp_path / "brief_b1.md"
    assert run("1", "--out", str(out))[0] == 0  # номер блока — b1 или 1
    lines = reading(out.read_text(encoding="utf-8"))
    card = "architecture/md"
    assert lines[0].startswith(f"- {card}/TOBE/blocks/b1.md — документ блока")
    assert (
        f"- {card}/TOBE/orders/jobs/settle.md — фоновая работа «Доводит оплату» —"
        " как будет; новый" in lines
    )
    leaving = [line for line in lines if "/ASIS/orders/problems/no-retry.md" in line]
    assert len(leaving) == 1
    assert leaving[0].startswith(
        f"- {card}/ASIS/orders/problems/no-retry.md — проблема «Оплата не повторяется:"
    )
    assert leaving[0].endswith("» — уходит: его код блок удаляет")
    at = lines.index(
        f"- {card}/TOBE/change.md — изменение: что меняем и зачем, решения"
    )
    assert lines[at + 1 : at + 3] == [
        "- _backlog/promt-payment-retry.md — требования изменения: решения решающего",
        "- _backlog/payment-retry/notes.md — требования изменения: решения решающего",
    ]
    assert any(line.endswith("— шаблон типа «проблема»") for line in lines)
    assert not any("блок b2" in line for line in lines)  # «После:» у b1 нет


def test_brief_of_block_without_documents(repo, run, tmp_path):
    """Блок, который документов не меняет: читать — документ блока, change.md, требования и стандарт."""
    path = repo / "architecture" / "md" / "TOBE" / "blocks" / "b3.md"
    path.write_text(LIVE_BLOCK, encoding="utf-8", newline="\n")
    out = tmp_path / "brief_b3.md"
    code, said = run("b3", "--out", str(out))
    assert code == 0, said
    card = "architecture/md"
    assert reading(out.read_text(encoding="utf-8")) == [
        f"- {card}/TOBE/blocks/b3.md — документ блока: что в коде, тесты, «Готово, когда»",
        f"- {card}/TOBE/change.md — изменение: что меняем и зачем, решения",
        "- _backlog/promt-payment-retry.md — требования изменения: решения решающего",
        f"- {kit(mapdoc.standard_path(), repo)} — стандарт письма документов карты",
    ]


def test_existing_file_is_kept_without_force(repo, run, tmp_path):
    out = tmp_path / "brief.md"
    out.write_text("бриф прошлого изменения\n", encoding="utf-8")
    code, said = run("b2", "--out", str(out))
    assert code == 1 and "файл уже есть" in said and "--force" in said
    assert out.read_text(encoding="utf-8") == "бриф прошлого изменения\n"
    assert run("b2", "--out", str(out), "--force")[0] == 0
    assert out.read_text(encoding="utf-8").startswith("Ты — агент блока **b2 ")


def test_unknown_place_in_template_is_an_error(repo, run, template, tmp_path):
    template.write_text(TEMPLATE + "\n{{правки}} и {{ якорь }}\n", encoding="utf-8")
    out = tmp_path / "brief.md"
    code, said = run("b2", "--out", str(out))
    assert code == 2
    assert "в шаблоне неизвестные места: {{правки}}, {{ якорь }}" in said
    assert "известные — {{блок}}, {{название блока}}" in said
    assert not out.exists()


def test_refusals_and_wrong_calls(repo, run, tmp_path, capsys):
    out = tmp_path / "brief.md"
    code, said = run("b7", "--out", str(out))
    assert code == 1 and "блока b7 нет в md/TOBE/blocks/: b1, b2" in said
    code, said = run("блок", "--out", str(out))
    assert code == 2 and "b2 или 2" in said
    code, said = run("b2")
    assert code == 2 and "нужно <блок> --out <файл> или --check <файл>" in said
    # блок называет документ, которого нет, — бриф не собирается
    block = repo / "architecture" / "md" / "TOBE" / "blocks" / "b2.md"
    text = block.read_text(encoding="utf-8")
    block.write_text(
        text.replace("../web/pages/orders.md", "../web/pages/no.md"), "utf-8"
    )
    code, said = run("b2", "--out", str(out))
    assert code == 1 and "документ, которого нет: ../web/pages/no.md" in said
    # изменения нет
    shutil.rmtree(repo / "architecture" / "md" / "TOBE")
    code, said = run("b2", "--out", str(out))
    assert code == 1 and "изменения нет" in said
    assert not out.exists()
    # шаблона нет, карты нет
    root = str(repo / "architecture")
    lost = ["--template", str(tmp_path / "no.md")]
    assert devBrief.main(["b2", "--out", str(out), "--root", root, *lost]) == 2
    assert "шаблона брифа нет" in capsys.readouterr().err
    assert devBrief.main(["b2", "--out", str(out), "--root", str(tmp_path)]) == 2


def test_default_template_is_the_skill_template():
    repo = mapdoc.default_root().parent
    assert devBrief.TEMPLATE == (
        repo / ".claude" / "skills" / "dev-block" / "templates" / "brief-block.md"
    )


# ─── --check ───────────────────────────────────────────────────────────────────────────────────────


def fill(text: str) -> str:
    """Бриф, в котором основная сессия заполнила все свои места."""
    head, tail = text.split(devBrief.TAIL, 1)
    for place, value in (
        ("Репо <путь>", "Репо D:/work/shop"),
        ("`<путь>` — <что именно>", "`src/web/src/api.ts` — функция getOrder"),
        ("`<команда>`", "`npm test`"),
        ("<число>", "12 зелёных"),
        ("~<N> минут", "~20 минут"),
    ):
        assert place in head, place
        head = head.replace(place, value)
    return head + devBrief.TAIL + tail


def test_check_names_what_is_not_filled(repo, run, tmp_path):
    out = tmp_path / "brief.md"
    assert run("b2", "--out", str(out))[0] == 0
    code, said = run("--check", str(out))
    assert code == 1
    assert said.splitlines() == [
        "не заполнено: <путь>",
        "не заполнено: <что именно>",
        "не заполнено: <команда>",
        "не заполнено: <число>",
        "не заполнено: <N>",
    ]
    out.write_text(fill(out.read_text(encoding="utf-8")), encoding="utf-8")
    code, said = run("--check", str(out))
    assert (code, said) == (0, "бриф готов: можно запускать агента\n")
    code, said = run("--check", str(tmp_path / "no.md"))
    assert code == 2 and "файла брифа нет" in said


def test_check_rules_for_code_addresses_and_tail(template):
    places = devBrief.template_places(template)
    assert {"<путь>", "<что именно>", "<команда>", "<число>", "<N>"} <= places
    ready = "## Граница\n1. `src/a.ts` — сделать.\n\n## Формат ответа\nFILES: <путь>\n"

    def found(extra: str) -> list[str]:
        return devBrief.check_text(
            ready.replace("## Граница\n", "## Граница\n" + extra), places
        )

    assert found("") == []  # раздел «Формат ответа» заполняет агент
    # код в обратных кавычках и в ограде — не место для заполнения
    code = (
        "1. `src/media.ts` — `Promise<MediaFile[]>`, ``<script>``, `<MediaPage />`.\n"
        "```tsx\nconst p = <MediaPage />;\n```\n"
    )
    assert found(code) == []
    # места самого шаблона — незаполненное и в кавычках, и без них
    assert found("1. `<путь>` — что сделать.\n") == ["не заполнено: <путь>"]
    assert found("1. <путь> — что сделать.\n") == ["не заполнено: <путь>"]
    # свои угловые скобки вне кода — незаполненное; адрес — нет
    assert found("`Promise` и <имя>\n") == ["не заполнено: <имя>"]
    assert found("Co-Authored-By: Имя <a@b.c>\n") == []
    # шаблона нет — своих мест у него нет: скобки в коде не считаются
    assert devBrief.template_places(template.parent / "no.md") == set()
    assert devBrief.check_text("1. `<путь>` — что сделать.\n", set()) == []
