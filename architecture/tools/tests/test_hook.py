"""Тесты hook.py — хуков Claude Code для карты.

Зачем. Хук живой у всех сессий: правило, которое перестало ловить, пропустит запись md мимо проверки или правку
собранного руками, а правило, которое ловит лишнее, остановит обычную работу. Тесты держат обе стороны.

Что проверяет.
  До Edit и Write (pre-edit): нельзя — страницы html, собранные оглавления md, факты, суммы; можно — документы
  карты, настройки, md рядом с картой (PROCESS.md, шаблоны), код.
  До Bash и PowerShell (pre-shell): нельзя писать, удалять и переносить md карты командами оболочки и встроенным
  Python; можно — скрипты карты отдельной частью команды, чтение карты, запись во временную папку, md не карты.
  После Edit и Write (post-edit), на копии образца во временной папке pytest: чистый документ — код 0 и молчание;
  ошибки документа и тех, кто на него ссылается, — код 2 с текстом; напоминание о версии «как будет»;
  напоминание о сборке после правки настроек.
  Корень карты находится сам: образец ../samples/good — такая же карта, хотя лежит внутри папки инструментов.
  Вызов скриптом: вход JSON, неизвестный режим, неразобранный вход.

Кто пишет: вместе с правкой hook.py. Образец тесты не меняют: всё, что пишет, — на копии.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_hook.py -q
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
import build  # noqa: E402
import hook  # noqa: E402

GOOD = TOOLS / "samples" / "good"  # корень репо образца; карта — GOOD / "architecture"
MD = "architecture/md"
GET = f"{MD}/ASIS/orders/methods/orders-get.md"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Копия образца без собранных страниц: корень репо; корень карты — repo / "architecture"."""
    skip = shutil.ignore_patterns("html", "__pycache__")
    return Path(shutil.copytree(GOOD, tmp_path / "repo", ignore=skip))


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"в {path.name} нет «{old}»"
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


# ─── до Edit и Write ───────────────────────────────────────────────────────────────────────────────

EDIT_DENY = {
    "страница html": "architecture/html/ASIS/index.html",
    "страница сервиса": "architecture/html/ASIS/orders/service.html",
    "стили страниц": "architecture/html/_shared/page.css",
    "оглавление системы": f"{MD}/ASIS/index.md",
    "оглавление сервиса": f"{MD}/ASIS/orders/index.md",
    "оглавление сервиса, которого ещё нет": f"{MD}/ASIS/billing/index.md",
    "факты кода": f"{MD}/ASIS/orders/.facts.json",
    "суммы кода": f"{MD}/.sums.json",
}
EDIT_ALLOW = {
    "документ «как есть»": GET,
    "документ «как будет»": f"{MD}/TOBE/change.md",
    "новый документ": f"{MD}/TOBE/orders/methods/orders-cancel.md",
    "index.md глубже папки сервиса": f"{MD}/ASIS/orders/methods/index.md",
    "настройки карты": "architecture/project/settings.yaml",
    "md рядом с картой": "architecture/PROCESS.md",
    "шаблон типа": "architecture/templates/method.md",
    "инструмент": "architecture/tools/check.py",
    "код сервиса": "src/orders/orders/api.py",
    "требования": "_backlog/payment-retry/README.md",
}


def pre_edit(path: str, cwd: Path = GOOD) -> int:
    return hook.pre_edit({"tool_input": {"file_path": path}, "cwd": str(cwd)})


@pytest.mark.parametrize("name", EDIT_DENY)
def test_edit_deny(name: str, capsys) -> None:
    assert pre_edit(EDIT_DENY[name]) == 2
    said = capsys.readouterr().err
    assert EDIT_DENY[name].removeprefix("architecture/") in said


@pytest.mark.parametrize("name", EDIT_ALLOW)
def test_edit_allow(name: str, capsys) -> None:
    assert pre_edit(EDIT_ALLOW[name]) == 0
    assert capsys.readouterr().err == ""


def test_edit_deny_says_who_writes_the_file(capsys) -> None:
    for path, word in (
        (EDIT_DENY["страница html"], "python architecture/tools/build.py"),
        (EDIT_DENY["оглавление сервиса"], "оглавление собирает build.py"),
        (EDIT_DENY["факты кода"], "python architecture/tools/extract.py"),
        (EDIT_DENY["суммы кода"], "python architecture/tools/check.py --accept"),
    ):
        assert pre_edit(path) == 2
        assert word in capsys.readouterr().err


