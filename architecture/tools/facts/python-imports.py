"""Часть фактов «python-imports»: какие общие пакеты проекта импортирует код сервиса на Python.

Зачем. Раздел «Кто подключает» в документе общего пакета service.md пишется словами (как попадает пакет и что
делать после правки), а кто его на деле импортирует — отсюда: по этому списку раздел сверяют с кодом.

Кто зовёт. Скрипт фактов architecture/tools/extract.py — для сервиса, у которого в поле facts реестра есть
«python-imports». Команд и кодов выхода у части нет: договор части — architecture/tools/facts/__init__.py.

Что читает. Код в папке кода сервиса (без тестов и миграций): import и from … import. Общий пакет проекта —
запись реестра вида package, у которой код есть в репо (записи с code: false пропускаются). Его имя для импорта:
  - папка кода пакета (package, а если его нет — root) сама пакет Python — путь папки от корня репо через точки,
    начиная после последней папки с дефисом: shared/auth — shared.auth, lib/calendar-core/calendar_core —
    calendar_core;
  - в папке кода нет __init__.py — пакеты Python лежат в ней: имя — имя папки с __init__.py
    (shared/money/shared_money — shared_money).
Импорт самого себя не считается. Ничего не пишет.

Раздел .facts.json:
  packages[]   key — ключ пакета в реестре; refs — файлы, где пакет импортируют (до пяти)
"""

from __future__ import annotations

import ast

from facts._base import CODE_EXTS_PY, Ctx, code_files, diff, parse, python_packages

CODE_EXTS = CODE_EXTS_PY


def _import_names(ctx: Ctx) -> dict[str, str]:
    """Имя для импорта → ключ пакета в реестре."""
    names = {}
    for key, info in ctx.registry.items():
        if (
            key == ctx.service
            or not isinstance(info, dict)
            or info.get("kind") != "package"
        ):
            continue
        for _, name in python_packages(ctx.repo, info):
            if name:
                names[name] = key
    return names


def extract(ctx: Ctx) -> dict:
    names = _import_names(ctx)
    found: dict[str, list[str]] = {}
    for p in code_files(ctx.package, CODE_EXTS_PY):
        tree = parse(p)
        if not tree:
            continue
        for n in ast.walk(tree):
            mods = []
            if isinstance(n, ast.Import):
                mods = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                mods = [n.module] + [f"{n.module}.{a.name}" for a in n.names]
            for m in mods:
                for prefix, key in names.items():
                    if m == prefix or m.startswith(prefix + "."):
                        found.setdefault(key, []).append(ctx.ref(p))
    packages = [
        {"key": k, "refs": sorted(set(v))[:5]} for k, v in sorted(found.items())
    ]
    return {"packages": packages}


def compare(old: dict, new: dict) -> list[str]:
    ignore = frozenset({"refs"})
    return diff(old, new, "python-imports", ignore=ignore, ids={"packages": "key"})
