"""Скрипт фактов: вынимает из кода, compose, живой схемы методов, живой базы и тестов то, что о сервисе можно узнать
без человека, — в md/ASIS/<сервис>/.facts.json.

Зачем. Пишущий карту не пишет того, что знает код: обработчик метода, поля запроса и ответа, колонки и типы,
значения настроек, порт, число тестов. Это факты: их вынимает скрипт, сборщик ставит их на страницы, а проверка
«полнота» по ним находит метод, таблицу или настройку без описания и описание без кода. Живая проверка вынимает
факты заново и сравнивает с записанными: так видно, что код ушёл вперёд от описания.

Как устроен. Сам скрипт про технологии не знает. У сервиса в реестре project/services.yaml поле facts — список
частей (по технологии: compose, fastapi-openapi, postgres…). Каждая часть — файл facts/<часть>.py рядом со
скриптом, со своим договором (facts/__init__.py) и своим разделом в .facts.json. Части идут в порядке их
зависимостей (NEEDS): compose — первой, база — после настроек, где её адрес. Как добавить или поправить часть —
FACTS.md рядом.

Кто зовёт и когда. Основная сессия: на новом сервисе и на сдаче изменения после переноса «как будет» (факты —
заново); live.py — живую проверку (--check), она ничего не пишет. Команды — из корня репо:

  python architecture/tools/extract.py orders            факты сервиса orders → md/ASIS/orders/.facts.json
  python architecture/tools/extract.py --all             факты всех сервисов реестра (тесты — только сбор, без прогона)
  python architecture/tools/extract.py orders --tests    и прогнать тесты — по одному сервису, с потолком памяти
  python architecture/tools/extract.py --all --check     живая проверка: вынуть заново, сравнить, ничего не писать;
                                                         последняя строка — «факты: расхождений N»
  --root <папка>  корень карты (папка с project/ и md/); корень репо для путей кода — папка над ним. Без --root —
                  карта репо: ближайшая папка над этим файлом, в которой есть project/settings.yaml

Какие записи реестра берутся. Запись с code: false пропускается: кода в репо нет, вынимать нечего — у --all молча
идём дальше, а вызов по имени такого сервиса — код 2. У записи с facts: [] файла фактов нет: она описана одними
документами. Папка кода сервиса — поле package, а если его нет — root. Папки кода ещё нет (сервис записан в реестр
описанием изменения, код напишет блок работ) — строка «кода ещё нет», расхождением это не считается.

Что читает: project/services.yaml, project/settings.yaml, код сервисов, compose, живые /openapi.json и базы
(только чтение), прежний .facts.json (итог прошлого прогона тестов). Живого источника нет — часть берёт, что
можно, из кода и помечает раздел live: false. Что пишет: md/ASIS/<сервис>/.facts.json — без --check.

Строение файла: наверху service, commit (короткий коммит репо, на котором вынимали; «?» — не репо git),
extracted_at, parts, code (files и lines — файлы и непустые строки кода сервиса без тестов и миграций, exts —
по каким расширениям; только если хоть одна часть знает язык), дальше — раздел на каждую часть под её именем.
Ссылка на код в фактах — «путь от корня репо::имя», как в поле «Код:» документов; где имени нет — путь файла.
Номеров строк в фактах нет: сдвиг строк факты не меняет.

Коды выхода: 0 — готово, расхождений нет; 1 — в --check есть расхождения или часть упала; 2 — неверный вызов:
сервиса нет в реестре, у сервиса code: false, неизвестная часть, нет поля facts, в корне карты нет реестра.

Чего не делает и что нельзя. Не пишет md и html. Факты руками не правятся. Значения секретов в файл не попадают.
Живые системы — только чтение. Тесты --all не прогоняются: прогон — по одному сервису.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from facts._base import Ctx, code_files, code_lines, has_code  # noqa: E402

PARTS_DIR = TOOLS / "facts"


def default_root() -> Path:
    """Корень карты репо: ближайшая папка над этим файлом, в которой есть project/settings.yaml."""
    for folder in TOOLS.parents:
        if (folder / "project" / "settings.yaml").is_file():
            return folder
    return TOOLS.parent


def facts_path(root: Path, service: str) -> Path:
    """Файл фактов сервиса в карте с корнем root."""
    return root / "md" / "ASIS" / service / ".facts.json"


def load_part(name: str):
    """Модуль части по имени из реестра; имя с дефисом — файл с дефисом."""
    path = PARTS_DIR / f"{name}.py"
    if name.startswith("_") or not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(
        f"facts.{name.replace('-', '_')}", path
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ordered(parts: list[str], mods: dict) -> list[str]:
    """Порядок частей: каждая — после тех, что ей нужны (NEEDS) и есть у сервиса; иначе — как в реестре."""
    out: list[str] = []

    def visit(p: str, path: tuple = ()) -> None:
        if p in out or p in path:
            return
        for n in getattr(mods[p], "NEEDS", ()):
            if n in parts:
                visit(n, path + (p,))
        out.append(p)

    for p in parts:
        visit(p)
    return out


def git_commit(repo: Path) -> str:
    command = ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"]
    try:
        r = subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError:
        return "?"
    return r.stdout.strip() or "?"


def extract(
    svc: str,
    info: dict,
    mods: dict,
    settings: dict,
    registry: dict,
    repo: Path,
    previous: dict,
    run_tests: bool,
) -> tuple[dict, list[str]]:
    """Факты одного сервиса и список ошибок частей."""
    parts = ordered(info["facts"], mods)
    ctx = Ctx(
        svc, info, settings, registry, repo, previous=previous, run_tests=run_tests
    )
    facts: dict = {
        "service": svc,
        "commit": git_commit(repo),
        "extracted_at": dt.datetime.now().isoformat(timespec="seconds"),
        "parts": parts,
    }
    exts = tuple(sorted({e for p in parts for e in getattr(mods[p], "CODE_EXTS", ())}))
    if exts and ctx.package.is_dir():
        files = code_files(ctx.package, exts)
        facts["code"] = {
            "files": len(files),
            "lines": code_lines(files),
            "exts": list(exts),
        }
    errors = []
    for p in parts:
        try:
            section = mods[p].extract(ctx)
        except Exception as e:  # noqa: BLE001 — часть упала: сервис без её раздела, но остальные части идут
            section = {"error": f"{type(e).__name__}: {e}"}
        if section.get("error"):
            errors.append(f"{svc}: часть {p} — {section['error']}")
        ctx.facts[p] = section
        facts[p] = section
    return facts, errors


def summary(f: dict) -> str:
    bits = []
    if "code" in f:
        bits.append(f"строк кода {f['code']['lines']}")
    if "fastapi-openapi" in f:
        o = f["fastapi-openapi"]
        note = "" if o.get("live") else f" ({o.get('reason', '')})"
        bits.append(f"методов {o.get('count', 0)}{note}")
    for p in ("pydantic-settings", "vite-env"):
        if p in f:
            bits.append(f"настроек {len(f[p].get('settings', []))}")
    if "postgres" in f:
        db = f["postgres"]
        note = "" if db.get("live") else " (база не прочитана: из моделей в коде)"
        bits.append(f"таблиц {len(db.get('tables', []))}{note}")
    if "python-exports" in f:
        bits.append(f"имён наружу {len(f['python-exports'].get('exports', []))}")
    for p in ("pytest", "vitest"):
        if p in f:
            date = (f[p].get("run") or {}).get("date")
            note = f", прогон {date}" if date else ""
            bits.append(f"тестов {sum(f[p].get('collected', {}).values())}{note}")
    return ", ".join(bits)


def _yaml(path: Path) -> dict:
    data = (
        yaml.safe_load(path.read_text(encoding="utf-8-sig")) if path.is_file() else None
    )
    return data if isinstance(data, dict) else {}


def _previous(path: Path) -> dict | None:
    """Прежние факты сервиса: {} — файла нет; None — файл есть, но не читается."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _compare(previous: dict, facts: dict, mods: dict) -> list[str]:
    """Расхождения прежних фактов со свежими — строками, по частям."""
    diffs = []
    for p in facts["parts"]:
        if p not in previous:
            diffs.append(f"{p}: раздела не было")
        else:
            diffs += mods[p].compare(previous[p], facts[p])
    old_parts = previous.get("parts")
    for p in old_parts if isinstance(old_parts, list) else []:
        if p not in facts["parts"]:
            diffs.append(f"{p}: раздел записан, а части у сервиса в реестре больше нет")
    return diffs