def test_built_mark_is_the_one_build_writes(repo: Path) -> None:
    # пометку «собрано, руками не править» пишет build.py: хук узнаёт её по началу
    assert build.MARK.startswith(hook.BUILT_MARK)
    index = repo / MD / "ASIS" / "orders" / "index.md"
    assert index.read_text(encoding="utf-8").startswith(hook.BUILT_MARK)
    # любой md карты с пометкой сборщика в первой строке — собранное
    odd = repo / MD / "ASIS" / "orders" / "contents.md"
    odd.write_text(build.MARK + "\n# orders\n", encoding="utf-8", newline="\n")
    assert pre_edit(str(odd), repo) == 2
    odd.write_text("# orders\n", encoding="utf-8", newline="\n")
    assert pre_edit(str(odd), repo) == 0


def test_file_outside_any_map_is_not_ours(tmp_path: Path) -> None:
    lone = tmp_path / "html" / "index.html"
    assert pre_edit(str(lone), tmp_path) == 0
    assert hook.classify(lone) == (None, "", "other")
    assert hook.pre_edit({"tool_input": {}}) == 0


def test_sample_inside_tools_is_its_own_map() -> None:
    # проверочная карта лежит в папке инструментов настоящей карты: корень у неё свой
    root, rel, kind = hook.classify(GOOD / GET)
    assert root == GOOD / "architecture"
    assert (rel, kind) == ("md/ASIS/orders/methods/orders-get.md", "md")
    assert hook.classify(GOOD / "architecture" / "html" / "x.html")[2] == "generated"
    # а сами инструменты и шаблоны рядом — не md карты
    assert hook.classify(TOOLS / "templates" / "method.md")[2] == "other"
    assert hook.classify(TOOLS / "FACTS.md")[2] == "other"


# ─── до Bash и PowerShell ──────────────────────────────────────────────────────────────────────────

