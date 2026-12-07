"""Тесты where.py — «где мы» в изменении и ворота шагов.

Зачем. По ответу where.py скилл /dev выбирает шаг, а change.py решает, можно ли писать: шаг, названный неверно,
или ворота, открытые зря, ведут к коду до «да» и к переносу недоделанного.

Что проверяет. На копии образца ../samples/good во временной папке pytest, всегда с --no-git: шаг «блоки»
на образце, «сдача» после «Сделано:» у последнего блока и её поле «Ревью:», «старт», «описание», «Изменения
нет»; строка «Дальше:» — скилл шага и команда полным путём; ворота start, ready, approved, blocks-done; ворота
start с --task — готовность задачи бэклога к /dev, причины строками; вопросы к решающему по пометкам
в требованиях — в README.md задачи и в md её папки — и что пометкой не считается;
волны блоков; предупреждения; коды выхода. Работа с git — на подставном git: настоящий не зовётся.

Кто пишет: вместе с правкой where.py. Образец тесты не меняют.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_where.py -q
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import mapdoc  # noqa: E402
import where  # noqa: E402

SAMPLE = TOOLS / "samples" / "good"
REQUIREMENTS = "_backlog/payment-retry/README.md"
APPROVED = "Описание утверждено: 2026-10-20 · `7c1e4d2` · «да, делаем так»\n"
DONE = "\nСделано: 2026-10-22 · `1a2b3c4` · вживую три пути со снимками\n"
MARKS = """
## Ещё