def run(
    root: Path,
    services: list[str] | None,
    *,
    check: bool = False,
    tests: bool = False,
    out: Callable[[str], None] = print,
    err: Callable[[str], None] | None = None,
) -> tuple[int, int]:
    """Вынуть факты сервисов и записать их, а с check — сравнить с записанными, ничего не записывая.

    services — ключи реестра; None — все записи. Строки итога уходят в out, причина отказа с кодом 2 — в err
    (без него — в stderr). Возвращает (код выхода, число проблем): проблема — расхождение, упавшая часть,
    сервис без прежних фактов при сверке."""
    if err is None:

        def err(line: str) -> None:
            print(line, file=sys.stderr)

    root = Path(root).resolve()
    repo = root.parent
    if not (root / "project" / "services.yaml").is_file():
        err(
            f"extract: в корне карты {root} нет project/services.yaml — это не корень карты"
        )
        return 2, 0
    registry = _yaml(root / "project" / "services.yaml")
    settings = _yaml(root / "project" / "settings.yaml")
    every = services is None
    keys = [k for k in registry if has_code(registry[k])] if every else list(services)
    mods: dict = {}
    for k in keys:
        if k not in registry:
            err(f"нет в реестре: {k}")
            return 2, 0
        if not has_code(registry[k]):
            err(f"{k}: кода в этом репо нет (code: false в реестре) — вынимать нечего")
            return 2, 0
        if not isinstance(registry[k].get("facts"), list):
            err(
                f"у {k} в реестре нет поля facts: список частей или [] — ничего не вынимать"
            )
            return 2, 0
        for p in registry[k]["facts"]:
            if p not in mods:
                mods[p] = load_part(p)
            if mods[p] is None:
                err(
                    f"{k}: неизвестная часть фактов «{p}» — нет файла facts/{p}.py рядом с extract.py"
                )
                return 2, 0
    problems = 0
    for k in keys:
        info = registry[k]
        path = facts_path(root, k)
        code_dir = str(info.get("root") or info.get("package") or "")
        if not code_dir or not (repo / code_dir).is_dir():
            # сервис описан в «как будет» и записан в реестр, а код напишет блок работ: это не расхождение
            out(f"{k}: кода ещё нет — папки {code_dir or '?'} нет, вынимать нечего")
            continue
        if not info["facts"]:
            out(f"{k}: фактов нет (facts: []) — описан одними документами")
            continue
        previous = _previous(path)
        facts, errors = extract(
            k, info, mods, settings, registry, repo, previous or {}, tests
        )
        for e in errors:
            out(f"ошибка: {e}")
        problems += len(errors)
        if check:
            if not previous:
                why = "не читаются" if previous is None else "нет"
                out(
                    f"{k}: прежних фактов {why} — сравнивать не с чем: вынь факты без --check"
                )
                problems += 1
                continue
            diffs = _compare(previous, facts, mods)
            out(f"{k}: " + ("совпадает" if not diffs else f"расхождений {len(diffs)}"))
            for d in diffs:
                out(f"  {d}")
            problems += len(diffs)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(facts, ensure_ascii=False, indent=1) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")
        out(f"{k}: {summary(facts)}")
    if check:
        out(f"факты: расхождений {problems}")
    return (1 if problems else 0), problems


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(
        prog="extract.py",
        description="Вынуть факты кода сервисов карты в md/ASIS/<сервис>/.facts.json."
        " Подробности — в шапке файла.",
    )
    ap.add_argument(
        "services", nargs="*", help="ключи сервисов из project/services.yaml"
    )
    ap.add_argument(
        "--all", action="store_true", help="все сервисы реестра, у которых есть код"
    )
    ap.add_argument(
        "--tests",
        action="store_true",
        help="прогнать тесты (только для одного сервиса)",
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="живая проверка: сравнить с записанным, не писать",
    )
    ap.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    a = ap.parse_args(argv)
    if a.all and a.services:
        ap.error("сервис и --all вместе не задаются")
    if not a.all and not a.services:
        ap.error("укажите сервис или --all")
    if a.tests and (a.all or len(a.services) != 1):
        ap.error(
            "--tests — только для одного сервиса: прогон всех разом занимает слишком много памяти"
        )
    root = Path(a.root).resolve() if a.root else default_root()
    code, _ = run(root, None if a.all else a.services, check=a.check, tests=a.tests)
    return code


if __name__ == "__main__":
    sys.exit(main())