CART = f"{MD}/TOBE/web/storage/cart.md"
SHELL_DENY = {
    "rm": f"rm {CART}",
    "rm в составной команде": f"cd . && rm -f {CART}",
    "mv": f"mv {CART} {MD}/TOBE/web/storage/basket.md",
    "cp поверх": f"cp notes.txt {GET}",
    "sed -i": f"sed -i 's/a/b/' {GET}",
    "перенаправление": f"echo x > {GET}",
    "дописать": f"echo x >> {GET}",
    "tee": f"echo x | tee {GET}",
    "git checkout --": f"git checkout -- {GET}",
    "git restore": f"git restore {GET}",
    "git rm": f"git rm {CART}",
    "удалить собранное оглавление": f"rm {MD}/ASIS/orders/index.md",
    "после скрипта карты": f"python architecture/tools/build.py && rm {CART}",
    "PowerShell Remove-Item": f"Remove-Item {CART}",
    "PowerShell Set-Content": f"Set-Content -Path {GET} -Value x",
    "PowerShell Move-Item": f"Move-Item {CART} {MD}/TOBE/web/storage/basket.md",
    "PowerShell [IO.File]": f'[IO.File]::WriteAllText("{GET}", "x")',
    "write_text по пути md": f"""python -c "from pathlib import Path; Path('{MD}/TOBE/orders/settings.md').write_text('x')" """,
    "цикл по TOBE с записью назад": f"""python - <<'EOF'
from pathlib import Path
for f in Path("{MD}/TOBE").rglob("*.md"):
    f.write_text(f.read_text(encoding="utf-8").replace("a", "b"), encoding="utf-8")
EOF""",
    "open(p, 'w') через имя": f"""python -c "p = '{MD}/ASIS/orders/service.md'; open(p, 'w').write('x')" """,
    "shutil.copy в md": f"""python - <<EOF
import shutil
shutil.copy('x.md', '{MD}/ASIS/orders/problems/no-retry.md')
EOF""",
    "Path.open('w')": f"""python -c "from pathlib import Path; Path('{GET}').open('w').write('x')" """,
    "unlink": f"""python -c "from pathlib import Path; Path('{CART}').unlink()" """,
    "rmtree папки карты": f"""python -c "import shutil; shutil.rmtree('{MD}/TOBE')" """,
    "цель не видна, скрипт трогает карту": f"""python - {GET} <<'EOF'
import sys
open(sys.argv[1], "w").write("x")
EOF""",
}
SHELL_ALLOW = {
    "чтение карты, запись в $S": f"""python - <<'EOF'
import os
from pathlib import Path
S = Path(os.environ["S"])
text = Path("{GET}").read_text(encoding="utf-8")
out = S / "out.txt"
out.write_text(text, encoding="utf-8")
EOF""",
    "копии md карты в $S по имени": f"""python - <<'EOF'
import os
from pathlib import Path
for f in Path("{MD}/TOBE").rglob("*.md"):
    (Path(os.environ["S"]) / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
EOF""",
    "чтение open без режима": f"""python -c "print(open('{GET}', encoding='utf-8').read())" """,
    "запись не в карту": """python -c "from pathlib import Path; Path('src/orders/app.py').write_text('x')" """,
    "запись в tools/ карты": """python -c "from pathlib import Path; Path('architecture/tools/x.py').write_text('x')" """,
    "запись отчёта не md под картой": """python -c "from pathlib import Path; Path('architecture/md/report.txt').write_text('x')" """,
    "grep по тексту записи": "grep -n write_text architecture/tools/hook.py",
    "чтение md карты": f"cat {GET} | head -5",
    "вывод в файл не md": f"cat {GET} > out.txt",
    "rm md рядом с картой": "rm architecture/PROCESS.md",
    "sed -i в шаблоне": "sed -i 's/a/b/' architecture/templates/method.md",
    "запись md в tools/": "echo x > architecture/tools/notes.md",
    "md вне карты": "echo x >> _backlog/payment-retry/README.md",
    "скрипт build.py": "python architecture/tools/build.py",
    "скрипт change.py rm": f"python architecture/tools/change.py rm {CART}",
    "скрипт change.py land": "python architecture/tools/change.py land --yes",
    "скрипт check.py --doc": f"PYTHONIOENCODING=utf-8 python architecture/tools/check.py --doc {GET}",
    "скрипт extract.py": "py architecture/tools/extract.py orders",
    "скрипт live.py": "python3 architecture/tools/live.py",
    "скрипт backlog.py": "python architecture/tools/backlog.py drop payment-retry",
    "скрипт до переноса набора": f"python architecture/tools/change.py tobe {GET}",
    "скрипт после cd": f"cd . && python architecture/tools/change.py rm {CART}",
}


def pre_shell(cmd: str) -> int:
    return hook.pre_shell({"tool_input": {"command": cmd}, "cwd": str(GOOD)})


@pytest.mark.parametrize("name", SHELL_DENY)
def test_shell_deny(name: str, capsys) -> None:
    assert pre_shell(SHELL_DENY[name]) == 2
    said = capsys.readouterr().err
    # отказ называет выход: Edit и Write, а удалить и перенести — скриптом карты
    assert "Edit или Write" in said and "python architecture/tools/change.py rm" in said


@pytest.mark.parametrize("name", SHELL_ALLOW)
def test_shell_allow(name: str, capsys) -> None:
    assert pre_shell(SHELL_ALLOW[name]) == 0
    assert capsys.readouterr().err == ""


def test_shell_without_command_is_allowed() -> None:
    assert hook.pre_shell({"tool_input": {}}) == 0
    assert hook.pre_shell({}) == 0


# ─── после Edit и Write ────────────────────────────────────────────────────────────────────────────


def post_edit(repo: Path, rel: str, capsys) -> tuple[int, str, str]:
    """post-edit на копии образца: (код выхода, stdout, stderr)."""
    code = hook.post_edit({"tool_input": {"file_path": rel}, "cwd": str(repo)})
    got = capsys.readouterr()
    return code, got.out, got.err


def context(out: str) -> str:
    """Строка дополнительного контекста из ответа хука."""
    data = json.loads(out)["hookSpecificOutput"]
    assert data["hookEventName"] == "PostToolUse"
    return data["additionalContext"]


