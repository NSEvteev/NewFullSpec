"""Набор для новых проектов: что ещё не настроено, настроить, найти чужие имена в общих файлах.

Зачем. Шаблон переезжает в новые проекты: у свежей копии надо заполнить имя, что делает система, решающего
и PROJECT.md, а в общих файлах (скиллы, инструменты, шаблоны документов) не должно оставаться имён одного проекта
и путей одного компьютера, иначе они уедут в следующий. Что общее, а что проектное, — architecture/KIT.md.

Кто зовёт. Скиллы /new-project и /dev, человек. Из корня репо:
  python architecture/tools/kit.py status
      что ещё не заполнено: настройки проекта, места <заполнить: …>, владелец @OWNER. В самом шаблоне — адрес
      origin совпадает с ключом template настроек — «это сам шаблон» и код 0: его заготовки для копий не заполняют
  python architecture/tools/kit.py env
      переменные настройки в .env пусты или не записаны: те, у которых в .env.example над строкой или в ней стоит
      пометка «при настройке»; печатает только имена, значения — никогда. Файл .env — ключ compose.env настроек
  python architecture/tools/kit.py init --name "Склад" --about "Учёт товара на складе: приход, расход, остатки."
                                        --decider "Анна" --to "Анне" --owner anna [--names склад,накладн]
      записать настройки проекта и владельца: name — название системы, about — что она делает, одна-две фразы
      одной строкой, decider и to — кто решает и как обратиться (дательный падеж), owner — логин GitHub,
      names — слова проекта для check
  python architecture/tools/kit.py check
      имена из own_names и абсолютные пути в общих файлах набора
  python architecture/tools/kit.py check --names a,b
      ещё и эти слова
  python architecture/tools/kit.py check --all
      по всему репо, а не только по общим файлам
  python architecture/tools/kit.py --selftest
      самопроверка на временной копии
  … --root <корень карты> перед командой — другая карта: папка с project/; корень репо — папка над ней.
    Без флага — карта репо: папка над папкой инструментов

Общие файлы набора — список KIT_PATHS ниже: тот же, что в таблице «Общее» файла architecture/KIT.md.

Что читает и пишет. status читает project/settings.yaml (ключи name, about, template), адрес origin из git, файлы
из FILLED и .github/CODEOWNERS; env — .env.example в корне репо и файл .env из ключа compose.env; check — ключ
own_names и общие файлы; все трое ничего не пишут. init пишет в project/settings.yaml
строки ключей name, about, decider, own_names — комментарии и остальные ключи не трогает — и логин владельца
в .github/CODEOWNERS; если настройки после записи не читаются как задумано, возвращает файл как был. Сам kit.py
в check не входит: в нём лежат шаблоны поиска. Сторонние файлы скиллов (.claude/skills/<скилл>/upstream/) в check
не входят: они лежат как есть, их текст не правится.

Коды выхода: 0 — настроен или это сам шаблон (status), записано (init), всё заполнено (env), находок нет (check);
1 — есть что заполнить или что убрать; 2 — ошибка вызова: нет ключа compose.env, нет .env.example.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
MAP = TOOLS.parent
TOOL = "python architecture/tools/kit.py"
DEFAULT_NAME = "Новый проект"
BLANK = "<заполнить"
OWNER_MARK = "@OWNER"
# файлы, где проект заполняет места <заполнить: …>
FILLED = ("PROJECT.md", "README.md", "architecture/standards/code.md")
# общие файлы набора, от корня репо; остальное — проектное (KIT.md, «Что общее, а что проектное»)
KIT_PATHS = (
    ".claude/",
    "architecture/CLAUDE.md",
    "architecture/KIT.md",
    "architecture/PROCESS.md",
    "architecture/PROCESS-WHY.md",
    "architecture/STANDARD.md",
    "architecture/templates/",
    "architecture/tools/",
    ".github/.instructions/",
    ".pre-commit-config.yaml",
    "scripts/test_limited.py",
)
NOT_SCANNED = {".claude/settings.local.json", "architecture/tools/kit.py"}
# сторонние файлы скиллов лежат как есть (.claude/skills/<скилл>/upstream/): их текст не правится, имён проекта
# в нём нет, а пути в примерах кода — чужие
VENDOR = re.compile(r"^\.claude/skills/[^/]+/upstream/")
SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".ruff_cache",
    ".pytest_cache",
    ".venv",
    "venv",
    ".playwright-cli",
}
ABS_PATH = re.compile(
    r"[A-Za-z]:[\\/]+(?:Users|Dev|home)[\\/]"
    r"|(?<![\w.~])/(?:home|Users)/[\w.-]+/"
    r"|(?<![\w.])/[a-z]/Dev/",
    re.I,
)
OWNER_RE = re.compile(r"^[\w-]+(/[\w-]+)?$")
# адрес репо на GitHub: https://github.com/<владелец>/<репо>(.git) или git@github.com:<владелец>/<репо>(.git)
REPO_URL = re.compile(r"github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", re.I)
ENV_EXAMPLE = ".env.example"
SETUP_MARK = "при настройке"
ENV_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def settings_of(root: Path) -> dict:
    path = root / "project" / "settings.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def repo_of(url: str | None) -> str | None:
    """«владелец/репо» из адреса GitHub; не GitHub или адреса нет — None."""
    found = REPO_URL.search((url or "").strip())
    return found.group(1).lower() if found else None


def origin_url(repo: Path) -> str | None:
    """Адрес origin репо; нет git или origin — None."""
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def template_itself(root: Path, origin: str | None) -> str | None:
    """Это сам шаблон: origin ведёт на репо из ключа template настроек. Возвращает имя шаблона или None."""
    wanted = str(settings_of(root).get("template") or "").strip().lower()
    return wanted if wanted and repo_of(origin) == wanted else None


def env_missing(root: Path) -> list[str]:
    """Имена переменных настройки (пометка «при настройке» в .env.example), пустых или не записанных в .env.
    Значения не возвращаются. Ошибка вызова — ValueError с причиной."""
    repo = root.parent
    example = repo / ENV_EXAMPLE
    if not example.is_file():
        raise ValueError(f"нет {ENV_EXAMPLE} в корне репо")
    env_rel = ((settings_of(root).get("compose") or {}).get("env") or "").strip()
    if not env_rel:
        raise ValueError("в настройках нет ключа compose.env — где лежит .env")
    wanted, note = [], False
    for line in example.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if text.startswith("#"):
            note = note or SETUP_MARK in text
            continue
        found = ENV_LINE.match(text)
        if found and (note or SETUP_MARK in found.group(2)):
            wanted.append(found.group(1))
        note = False
    env = repo / env_rel
    have: dict[str, str] = {}
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            found = ENV_LINE.match(line.strip())
            if found:
                have[found.group(1)] = found.group(2).split(" #")[0].strip().strip('"')
    return [name for name in wanted if not have.get(name)]


def status(root: Path) -> list[str]:
    """Что ещё не заполнено: строка на находку, пусто — проект настроен."""
    repo, todo = root.parent, []
    settings = settings_of(root)
    named = settings.get("name") not in (None, "", DEFAULT_NAME)
    if not named or not str(settings.get("about") or "").strip():
        todo.append(
            f"{root.name}/project/settings.yaml: имя проекта, что он делает и кто"
            f" решает ещё по умолчанию — {TOOL} init"
        )
    for rel in FILLED:
        p = repo / rel
        if p.is_file():
            lines = p.read_text(encoding="utf-8").splitlines()
            for n, line in enumerate(lines, 1):
                if BLANK in line:
                    todo.append(f"{rel}:{n}: {line.strip()[:110]}")
    owners = repo / ".github" / "CODEOWNERS"
    if owners.is_file() and OWNER_MARK in owners.read_text(encoding="utf-8"):
        todo.append(
            f".github/CODEOWNERS: владелец ещё {OWNER_MARK} — {TOOL} init --owner <логин>"
        )
    return todo


def init(root: Path, a: argparse.Namespace) -> list[str]:
    """Записать настройки проекта. Возвращает ошибки; при ошибке файлы остаются как были."""
    name, about = a.name.strip(), " ".join(a.about.split())
    if not name or name == DEFAULT_NAME:
        return [f"имя «{a.name}»: назови проект — «{DEFAULT_NAME}» стоит в шаблоне"]
    if not about:
        return ["--about пуст: что делает система, одна-две фразы"]
    if not OWNER_RE.match(a.owner.lstrip("@")):
        return [f"логин «{a.owner}»: нужны латиница, цифры, дефис"]
    path = root / "project" / "settings.yaml"
    before = path.read_bytes()
    # в карте строки — только \n (.gitattributes)
    text = before.decode("utf-8").replace("\r\n", "\n")
    names = [x.strip() for x in (a.names or "").split(",") if x.strip()]

    def q(value: object) -> str:
        """Значение в кавычках YAML: у имени могут быть двоеточие и пробел."""
        return json.dumps(value, ensure_ascii=False)

    steps = [
        (r"^name: .*$", f"name: {q(name)}"),
        (r"^about: .*$", f"about: {q(about)}"),
        (
            r"^decider:\n  name: .*\n  to: .*$",
            f"decider:\n  name: {q(a.decider)}\n  to: {q(a.to)}",
        ),
        (r"^own_names: .*$", f"own_names: {q(names)}"),
    ]
    for pattern, new in steps:
        text, n = re.subn(pattern, lambda _, new=new: new, text, count=1, flags=re.M)
        if n != 1:
            key = pattern[1:].split(":")[0]
            return [
                f"settings.yaml: не нашёл строку ключа {key} — она нужна в виде «{key}: …»"
            ]
    path.write_bytes(text.encode("utf-8"))
    got = settings_of(root)
    wanted = (name, about, {"name": a.decider, "to": a.to}, names)
    if tuple(got.get(k) for k in ("name", "about", "decider", "own_names")) != wanted:
        path.write_bytes(before)
        return [
            "settings.yaml: после записи значения не читаются — файл возвращён как был"
        ]
    owners = root.parent / ".github" / "CODEOWNERS"
    if owners.is_file():
        data = owners.read_bytes().decode("utf-8")
        data = data.replace(OWNER_MARK, "@" + a.owner.lstrip("@"))
        owners.write_bytes(data.encode("utf-8"))
    return []


def in_kit(rel: str) -> bool:
    return any(rel == p or (p.endswith("/") and rel.startswith(p)) for p in KIT_PATHS)


def walk(repo: Path) -> Iterator[Path]:
    for folder, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            yield Path(folder) / name


def name_pattern(name: str) -> re.Pattern:
    """Числа и имена короче 4 знаков — словом целиком, остальное — подстрокой; регистр не важен."""
    word = name.isdigit() or len(name) < 4
    return re.compile(
        rf"(?<!\w){re.escape(name)}(?!\w)" if word else re.escape(name), re.I
    )


def check(root: Path, extra: list[str], everything: bool) -> list[str]:
    """Находки: имена проекта и абсолютные пути. Настройки проекта с самими именами в поиск не входят."""
    repo = root.parent
    own = settings_of(root).get("own_names") or []
    names = sorted({str(x) for x in own} | set(extra))
    patterns = [(n, name_pattern(n)) for n in names]
    found = []
    for p in walk(repo):
        rel = p.relative_to(repo).as_posix()
        if rel in NOT_SCANNED or VENDOR.match(rel):
            continue
        if rel == f"{root.name}/project/settings.yaml":
            continue
        if not (everything or in_kit(rel)):
            continue
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(lines, 1):
            hits = [name for name, pat in patterns if pat.search(line)]
            if ABS_PATH.search(line):
                hits.append("абсолютный путь")
            for hit in hits:
                found.append(f"{rel}:{n}: «{hit}» — {line.strip()[:110]}")
    return found


def selftest() -> int:
    bad: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        root = repo / "architecture"
        (root / "project").mkdir(parents=True)
        (root / "tools").mkdir()
        (root / "templates").mkdir()
        (repo / ".github").mkdir()
        (repo / ".claude").mkdir()
        settings = (
            f'# Шаблон: name: x\nname: {DEFAULT_NAME}\nabout: ""\n'
            "decider:\n  name: владелец\n  to: владельцу\n"
            "units: [штуки]\nown_names: []\n"
        )
        path = root / "project" / "settings.yaml"
        path.write_text(settings, encoding="utf-8")
        (repo / "PROJECT.md").write_text("# П\n<заполнить: что>\n", encoding="utf-8")
        (repo / ".github" / "CODEOWNERS").write_text("* @OWNER\n", encoding="utf-8")
        first = status(root)
        if len(first) != 3 or "settings.yaml" not in first[0]:
            bad.append(f"status на свежей копии: {first}")

        args = argparse.Namespace(
            name="Склад: главный",
            about="Учёт товара:\n приход и расход.",
            decider="Анна",
            to="Анне",
            owner="anna",
            names="склад, 8010",
        )
        errors = init(root, args)
        got = settings_of(root)
        if errors or got["name"] != "Склад: главный":
            bad.append(f"init: {errors} {got}")
        if got["about"] != "Учёт товара: приход и расход.":
            bad.append(f"init, about одной строкой: {got['about']!r}")
        if got["decider"] != {"name": "Анна", "to": "Анне"}:
            bad.append(f"init, решающий: {got}")
        if got["own_names"] != ["склад", "8010"] or got["units"] != ["штуки"]:
            bad.append(f"init, свои имена и чужой ключ: {got}")
        owners = (repo / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
        if "@anna" not in owners:
            bad.append("init: владелец не записан")
        if "# Шаблон: name: x" not in path.read_text(encoding="utf-8"):
            bad.append("init тронул комментарий")
        kept = path.read_bytes()
        for field, value in (
            ("owner", "не логин!"),
            ("name", DEFAULT_NAME),
            ("about", " "),
        ):
            wrong = argparse.Namespace(**{**vars(args), field: value})
            if not init(root, wrong) or path.read_bytes() != kept:
                bad.append(f"плохое значение --{field} не поймано или файл изменён")
        path.write_text(settings.replace("own_names: []\n", ""), encoding="utf-8")
        if not init(root, args) or DEFAULT_NAME not in path.read_text(encoding="utf-8"):
            bad.append("настройки без строки own_names: нужен отказ без записи")
        path.write_bytes(kept)
        left = status(root)
        if len(left) != 1 or "PROJECT.md:2" not in left[0]:
            bad.append(f"status после init: {left}")
        (repo / "PROJECT.md").write_text("# П\nготово\n", encoding="utf-8")
        if status(root):
            bad.append("настроенный проект не признан настроенным")

        (repo / ".claude" / "a.md").write_text("чисто\n", encoding="utf-8")
        if check(root, [], False):
            bad.append(f"чистые файлы: {check(root, [], False)}")
        dirty = (
            "про СКЛАДЫ\nпорт 8010\nпорт 180102\nE:\\Dev\\x\nC:/Users/x/y\n"
            "C:/Program Files/Git/orders\n/e/Dev/x\n~/.claude\n"
        )
        (repo / ".claude" / "a.md").write_text(dirty, encoding="utf-8")
        got_found = "\n".join(check(root, [], False))
        counts = [got_found.count(x) for x in ("«склад»", "«8010»", "абсолютный путь")]
        if counts != [1, 1, 3]:
            bad.append(f"порча не поймана:\n{got_found}")
        vendor = repo / ".claude" / "skills" / "x" / "upstream"
        vendor.mkdir(parents=True)
        (vendor / "data.csv").write_text("C:/Users/x/y\nсклад\n", encoding="utf-8")
        if "upstream/data.csv" in "\n".join(check(root, [], False)):
            bad.append("сторонний файл скилла в upstream/ проверен, а не пропущен")
        # шаблоны документов — общие файлы набора; md карты и код — проектное
        (root / "templates" / "t.md").write_text("склад\n", encoding="utf-8")
        (root / "md").mkdir()
        (root / "md" / "d.md").write_text("склад\n", encoding="utf-8")
        (repo / "src").mkdir()
        (repo / "src" / "b.py").write_text("склад\n", encoding="utf-8")
        kit_only = "\n".join(check(root, [], False))
        whole = "\n".join(check(root, [], True))
        if "architecture/templates/t.md" not in kit_only:
            bad.append("шаблон документа — общий файл: без --all должен смотреться")
        for rel in ("src/b.py", "architecture/md/d.md"):
            if rel in kit_only or rel not in whole:
                bad.append(
                    f"проектный файл {rel}: без --all не смотрится, с --all смотрится"
                )
        # сам шаблон: origin ведёт на ключ template; копия и репо без origin — нет
        path.write_text(settings + "template: Anna/Sklad-Template\n", encoding="utf-8")
        for origin, want in (
            ("https://github.com/anna/sklad-template.git", True),
            ("git@github.com:ANNA/Sklad-Template.git", True),
            ("https://github.com/anna/sklad-template", True),
            ("https://github.com/anna/sklad.git", False),
            ("https://gitlab.com/anna/sklad-template.git", False),
            (None, False),
        ):
            if bool(template_itself(root, origin)) != want:
                bad.append(f"сам шаблон по origin {origin!r}: ждали {want}")
        # переменные настройки: пометка над строкой или в ней; значения не печатаются
        path.write_text(settings + "compose:\n  env: docker/.env\n", encoding="utf-8")
        (repo / ENV_EXAMPLE).write_text(
            "# порт\nPORT=8000\n# при настройке: ключ бота\nBOT_TOKEN=\n"
            "ADMIN_ID=  # при настройке\nOTHER=x\n",
            encoding="utf-8",
        )
        if env_missing(root) != ["BOT_TOKEN", "ADMIN_ID"]:
            bad.append(f"env без .env: {env_missing(root)}")
        (repo / "docker").mkdir()
        (repo / "docker" / ".env").write_text(
            "BOT_TOKEN=секрет-123\nADMIN_ID=\n", encoding="utf-8"
        )
        if env_missing(root) != ["ADMIN_ID"]:
            bad.append(f"env с одной пустой: {env_missing(root)}")
        path.write_text(settings, encoding="utf-8")
        try:
            env_missing(root)
            bad.append("env без ключа compose.env: нужен отказ")
        except ValueError:
            pass
    for x in bad:
        print(f"ошибка самопроверки: {x}")
    if bad:
        return 1
    print("Самопроверка: всё сходится.")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(
        prog="kit.py", description="Набор для новых проектов (шапка файла — подробно)."
    )
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--root", default=str(MAP), help="корень карты")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("status")
    sub.add_parser("env")
    p_init = sub.add_parser("init")
    for flag in ("--name", "--about", "--decider", "--to", "--owner"):
        p_init.add_argument(flag, required=True)
    p_init.add_argument("--names")
    p_check = sub.add_parser("check")
    p_check.add_argument("--names", default="")
    p_check.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    root = Path(a.root).resolve()
    if a.cmd == "status":
        itself = template_itself(root, origin_url(root.parent))
        if itself:
            print(
                f"это сам шаблон {itself}: места <заполнить: …> — заготовки для копий, их не заполняют;"
                " /new-project — только в копии"
            )
            return 0
        todo = status(root)
        for line in todo:
            print(line)
        print(f"осталось заполнить: {len(todo)}" if todo else "проект настроен")
        return 1 if todo else 0
    if a.cmd == "init":
        errors = init(root, a)
        for line in errors:
            print(f"ошибка: {line}", file=sys.stderr)
        if errors:
            return 2
        print(
            f"записано: {root.name}/project/settings.yaml, .github/CODEOWNERS;"
            f" дальше — {TOOL} status"
        )
        return 0
    if a.cmd == "env":
        try:
            empty = env_missing(root)
        except ValueError as err:
            print(f"ошибка: {err}", file=sys.stderr)
            return 2
        env_rel = ((settings_of(root).get("compose") or {}).get("env") or "").strip()
        if not (root.parent / env_rel).is_file():
            print(f"нет файла {env_rel}: скопировать в него {ENV_EXAMPLE} из корня репо")
        for name in empty:
            print(f"пусто: {name}")
        print(
            f"переменных настройки не заполнено: {len(empty)}"
            if empty
            else "переменные настройки заполнены"
        )
        return 1 if empty else 0
    if a.cmd == "check":
        extra = [x.strip() for x in a.names.split(",") if x.strip()]
        found = check(root, extra, a.all)
        for line in found:
            print(line)
        print(f"находок: {len(found)}")
        return 1 if found else 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
