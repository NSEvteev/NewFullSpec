"""Тест настройки нового проекта: чистая копия шаблона настраивается командами набора и проходит свои проверки.

Зачем. Шаблон приходит в новый проект с незаполненными настройками и пустой картой: сервисов нет, первый приходит
первым изменением. Инструменты, написанные на живой карте, легко считают такое состояние невозможным, а kit.py init
правит настоящий файл настроек по его строкам — правка шапки ключа может сломать его молча.

Что проверяет. На временной копии шаблона — настоящие настройки и реестр карты репо, скелет md, файлы, которые
читает kit.py status; без .git:
  путь настройки: kit.py status называет незаполненное (настройки, места <заполнить: …>, владельца) и кончается
    кодом 1; kit.py init записывает ключи name, about, decider, own_names и владельца, не трогая шапки и остальные
    ключи; после него status про настройки и владельца молчит, а когда заполнены и места — «проект настроен»;
    build.py собирает пустую карту с новым именем, check.py — 0 ошибок, where.py --gate start --no-git — открыты;
  пустая карта: build.py, build.py --check, check.py, live.py, extract.py --all --check, where.py и его ворота
    работают без единого сервиса;
  заготовки шаблона: в настройках только ключи, которые читают инструменты, у каждого — шапка; реестр пуст,
    в его шапке названо каждое поле записи; собранные страница и оглавление пустой карты лежат в репо и свежи.
Проект уже настроен (в его настройках не «Новый проект») — тесты пути настройки и заготовок пропускаются: их дело —
чистая копия шаблона. Пустая карта проверяется всегда: с настройками проекта и пустым реестром.

Кто пишет: вместе с правкой kit.py и заготовок project/settings.yaml и project/services.yaml. В репо тесты ничего
не пишут: копия — во временной папке pytest.

Как прогнать (из корня репо):  python -m pytest architecture/tools/tests/test_new_project.py -q
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

TOOLS = Path(__file__).resolve().parent.parent
MAP = TOOLS.parent
REPO = MAP.parent
sys.path.insert(0, str(TOOLS))
import kit  # noqa: E402

SETTINGS = MAP / "project" / "settings.yaml"
REGISTRY = MAP / "project" / "services.yaml"
# ключи настроек, которые читают инструменты, и кто читает
READ_KEYS = {
    "name": "build.py, kit.py",
    "about": "build.py, kit.py",
    "template": "kit.py",
    "decider": "build.py, where.py",
    "providers": "пишущий документ связи — шаблон link.md",
    "process_groups": "build.py",
    "units": "check.py",
    "words": "check.py",
    "qualifiers": "check.py",
    "service_names": "check.py",
    "secret_names": "facts/_base.py",
    "compose": "facts/_base.py",
    "ui": "devShot.py",
    "backlog": "backlog.py",
    "own_names": "kit.py",
}
REGISTRY_FIELDS = ("kind", "root", "code", "facts", "tests")
PART_FIELDS = ("package", "openapi", "compose", "database", "tests_skip")
INIT = (
    ("--name", "Склад: главный"),
    ("--about", "Учёт товара на складе: приход, расход, остатки."),
    ("--decider", "Анна"),
    ("--to", "Анне"),
    ("--owner", "anna"),
    ("--names", "склад,накладн"),
)

fresh = pytest.mark.skipif(
    kit.settings_of(MAP).get("name") != kit.DEFAULT_NAME,
    reason="проект уже настроен: тест — о чистой копии шаблона",
)


def run(tool: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOLS / tool), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def said(done: subprocess.CompletedProcess) -> str:
    return done.stdout + done.stderr


@pytest.fixture
def template(tmp_path: Path) -> Path:
    """Копия шаблона во временной папке: настройки и реестр карты репо, скелет md, файлы, которые читает
    kit.py status. Возвращает корень карты копии; корень её репо — папка над ним."""
    repo = tmp_path / "project"
    root = repo / "architecture"
    (root / "project").mkdir(parents=True)
    shutil.copy(SETTINGS, root / "project" / "settings.yaml")
    registry = REGISTRY.read_text(encoding="utf-8")
    if yaml.safe_load(
        registry
    ):  # у настроенного проекта сервисы есть: карта копии — пустая
        registry = "# сервисов ещё нет\n"
    path = root / "project" / "services.yaml"
    path.write_text(registry, encoding="utf-8", newline="\n")
    (root / "md" / "ASIS").mkdir(parents=True)
    (root / "md" / "TOBE").mkdir()
    (root / "md" / "TOBE" / ".gitkeep").touch()
    for rel in (*kit.FILLED, ".github/CODEOWNERS"):
        if (REPO / rel).is_file():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, repo / rel)
    return root


def comments(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("#")]


# ─── путь настройки: status → init → status → пустая карта ─────────────────────────────────────────


@fresh
def test_template_goes_through_setup(template: Path) -> None:
    repo, root = template.parent, str(template)
    # 1. свежая копия: status называет настройки, незаполненные места и владельца
    done = run("kit.py", "--root", root, "status")
    assert done.returncode == 1, said(done)
    lines = done.stdout.splitlines()
    assert lines[0].startswith("architecture/project/settings.yaml: имя проекта")
    assert any(x.startswith("PROJECT.md:") and "<заполнить" in x for x in lines)
    assert ".github/CODEOWNERS: владелец ещё @OWNER" in done.stdout
    assert lines[-1] == f"осталось заполнить: {len(lines) - 1}"
    for gone in ("title", "statuses", "timezone", "--status"):
        assert gone not in done.stdout, gone

    # 2. init записывает четыре ключа и владельца; шапки и остальные ключи — как были
    settings = template / "project" / "settings.yaml"
    before = settings.read_text(encoding="utf-8")
    done = run("kit.py", "--root", root, "init", *[x for pair in INIT for x in pair])
    assert done.returncode == 0, said(done)
    after = settings.read_text(encoding="utf-8")
    old, got = yaml.safe_load(before), yaml.safe_load(after)
    assert got["name"] == "Склад: главный"
    assert got["about"] == "Учёт товара на складе: приход, расход, остатки."
    assert got["decider"] == {"name": "Анна", "to": "Анне"}
    assert got["own_names"] == ["склад", "накладн"]
    written = ("name", "about", "decider", "own_names")
    assert {k: v for k, v in got.items() if k not in written} == {
        k: v for k, v in old.items() if k not in written
    }
    assert comments(after) == comments(before)
    owners = (repo / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
    assert "@anna" in owners and "@OWNER" not in owners

    # 3. после init status про настройки и владельца молчит; места <заполнить: …> — дело /new-project
    done = run("kit.py", "--root", root, "status")
    assert done.returncode == 1, said(done)
    places = [line.split(":")[0] for line in done.stdout.splitlines()[:-1]]
    assert "architecture/project/settings.yaml" not in places
    assert ".github/CODEOWNERS" not in places and "PROJECT.md" in places
    for rel in kit.FILLED:
        path = repo / rel
        text = path.read_text(encoding="utf-8").replace("<заполнить", "заполнено")
        path.write_text(text, encoding="utf-8", newline="\n")
    done = run("kit.py", "--root", root, "status")
    assert (done.returncode, done.stdout.strip()) == (0, "проект настроен"), said(done)
    done = run("kit.py", "--root", root, "check")
    assert done.returncode == 0 and "находок: 0" in done.stdout, said(done)

    # 4. пустая карта собирается с новым именем и проходит проверки; ворота старта открыты
    done = run("build.py", "--root", root)
    assert done.returncode == 0, said(done)
    index = (template / "md" / "ASIS" / "index.md").read_text(encoding="utf-8")
    assert index.splitlines()[1:4] == [
        "# Склад: главный",
        "",
        "Учёт товара на складе: приход, расход, остатки.",
    ]
    page = (template / "html" / "ASIS" / "index.html").read_text(encoding="utf-8")
    assert "Склад: главный" in page and "В карте пока нет сервисов." in page
    done = run("check.py", "--root", root)
    assert (done.returncode, done.stdout.strip()) == (0, "ошибок: 0"), said(done)
    done = run("where.py", "--root", root, "--gate", "start", "--no-git")
    assert done.returncode == 0 and "ворота start: открыты" in done.stdout, said(done)


@fresh
def test_init_refuses_bad_values_and_keeps_the_file(template: Path) -> None:
    settings = template / "project" / "settings.yaml"
    before = settings.read_bytes()
    good = dict(INIT)
    for flag, value in (
        ("--owner", "не логин!"),
        ("--name", kit.DEFAULT_NAME),
        ("--about", "  "),
    ):
        args = [x for pair in {**good, flag: value}.items() for x in pair]
        done = run("kit.py", "--root", str(template), "init", *args)
        assert done.returncode == 2 and "ошибка:" in done.stderr, said(done)
        assert settings.read_bytes() == before
    # флагов прежнего набора нет
    done = run("kit.py", "--root", str(template), "init", "--title", "Склад")
    assert done.returncode == 2 and settings.read_bytes() == before


# ─── пустая карта ──────────────────────────────────────────────────────────────────────────────────


def test_empty_map_builds_and_passes_every_check(template: Path) -> None:
    root = str(template)
    done = run("build.py", "--root", root)
    assert done.returncode == 0, said(done)
    assert (template / "md" / "ASIS" / "index.md").is_file()
    page = (template / "html" / "ASIS" / "index.html").read_text(encoding="utf-8")
    assert "В карте пока нет сервисов." in page and "0 сервисов" in page
    done = run("build.py", "--root", root, "--check")
    assert done.returncode == 0 and "собранное свежо" in done.stdout, said(done)
    done = run("check.py", "--root", root)
    assert (done.returncode, done.stdout.strip()) == (0, "ошибок: 0"), said(done)
    done = run("extract.py", "--all", "--check", "--root", root)
    assert done.returncode == 0 and "факты: расхождений 0" in done.stdout, said(done)
    done = run("live.py", "--root", root)
    assert done.returncode == 0, said(done)
    assert done.stdout.splitlines()[-1] == "живая проверка: ошибок 0"


def test_where_and_gates_on_empty_map(template: Path) -> None:
    root = str(template)
    done = run("where.py", "--root", root, "--no-git")
    assert done.returncode == 0 and "Изменения нет" in done.stdout, said(done)
    done = run("where.py", "--root", root, "--gate", "start", "--no-git")
    assert done.returncode == 0 and "ворота start: открыты" in done.stdout, said(done)
    # остальные ворота закрыты словами «изменения нет», а не падением
    for gate in ("ready", "approved", "blocks-done"):
        done = run("where.py", "--root", root, "--gate", gate, "--no-git")
        assert done.returncode == 1 and "изменения нет" in done.stdout, said(done)


# ─── заготовки шаблона ─────────────────────────────────────────────────────────────────────────────


@fresh
def test_template_settings_keep_only_keys_that_tools_read() -> None:
    text = SETTINGS.read_text(encoding="utf-8")
    assert set(yaml.safe_load(text)) <= set(READ_KEYS)
    for key in (
        READ_KEYS
    ):  # у каждого ключа — шапка, и у необязательного, которого в значениях нет
        assert re.search(rf"^# ─── {key} ─", text, re.M), key
    # ключей прежнего набора нет ни значением, ни шапкой
    for gone in (
        "title",
        "external",
        "statuses",
        "stores",
        "editor_url",
        "shared_paths",
        "timezone",
        "secret_files",
    ):
        assert not re.search(rf"^(# ─── )?{gone}\b", text, re.M), gone
    head = text.split("# ─── name ─")[0].lower()
    for word in ("обложк", "генератор", "закрыти"):
        assert word not in head, word
    # умолчания: проект не настроен, а карта с ними собирается
    data = yaml.safe_load(text)
    assert data["name"] == kit.DEFAULT_NAME and not data["about"]


@fresh
def test_template_registry_is_empty_and_names_every_field() -> None:
    text = REGISTRY.read_text(encoding="utf-8")
    assert yaml.safe_load(text) is None  # одни комментарии
    for name in (*REGISTRY_FIELDS, *PART_FIELDS):
        assert re.search(rf"^# {name}\s", text, re.M), name
    assert "/dev-describe" in text


@fresh
def test_template_ships_the_built_empty_map() -> None:
    assert (MAP / "md" / "TOBE" / ".gitkeep").is_file()
    index = (MAP / "md" / "ASIS" / "index.md").read_text(encoding="utf-8")
    assert f"# {kit.DEFAULT_NAME}" in index.splitlines()
    assert (MAP / "html" / "ASIS" / "index.html").is_file()
    done = run("build.py", "--check")
    assert done.returncode == 0 and "собранное свежо" in done.stdout, said(done)
    assert kit.KIT_PATHS.count("architecture/templates/") == 1
    assert not any("_shared" in path for path in kit.KIT_PATHS)


@fresh
def test_template_itself_is_not_asked_to_set_up() -> None:
    # сам шаблон узнаётся по origin: его места <заполнить: …> — заготовки для копий, status их не требует
    if not kit.template_itself(MAP, kit.origin_url(REPO)):
        pytest.skip("origin не ведёт на сам шаблон: это копия")
    done = run("kit.py", "status")
    assert done.returncode == 0 and "это сам шаблон" in done.stdout, said(done)