def test_clean_document_is_silent(repo: Path, capsys) -> None:
    assert post_edit(repo, GET, capsys) == (0, "", "")
    assert post_edit(repo, f"{MD}/TOBE/blocks/b2.md", capsys) == (0, "", "")


def test_document_errors_come_back_with_code_2(repo: Path, capsys) -> None:
    edit(repo / GET, "(../storage/orders.md)", "(../storage/order.md)")
    code, out, err = post_edit(repo, GET, capsys)
    assert code == 2 and out == ""
    lines = err.splitlines()
    assert (
        lines[0] == "md/ASIS/orders/methods/orders-get.md: проверка документа — ошибки"
    )
    assert lines[1].startswith("md/ASIS/orders/methods/orders-get.md · ссылка · ")
    assert "файла нет" in lines[1]
    assert lines[-1] == "ошибок: 1"
    # чужие ошибки хук не показывает: правлен другой документ — молчание
    assert post_edit(repo, f"{MD}/ASIS/catalog/service.md", capsys) == (0, "", "")


def test_errors_of_those_who_link_are_shown(repo: Path, capsys) -> None:
    # у хранилища сменили якорь: сам документ чист, сломалась ссылка среза, который на него ссылается
    picks = f"{MD}/ASIS/stock/storage/picks.md"
    edit(repo / picks, "## picked_at {#picked_at}", "## picked_at {#picked}")
    code, out, err = post_edit(repo, picks, capsys)
    assert code == 2
    assert "md/ASIS/stock/processes/order-delivery.md:done · ссылка · " in err
    assert "якоря #picked_at в цели нет" in err


def test_asis_document_with_tobe_version_gets_a_reminder(repo: Path, capsys) -> None:
    orders = f"{MD}/ASIS/orders/storage/orders.md"
    code, out, err = post_edit(repo, orders, capsys)
    assert (code, err) == (0, "")
    assert context(out) == (
        "md/ASIS/orders/storage/orders.md: у документа есть версия „как будет“:"
        " md/TOBE/orders/storage/orders.md — правь и её"
    )
    # ошибки и напоминание — вместе, кодом 2
    edit(repo / orders, "{#status}", "{#state}")
    code, out, err = post_edit(repo, orders, capsys)
    assert code == 2 and out == ""
    assert err.splitlines()[-1] == (
        "у документа есть версия „как будет“: md/TOBE/orders/storage/orders.md — правь и её"
    )
    edit(repo / orders, "{#state}", "{#status}")
    # версии «как будет» у документа нет — напоминания нет; сам документ «как будет» — тоже без него
    assert post_edit(repo, GET, capsys) == (0, "", "")
    assert post_edit(repo, f"{MD}/TOBE/orders/settings.md", capsys) == (0, "", "")


def test_no_reminder_when_no_change_is_going(repo: Path, capsys) -> None:
    # в md/TOBE лежит файл, а change.md нет: изменения нет — напоминать не о чем
    assert hook.tobe_twin(repo / "architecture", "md/ASIS/orders/storage/orders.md")
    (repo / MD / "TOBE" / "change.md").unlink()
    assert not hook.tobe_twin(repo / "architecture", "md/ASIS/orders/storage/orders.md")
    assert not hook.tobe_twin(repo / "architecture", "md/TOBE/orders/storage/orders.md")


def test_project_settings_remind_to_build(repo: Path, capsys) -> None:
    for name in ("settings.yaml", "services.yaml"):
        code, out, err = post_edit(repo, f"architecture/project/{name}", capsys)
        assert (code, err) == (0, "")
        assert context(out) == (
            f"правлены настройки карты project/{name} — собери страницы:"
            " python architecture/tools/build.py"
        )


def test_not_map_files_are_not_checked(repo: Path, capsys) -> None:
    for rel in (
        "src/orders/orders/api.py",
        "_backlog/payment-retry/README.md",
        "architecture/PROCESS.md",
        "architecture/templates/method.md",
        f"{MD}/notes.txt",
    ):
        assert post_edit(repo, rel, capsys) == (0, "", "")
    assert hook.post_edit({"tool_input": {}}) == 0


