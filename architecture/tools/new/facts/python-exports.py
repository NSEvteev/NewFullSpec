"""Часть фактов «python-exports»: что общий пакет на Python даёт наружу — имена из __all__ и их подписи.

Зачем. У функции или класса пакета есть документ exports/<имя>.md — договор словами: что делает, аргументы со
смыслом, ошибки. Есть ли имя вообще, его подпись и где оно объявлено — отсюда: проверка находит имя без документа
и документ без имени.

Кто зовёт. Скрипт фактов architecture/tools/extract.py — для пакета, у которого в поле facts реестра есть
«python-exports». Команд и кодов выхода у части нет: договор части — architecture/tools/facts/__init__.py.

Что читает. Пакет Python записи реестра — папку с __init__.py: папку кода (package, а если его нет — root) или,
если в ней самой __init__.py нет, её папки с __init__.py (shared/money/shared_money). В __init__.py — список
__all__; для каждого имени — его объявление в самом __init__.py или в модуле пакета, откуда оно импортировано
(from .модуль import имя или from <пакет>.модуль import имя). Ещё — открытые модули пакета (файлы *.py без «_»
в начале имени) со своим __all__: имена оттуда, которых нет в __all__ пакета, подключают из модуля
(`from shared.auth.correlation_id import CorrelationIdMiddleware`). Ничего не пишет.

Раздел .facts.json:
  all_ref      где объявлен список: «путь::__all__» (пусто — __all__ нет: тогда наружу ничего не объявлено)
  exports[]    name; kind — function, class или value; signature — подпись функции или конструктора класса
               (аргументы с типами и умолчаниями, «-> тип» ответа); ref — объявление: «путь::имя», как в поле
               «Код:» документа (пусто — не нашлось); module — только у имени из __all__ модуля, а не пакета:
               имя модуля, откуда его подключают

Чего не делает. Пакеты на других языках не разбирает (нужна своя часть).
"""

from __future__ import annotations

import ast
from pathlib import Path

from facts._base import Ctx, diff, parse, python_packages


def _signature(
    fn: ast.FunctionDef | ast.AsyncFunctionDef, skip_self: bool = False
) -> str:
    args = fn.args
    if skip_self and args.args and args.args[0].arg in ("self", "cls"):
        args = ast.arguments(
            posonlyargs=args.posonlyargs,
            args=args.args[1:],
            vararg=args.vararg,
            kwonlyargs=args.kwonlyargs,
            kw_defaults=args.kw_defaults,
            kwarg=args.kwarg,
            defaults=args.defaults,
        )
    sig = f"({ast.unparse(args)})"
    return sig + (f" -> {ast.unparse(fn.returns)}" if fn.returns is not None else "")


def _find(tree: ast.Module, name: str) -> ast.AST | None:
    for n in tree.body:
        if (
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.name == name
        ):
            return n
        if isinstance(n, ast.Assign) and any(
            getattr(t, "id", "") == name for t in n.targets
        ):
            return n
        if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == name:
            return n
    return None


def _describe(ctx: Ctx, path: Path, name: str, node: ast.AST) -> dict:
    ref = ctx.ref(path, name)
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return {"kind": "function", "signature": _signature(node), "ref": ref}
    if isinstance(node, ast.ClassDef):
        init = next(
            (
                n
                for n in node.body
                if isinstance(n, ast.FunctionDef) and n.name == "__init__"
            ),
            None,
        )
        signature = _signature(init, skip_self=True) if init else ""
        return {"kind": "class", "signature": signature, "ref": ref}
    return {"kind": "value", "signature": "", "ref": ref}


def _all(tree: ast.Module) -> list[str] | None:
    """Имена из __all__ модуля; None — __all__ нет: модуль наружу ничего не объявил."""
    for n in tree.body:
        tgt = None
        if isinstance(n, ast.Assign):
            tgt = n.targets[0]
        elif isinstance(n, ast.AnnAssign):
            tgt = n.target
        if getattr(tgt, "id", "") == "__all__" and isinstance(
            n.value, (ast.List, ast.Tuple)
        ):
            return [e.value for e in n.value.elts if isinstance(e, ast.Constant)]
    return None


def _package(ctx: Ctx, folder: Path, own: str) -> tuple[str, list[dict]]:
    """Один пакет: (где объявлен __all__, имена наружу)."""
    init = folder / "__init__.py"
    tree = parse(init) if init.is_file() else None
    if not tree:
        return "", []
    listed = _all(tree)
    names = listed or []
    all_ref = ctx.ref(init, "__all__") if listed is not None else ""
    imported: dict[str, str] = {}  # имя → модуль пакета, откуда импортировано
    for n in tree.body:
        if not isinstance(n, ast.ImportFrom) or not n.module:
            continue
        sub = ""
        if n.level == 1:
            sub = n.module
        elif own and n.module.startswith(own + "."):
            sub = n.module[len(own) + 1 :]
        for a in n.names:
            if sub:
                imported[a.asname or a.name] = sub
    exports = []
    for name in names:
        node, path = _find(tree, name), init
        if node is None and name in imported:
            path = folder / (imported[name].replace(".", "/") + ".py")
            sub_tree = parse(path) if path.is_file() else None
            node = _find(sub_tree, name) if sub_tree else None
        found = (
            _describe(ctx, path, name, node)
            if node
            else {"kind": "", "signature": "", "ref": ""}
        )
        exports.append({"name": name, **found})
    for path in sorted(folder.glob("*.py")):
        if path.name.startswith("_"):
            continue
        sub_tree = parse(path)
        for name in (_all(sub_tree) or []) if sub_tree else []:
            node = _find(sub_tree, name)
            if name not in names and node:
                exports.append(
                    {
                        "name": name,
                        **_describe(ctx, path, name, node),
                        "module": path.stem,
                    }
                )
    return all_ref, exports


def extract(ctx: Ctx) -> dict:
    all_ref, exports = "", []
    for folder, own in python_packages(ctx.repo, ctx.info):
        ref, found = _package(ctx, folder, own)
        all_ref = all_ref or ref
        exports += found
    return {"all_ref": all_ref, "exports": exports}


def compare(old: dict, new: dict) -> list[str]:
    return diff(old, new, "python-exports", ids={"exports": "name"})