- **Сколько ждать на экране** (открыто) {#d-wait}: 60 с или 120 с.
- (не согласовано) Показывать таймер ожидания.
- слово о пометке «(открыто)», `(не согласовано)` и **(открыто)** — не вопрос.

```
- (открыто) пример в ограде — не вопрос
```
"""
BLOCK = """# web: блок {n}

Что даёт блок.

Где: web
После: {after}
Документы: [cart](../web/storage/cart.md)

## Что в коде

- `src/web/src/api.ts`: правка

## Тесты

- что-то — проверка вживую

## Готово, когда

- пункт
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Копия образца: корень репо; корень карты — repo / "architecture"."""
    skip = shutil.ignore_patterns("html", "__pycache__")
    return Path(shutil.copytree(SAMPLE, tmp_path / "repo", ignore=skip))


@pytest.fixture
def ask(repo: Path, capsys: pytest.CaptureFixture):
    """where.py на копии образца без git: (код выхода, напечатанное)."""

    def call(*args: str, git: bool = False) -> tuple[int, str]:
        root = ["--root", str(repo / "architecture")]
        code = where.main([*root, *args, *([] if git else ["--no-git"])])
        got = capsys.readouterr()
        return code, got.out + got.err

    return call


class FakeGit:
    """Подставной git: отвечает именем ветки и списком незакоммиченного, помнит вызовы."""

    def __init__(self, branch: str = "main", dirty: str = ""):
        self.branch, self.dirty, self.calls = branch, dirty, []

    def __call__(self, repo: Path, *args: str, timeout: int = 10) -> tuple[bool, str]:
        self.calls.append(args)
        if args == ("branch", "--show-current"):
            return True, self.branch
        if args == ("status", "--porcelain"):
            return True, self.dirty
        return False, f"неизвестная команда: {args}"


def tobe(repo: Path) -> Path:
    return repo / "architecture" / "md" / "TOBE"


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"в {path.name} нет «{old}»"
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def append(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(text)


def only_change(repo: Path) -> None:
    """Изменение сразу после старта: change.md без «да», документов и блоков нет."""
    for path in tobe(repo).iterdir():
        if path.is_dir():
            shutil.rmtree(path)
    edit(tobe(repo) / "change.md", APPROVED, "")


# ─── шаги ──────────────────────────────────────────────────────────────────────────────────────────


def test_sample_is_on_blocks(ask):
    code, text = ask()
    assert code == 0
    assert "Изменение: «Оплата с повтором»" in text
    assert "Ветка: change/payment-retry" in text
    assert "Шаг: блоки — 3 из 4: старт ✓ · описание ✓ · блоки ← · сдача" in text
    assert "Описание: утверждено 2026-10-20" in text
    assert "Документы «как будет»: 14 — новых 2, меняются 12; уходят 1" in text
    assert "Блоки: сделано 1 из 2" in text
    assert "b1 · волна 1 · сделан 2026-10-21" in text
    assert "b2 · волна 2 · можно делать · после b1 · web: ожидание оплаты" in text
    assert "Сделаны: b1" in text
    assert "Следующий: b2 — web: ожидание оплаты" in text
    assert "Можно делать одновременно: только b2" in text
    assert "Вопросы к владельцу: нет" in text
    assert "Дальше: /dev-block b2" in text
    assert "предупреждение" not in text


def test_delivery_after_last_block_is_done(repo, ask):
    append(tobe(repo) / "blocks" / "b2.md", DONE)
    code, text = ask()
    assert code == 0
    assert "Шаг: сдача — 4 из 4" in text
    assert "Блоки: сделано 2 из 2" in text
    assert "Перенос в «как есть»: не сделан — в md/TOBE документов 14, уходят 1" in text
    assert "(python architecture/tools/change.py land)" in text
    assert "Ревью: ещё не было" in text
    assert (
        "Дальше: /dev-deliver — ревью ветки и строка «Ревью: <дата> · <итог>»"
        " в change.md; затем перенос последним коммитом ветки" in text
    )
    review = "Ревью: 2026-10-23 · чиним два замечания из пяти\n"
    edit(tobe(repo) / "change.md", APPROVED, APPROVED + review)
    code, text = ask()
    assert "Ревью: пройдено 2026-10-23 — чиним два замечания из пяти" in text
    assert (
        "Дальше: /dev-deliver — перенос последним коммитом ветки: python"
        " architecture/tools/change.py land, затем python architecture/tools/change.py"
        " land --yes; после — PR и слияние" in text
    )
    # поле «Ревью:» — из шаблона изменения: разбор и ворота его принимают
    state = where.read(repo / "architecture")
    assert [e for e in state.model.errors if "change.md" in e] == []
    assert where.review(state) == ("2026-10-23", "чиним два замечания из пяти")
    assert "PR" not in mapdoc.TYPE["изменение"].fields


def test_next_line_names_skill_and_full_command(repo, ask):
    """«Дальше:» на каждом шаге — скилл шага и команда полным путём от корня репо."""
    tool = "python architecture/tools/"
    code, text = ask()
    assert "Дальше: /dev-block b2" in text.splitlines()
    edit(tobe(repo) / "change.md", APPROVED, "")
    code, text = ask()
    assert f"Дальше: /dev-describe — дописать, проверить ({tool}check.py, " in text
    assert f"получить «да»: {tool}change.py approve --commit <хеш>" in text
    for path in tobe(repo).iterdir():  # остаётся change.md без документов и блоков
        if path.is_dir():
            shutil.rmtree(path)
    code, text = ask()
    assert (
        f"Дальше: /dev-describe — описывать: документ «как есть» в «как будет» —"
        f" {tool}change.py tobe <путь>, новый — {tool}change.py new" in text
    )
    shutil.rmtree(tobe(repo))
    tobe(repo).mkdir()
    code, text = ask()
    assert "Дальше: /dev <задача словами> — что брать, выбирает тот, кто решает" in text


def test_no_change(repo, ask):
    shutil.rmtree(tobe(repo))
    tobe(repo).mkdir()
    (tobe(repo) / ".gitkeep").touch()
    code, text = ask()
    assert code == 0
    assert text.startswith("Изменения нет")
    assert "Дальше: /dev <задача словами>" in text
    assert ask("--gate", "start") == (
        0,
        "ворота start: открыты — изменения нет; готовность задачи к /dev не проверена:"
        " задача не названа (--task <тема>)\n",
    )
    for gate in ("ready", "approved", "blocks-done"):
        code, text = ask("--gate", gate)
        assert code == 1 and "изменения нет" in text


def test_start_gate_checks_that_the_task_is_ready(repo, ask):
    """--gate start --task — та же проверка, что backlog.py ready: не готовую задачу в работу не берут."""
    # на шаге «старт» готовность уже проверил change.py start: без --task её не смотрят
    only_change(repo)
    code, text = ask("--gate", "start")
    assert code == 0 and "старт уже идёт" in text and "готовность" not in text
    code, text = ask("--gate", "ready", "--task", "payment-retry")
    assert code == 2 and "--task — только с --gate start" in text
    shutil.rmtree(tobe(repo))
    tobe(repo).mkdir()
    assert ask("--gate", "start", "--task", "payment-retry") == (
        0,
        "ворота start: открыты — изменения нет; задача payment-retry готова к /dev\n",
    )
    code, text = ask("--gate", "start", "--task", "order-cancel")
    assert code == 1
    assert text.splitlines() == [
        "ворота start: закрыты — изменения нет; задача order-cancel не готова к /dev —"
        " причин 1; довести: /backlog (python architecture/tools/backlog.py ready"
        " order-cancel)",
        "  _backlog/order-cancel/README.md — короткая задача («Вид: короткая»):"
        " дополнить до полной — /backlog",
    ]
    append(repo / REQUIREMENTS, MARKS)
    code, text = ask("--gate", "start", "--task", "payment-retry")
    assert code == 1
    assert "задача payment-retry не готова к /dev — причин 2" in text
    assert f"\n  {REQUIREMENTS}:56 — (открыто) Сколько ждать на экране" in text


def test_start_until_something_is_described(repo, ask):
    only_change(repo)
    code, text = ask()
    assert "Шаг: старт — 1 из 4: старт ← · описание · блоки · сдача" in text
    assert "Описание: не утверждено" in text
    assert "Блоки: нет" in text
    assert "Дальше: /dev-describe — описывать" in text
    code, text = ask("--gate", "start")
    assert code == 0 and "старт уже идёт" in text
    code, text = ask("--gate", "ready")
    assert code == 1 and "описания ещё нет" in text


def test_start_lists_questions(repo, ask):
    only_change(repo)
    append(repo / REQUIREMENTS, MARKS)
    code, text = ask()
    assert "Шаг: старт" in text
    assert "Вопросы к владельцу: 2" in text
    assert (
        f"  (открыто) {REQUIREMENTS}:56 #d-wait — **Сколько ждать на экране**" in text
    )
    assert f"  (не согласовано) {REQUIREMENTS}:57 — Показывать таймер ожидания." in text
    assert "Дальше: /dev-start — открытые вопросы к владельцу: ждём ответа" in text


def test_start_says_what_is_not_filled(repo, ask):
    only_change(repo)
    change = tobe(repo) / "change.md"
    lines = change.read_text(encoding="utf-8").split("\n")
    lines[2] = "<Что меняем и зачем — 2–4 фразы.>"
    change.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    code, text = ask()
    assert "Дальше: /dev-start — заполнить change.md: первый абзац" in text


def test_describe_counts_what_holds_yes(repo, ask):
    edit(tobe(repo) / "change.md", APPROVED, "")
    code, text = ask()
    assert "Шаг: описание — 2 из 4" in text
    assert "«Да» держат: ничего — вопросов нет" in text
    assert "change.py approve" in text
    assert ask("--gate", "ready")[0] == 0
    code, text = ask("--gate", "approved")
    assert code == 1 and "нет строки «Описание утверждено:»" in text

    append(repo / REQUIREMENTS, MARKS)
    code, text = ask()
    assert "Шаг: описание" in text
    assert "«Да» держат: (открыто) — 1, (не согласовано) — 1" in text
    assert "Дальше: /dev-describe — вопросы к владельцу держат «да»" in text
    code, text = ask("--gate", "ready")
    assert code == 1 and "(открыто) — 1, (не согласовано) — 1" in text


def test_documents_without_change_is_an_error(repo, ask):
    (tobe(repo) / "change.md").unlink()
    code, text = ask()
    assert code == 2
    assert "change.md нет" in text


def test_no_map_is_an_error(tmp_path, capsys):
    assert where.main(["--root", str(tmp_path), "--no-git"]) == 2
    assert "нет папки md/" in capsys.readouterr().err


# ─── вопросы ───────────────────────────────────────────────────────────────────────────────────────


def test_marks_and_words_about_marks():
    # пометки читает mapdoc — одна функция на все инструменты; здесь — что из неё делает вопрос
    marks = mapdoc.text_marks("# Задача\n" + MARKS, "README.md")
    found = [where.question(mark) for mark in marks]
    assert [(q.file, q.line, q.mark, q.anchor) for q in found] == [
        ("README.md", 5, "открыто", "d-wait"),
        ("README.md", 6, "не согласовано", ""),
    ]
    assert found[0].text == "**Сколько ждать на экране**: 60 с или 120 с."
    assert found[1].text == "Показывать таймер ожидания."


def test_mark_in_task_folder_closes_ready(repo, ask):
    """Требования — файл по полю «Требования:» и md папки задачи рядом: пометка там — тоже вопрос."""
    approved = (tobe(repo) / "change.md").read_bytes()
    edit(tobe(repo) / "change.md", APPROVED, "")
    assert ask("--gate", "ready")[0] == 0
    notes = repo / "_backlog" / "payment-retry" / "notes.md"
    notes.parent.mkdir(exist_ok=True)
    notes.write_text("# Заметки\n\n- (открыто) Что с возвратом денег\n", "utf-8")
    code, text = ask("--gate", "ready")
    assert code == 1 and "«да» держат вопросы к владельцу: (открыто) — 1" in text
    code, text = ask()
    assert "Вопросы к владельцу: 1" in text
    assert (
        "  (открыто) _backlog/payment-retry/notes.md:3 — Что с возвратом денег" in text
    )
    # после «да» та же пометка закрывает ворота approved
    (tobe(repo) / "change.md").write_bytes(approved)
    code, text = ask("--gate", "approved")
    assert code == 1 and "после «да»" in text
    notes.unlink()
    assert ask("--gate", "approved")[0] == 0


def test_sample_requirements_have_no_questions(repo):
    # в образце пометки названы жирным — это слова о пометках
    assert "**(открыто)**" in (repo / REQUIREMENTS).read_text(encoding="utf-8")
    assert where.read(repo / "architecture").questions == []


def test_question_after_yes_closes_approved(repo, ask):
    append(repo / REQUIREMENTS, MARKS)
    code, text = ask()
    assert "Шаг: блоки" in text
    assert "предупреждение: после «да» в требованиях появилось без «да»" in text
    assert "Дальше: /dev-describe — дописать описание, показать владельцу новое" in text
    code, text = ask("--gate", "approved")
    assert code == 1 and "после «да»" in text


def test_requirements_that_cannot_be_read(repo, ask):
    (repo / REQUIREMENTS).unlink()
    code, text = ask()
    assert code == 0
    assert (
        f"предупреждение: требования не прочитать: файла требований нет: {REQUIREMENTS}"
        in text
    )
    for gate in ("ready", "approved"):
        code, text = ask("--gate", gate)
        assert code == 1 and "требования не прочитать" in text


def test_broken_description_is_not_ready(repo, ask):
    edit(tobe(repo) / "change.md", APPROVED, "")
    edit(
        tobe(repo) / "orders" / "jobs" / "settle.md", "../settings.md", "../nothing.md"
    )
    code, text = ask("--gate", "ready")
    assert code == 1
    assert "md/TOBE/orders/jobs/settle.md" in text and "файла нет" in text


def test_ready_sees_what_landing_would_break(repo, ask):
    edit(tobe(repo) / "change.md", APPROVED, "")
    assert ask("--gate", "ready")[0] == 0
    # копии в «как будет» нет, а документ «как есть» ссылается на уходящую проблему
    (tobe(repo) / "orders" / "jobs" / "close-stale.md").unlink()
    code, text = ask("--gate", "ready")
    assert code == 1
    assert "после переноса без цели: md/ASIS/orders/jobs/close-stale.md:8" in text
    assert "ссылка ../problems/no-retry.md — документ уходит" in text


def test_broken_after_names_untouched_documents(repo):
    root = repo / "architecture"
    assert where.broken_after(mapdoc.load(root)) == []
    # в новом виде таблицы якоря колонки нет, а срез доставки, которого изменение не трогает, на него ссылается
    edit(tobe(repo) / "orders" / "storage" / "orders.md", "{#status}", "{#state}")
    found = where.broken_after(mapdoc.load(root))
    assert (
        "md/ASIS/delivery/processes/order-delivery.md:8 · ссылка"
        " ../../orders/storage/orders.md#status — якоря нет"
    ) in found
    assert any(x.startswith("md/TOBE/orders/jobs/settle.md:11") for x in found)
    # ссылка «как есть», сломанная и до изменения, — не дело переноса
    edit(tobe(repo) / "orders" / "storage" / "orders.md", "{#state}", "{#status}")
    append(root / "md" / "ASIS" / "stock" / "service.md", "\n[нет](nothing.md)\n")
    model = mapdoc.load(root)
    assert [ln.raw for ln in mapdoc.links(model) if ln.problem] == ["nothing.md"]
    assert where.broken_after(model) == []


def test_bad_approved_line_keeps_gate_closed(repo, ask):
    edit(tobe(repo) / "change.md", APPROVED, "Описание утверждено: да\n")
    code, text = ask("--gate", "approved")
    assert code == 1 and "<дата> · <коммит>" in text


# ─── блоки и волны ─────────────────────────────────────────────────────────────────────────────────


def test_blocks_of_one_wave_go_together(repo, ask):
    blocks = tobe(repo) / "blocks"
    for n, after in ((3, "[b1](b1.md)"), (4, "[b2](b2.md) · [b3](b3.md)")):
        text = BLOCK.format(n=n, after=after)
        (blocks / f"b{n}.md").write_text(text, encoding="utf-8", newline="\n")
    code, text = ask()
    assert "Блоки: сделано 1 из 4" in text
    assert "Следующий: b2" in text
    assert "Можно делать одновременно: b2, b3" in text
    assert "b4 · волна 3 · ждёт · после b2, b3" in text
    assert "Ждут своих «После:»: b4" in text
    assert "Дальше: /dev-block b2, b3" in text
    code, text = ask("--gate", "blocks-done")
    assert code == 1 and text.strip().endswith("не сделаны: b2, b3, b4")


def test_block_waiting_for_nothing_is_named(repo, ask):
    edit(tobe(repo) / "blocks" / "b2.md", "](b1.md)", "](b9.md)")
    code, text = ask()
    assert "Следующий: нет" in text
    assert "предупреждение: блок b2: «После:» ведёт на блок, которого нет, — b9" in text
    assert "поправить «После:» блоков" in text


def test_blocks_done_gate_opens(repo, ask):
    append(tobe(repo) / "blocks" / "b2.md", DONE)
    assert ask("--gate", "blocks-done") == (
        0,
        "ворота blocks-done: открыты — все блоки сделаны: 2\n",
    )


def test_small_change_that_grew(repo, ask):
    edit(tobe(repo) / "change.md", APPROVED, "Размер: маленькое\n" + APPROVED)
    code, text = ask()
    assert "Размер: маленькое" in text
    assert "а сервисов 2, блоков 2 — больше маленького" in text


# ─── git ───────────────────────────────────────────────────────────────────────────────────────────


def test_no_git_never_calls_git(repo, ask, monkeypatch):
    fake = FakeGit()
    monkeypatch.setattr(where, "git", fake)
    ask()
    for gate in where.GATES:
        ask("--gate", gate)
    assert fake.calls == []


def test_wrong_branch_is_a_warning(repo, ask, monkeypatch):
    monkeypatch.setattr(where, "git", FakeGit("main"))
    code, text = ask(git=True)
    assert (
        "предупреждение: стою на main, а ветка изменения — change/payment-retry" in text
    )
    monkeypatch.setattr(where, "git", FakeGit("change/payment-retry"))
    code, text = ask(git=True)
    assert "предупреждение" not in text


def test_landed_but_not_merged_branch(repo, ask, monkeypatch):
    shutil.rmtree(tobe(repo))
    tobe(repo).mkdir()
    monkeypatch.setattr(where, "git", FakeGit("change/payment-retry", " M a.py\n?? b"))
    code, text = ask(git=True)
    assert text.startswith("Изменения нет")
    assert (
        "Ветка: change/payment-retry — «как будет» пусто: перенос сделан, ветка не слита"
        in text
    )
    assert (
        "Дальше: /dev-deliver — PR и слияние ветки change/payment-retry: python"
        " architecture/tools/devMerge.py check, затем pr и merge" in text
    )
    assert "/dev <задача>" not in text
    code, text = ask("--gate", "start", git=True)
    assert code == 1
    assert "стою на ветке change/payment-retry" in text
    assert "незакоммичено файлов: 2: a.py, b" in text
    monkeypatch.setattr(where, "git", FakeGit("main"))
    code, text = ask("--gate", "start", "--task", "payment-retry", git=True)
    assert code == 0
    assert text == (
        "ворота start: открыты — изменения нет; ветка main; незакоммичено файлов: 0;"
        " задача payment-retry готова к /dev\n"
    )


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def test_runs_as_a_script(repo):
    def call(*args: str) -> subprocess.CompletedProcess:
        command = [sys.executable, str(TOOLS / "where.py"), *args]
        command += ["--root", str(repo / "architecture"), "--no-git"]
        return subprocess.run(command, capture_output=True, text=True, encoding="utf-8")

    res = call()
    assert res.returncode == 0, res.stderr
    assert "Шаг: блоки" in res.stdout
    res = call("--gate", "blocks-done")
    assert res.returncode == 1
    assert res.stdout == "ворота blocks-done: закрыты — не сделаны: b2\n"
    assert call("--gate", "нет-таких").returncode == 2