def test_md_outside_worlds_is_named(repo: Path, capsys) -> None:
    # md под md/, но не в md/ASIS и не в md/TOBE: документом карты он не станет — хук говорит об этом
    stray = repo / MD / "notes.md"
    stray.write_text("# Заметки\n", encoding="utf-8", newline="\n")
    code, out, err = post_edit(repo, f"{MD}/notes.md", capsys)
    assert code == 2 and "документа нет в карте" in err


# ─── вызов скриптом ────────────────────────────────────────────────────────────────────────────────


def call(mode: str, data: object) -> subprocess.CompletedProcess:
    raw = data if isinstance(data, bytes) else json.dumps(data).encode("utf-8")
    return subprocess.run(
        [sys.executable, str(TOOLS / "hook.py"), mode], input=raw, capture_output=True
    )


def test_runs_as_claude_code_calls_it(repo: Path) -> None:
    asked = {"tool_name": "Edit", "tool_input": {"file_path": GET}, "cwd": str(repo)}
    done = call("pre-edit", asked)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    done = call("post-edit", asked)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    asked["tool_input"] = {"file_path": f"{MD}/ASIS/index.md"}
    done = call("pre-edit", asked)
    assert done.returncode == 2
    assert "оглавление собирает build.py" in done.stderr.decode("utf-8")
    shell = {"tool_name": "Bash", "tool_input": {"command": f"rm {GET}"}}
    done = call("pre-shell", {**shell, "cwd": str(repo)})
    assert done.returncode == 2
    assert "мимо Edit/Write" in done.stderr.decode("utf-8")
    assert call("pre-shell", b"").returncode == 0  # пустой вход — нечего проверять


def test_bad_input_and_unknown_mode_are_not_swallowed() -> None:
    done = call("pre-edit", b"{not json")
    assert done.returncode == 2 and "вход не разобран" in done.stderr.decode("utf-8")
    done = call("сборка", {})
    assert done.returncode == 2
    assert "неизвестный режим" in done.stderr.decode("utf-8")


def test_sums_waiting_for_review_do_not_block(repo: Path, capsys) -> None:
    # у документа «как есть» без новой версии сумма кода не записана: это список сверки, а не ошибка правки
    sums = repo / MD / ".sums.json"
    edit(
        sums,
        '"src/orders/orders/api.py::read_order"',
        '"src/orders/orders/api.py::read_orders"',
    )
    code, out, err = post_edit(repo, GET, capsys)
    assert (code, err) == (0, "")
    assert context(out).startswith(
        "md/ASIS/orders/methods/orders-get.md: ждут сверки с кодом: 1 — "
    )
    # настоящая ошибка документа блокирует по-прежнему, а про сверку — строкой после неё
    edit(repo / GET, "(../storage/orders.md)", "(../storage/order.md)")
    code, out, err = post_edit(repo, GET, capsys)
    assert code == 2 and out == ""
    lines = err.splitlines()
    assert " · ссылка · " in lines[1] and lines[2] == "ошибок: 1"
    assert lines[3].startswith("ждут сверки с кодом: 1 — ")
    assert not any(" · сумма · " in x for x in lines)


def test_unfinished_description_does_not_block(repo: Path, capsys) -> None:
    # документ «как будет» ещё не вписан в блок работ: описание не дописано, а сам документ без ошибок
    b2 = repo / MD / "TOBE" / "blocks" / "b2.md"
    edit(b2, "[Настройки web](../web/settings.md) · ", "")
    code, out, err = post_edit(repo, f"{MD}/TOBE/web/settings.md", capsys)
    assert (code, err) == (0, "")
    said = context(out)
    assert "осталось в описании изменения: " in said
    assert "документ не стоит ни в одном блоке работ" in said


def test_word_warnings_are_named_and_do_not_block(repo: Path, capsys) -> None:
    # слово из списка настроек проекта — предупреждение: хук его называет, правку не останавливает
    settings = repo / "architecture" / "project" / "settings.yaml"
    with settings.open("a", encoding="utf-8", newline="\n") as file:
        file.write("\nwords:\n  эндпоинт: метод, адрес\n")
    edit(repo / GET, "Отдаёт заказ", "Этот эндпоинт отдаёт заказ")
    code, out, err = post_edit(repo, GET, capsys)
    assert (code, err) == (0, "")
    assert "слова: " in context(out) and "эндпоинт" in context(out)
