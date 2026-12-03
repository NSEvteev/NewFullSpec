"""Имя в файле кода → его строки, текст и контрольная сумма.

Зачем. Документ карты ссылается на код полем «Код:» — `путь::имя`, а не `путь:строка`: сдвиг строк такую ссылку
не ломает. Проверке карты нужно знать о ссылке две вещи: есть ли это имя в файле и изменился ли его текст с того
дня, когда документ сверяли с кодом. Этот модуль находит имя в файле и считает контрольную сумму его текста.

Кто зовёт. check.py — как библиотеку: find(<файл>, <имя>) и names(<файл>). Человек или сессия — командой, чтобы
посмотреть, что стоит за ссылкой:

  python architecture/tools/new/symbols.py src/orders/orders/service.py::create_order
      строки начала и конца функции и сумма её текста
  python architecture/tools/new/symbols.py src/web/src/pages/OrdersPage.tsx::OrdersPage.submit
      вложенная функция компонента
  python architecture/tools/new/symbols.py src/orders/orders/db.py
      файл целиком
  python architecture/tools/new/symbols.py --root <корень карты> <путь::имя>
      путь считается от корня репо — папки над корнем карты; без --root — от репо, в котором лежит этот файл

Что находит.
  Python (.py, .pyi) — разбором ast: функция, класс, метод `Класс.метод`, вложенная функция `внешняя.внутренняя`,
    постоянная и любая переменная верхнего уровня, поле класса `Класс.ПОЛЕ`. Объявление внутри if, try, with, for
    считается стоящим в том же теле. Переменные внутри функции именами не считаются. У функции с декораторами
    текст начинается с первого декоратора.
  TypeScript и JavaScript (.ts, .tsx, .mts, .cts, .js, .jsx, .mjs, .cjs) — своим разбором, без сторонних
    библиотек: функция, стрелочная функция и любое значение в const, let и var, класс и его методы и поля
    `Класс.метод`, interface, enum, type, вложенные функции `OrdersPage.submit`. Первая часть имени ищется на
    верхнем уровне файла, каждая следующая — внутри найденного, на любой глубине, ближайшая к его началу.
  Файл с другим расширением — целиком: имя в нём искать нечем, сумма считается по всему файлу.
  Имя не задано — файл целиком.
Одно имя объявлено несколько раз — берётся первое объявление.

Как добавить язык. Написать две функции: find(<текст файла>, <части имени>) → (первая строка, последняя строка)
или None и names(<текст файла>) → список имён файла; записать их в LANGS под расширениями языка. Тест — в
tests/test_symbols.py: файл на этом языке и имена, которые в нём обязаны найтись. Подробно — FACTS.md.

Чего не делает. Разбор TypeScript приблизительный: он закрывает строки, комментарии и шаблонные строки, считает
скобки и узнаёт объявления по ключевым словам. Ошибётся он на кавычке или скобке без пары в тексте JSX и на
регулярном выражении со скобкой после знака, которого нет в списке _TS_REGEX_AFTER: тогда имя не найдётся или
его текст оборвётся раньше. Код не запускает и не импортирует. Ничего не пишет.

Сумма — первые 16 знаков sha256 текста: переводы строк приведены к одному виду, пробелы в конце строк и пустые
строки по краям убраны. Перенос функции в другое место файла сумму не меняет, правка любой её строки — меняет.

Коды выхода команды: 0 — найдено; 1 — файла или имени нет; 2 — неверный вызов.
"""

from __future__ import annotations

import argparse
import ast
import bisect
import difflib
import functools
import hashlib
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Symbol:
    """Найденное имя: где стоит и что в нём написано."""

    name: str  # как спросили: «create_order», «OrdersPage.submit»; "" — файл целиком
    start: int  # первая строка, с единицы
    end: int  # последняя строка, включительно
    text: str  # строки с первой по последнюю
    sum: str  # контрольная сумма текста
    whole: bool  # True — взят файл целиком: имя не задано или язык файла неизвестен


@dataclass(frozen=True)
class Lang:
    """Разбор одного языка: две функции над текстом файла."""

    # части имени («OrdersPage», «submit») → (первая строка, последняя строка); None — имени нет
    find: Callable[[str, list[str]], tuple[int, int] | None]
    # все имена файла, вложенные — через точку: для подсказки «похожее имя»
    names: Callable[[str], list[str]]


def checksum(text: str) -> str:
    """Контрольная сумма текста: без пробелов в конце строк и пустых строк по краям."""
    plain = text.replace("\r\n", "\n").replace("\r", "\n")
    body = "\n".join(line.rstrip() for line in plain.split("\n")).strip("\n")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def read(path: Path) -> str | None:
    """Текст файла кода с переводами строк одного вида; None — файла нет или он не читается."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    text = raw.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


# ─── Python ────────────────────────────────────────────────────────────────────────────────────────

_PY_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
_PY_DEFS = (*_PY_FUNCS, ast.ClassDef)


@functools.lru_cache(maxsize=64)
def _py_tree(text: str) -> ast.Module | None:
    """Разобранный файл; на один файл ведёт много ссылок, поэтому разбор запоминается."""
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return None


def _py_statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Операторы тела и составных операторов в нём (if, try, with, for…), но не тел вложенных функций
    и классов: у тех свои имена."""
    for stmt in body:
        yield stmt
        if isinstance(stmt, _PY_DEFS):
            continue
        for name in ("body", "orelse", "finalbody"):
            inner = getattr(stmt, name, None)
            if isinstance(inner, list):
                yield from _py_statements(inner)
        for handler in getattr(stmt, "handlers", None) or []:
            yield from _py_statements(handler.body)
        for case in getattr(stmt, "cases", None) or []:
            yield from _py_statements(case.body)


def _py_declared(stmt: ast.stmt, values: bool) -> list[str]:
    """Имена, которые объявляет оператор; values — считать ли присваивания (в теле функции — нет)."""
    if isinstance(stmt, _PY_DEFS):
        return [stmt.name]
    if not values:
        return []
    if isinstance(stmt, ast.Assign):
        targets = stmt.targets
    elif isinstance(stmt, ast.AnnAssign):
        targets = [stmt.target]
    elif isinstance(stmt, getattr(ast, "TypeAlias", ())):
        targets = [stmt.name]
    else:
        return []
    out: list[str] = []
    for target in targets:
        items = target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target]
        out += [item.id for item in items if isinstance(item, ast.Name)]
    return out


def _py_find(text: str, parts: list[str]) -> tuple[int, int] | None:
    tree = _py_tree(text)
    if tree is None:
        return None
    scope: ast.AST = tree
    for part in parts:
        values = not isinstance(scope, _PY_FUNCS)
        body = getattr(scope, "body", None)
        found = None
        for stmt in _py_statements(body if isinstance(body, list) else []):
            if part in _py_declared(stmt, values):
                found = stmt
                break
        if found is None:
            return None
        scope = found
    decorators = getattr(scope, "decorator_list", [])
    first = min([scope.lineno, *(d.lineno for d in decorators)])
    return first, scope.end_lineno or scope.lineno


def _py_names(text: str) -> list[str]:
    tree = _py_tree(text)
    out: list[str] = []

    def walk(scope: ast.AST, prefix: str) -> None:
        values = not isinstance(scope, _PY_FUNCS)
        for stmt in _py_statements(scope.body):
            out.extend(prefix + name for name in _py_declared(stmt, values))
            if isinstance(stmt, _PY_DEFS):
                walk(stmt, f"{prefix}{stmt.name}.")

    if tree is not None:
        walk(tree, "")
    return out


# ─── TypeScript и JavaScript ───────────────────────────────────────────────────────────────────────
# Разбор в три шага: закрыть пробелами всё, что не код (строки, шаблонные строки, комментарии, регулярные
# выражения), — после этого скобки в тексте только настоящие; найти объявления по ключевым словам; у каждого
# объявления найти конец — парную скобку тела или конец оператора.

_ID = r"[A-Za-z_$][\w$]*"
# После этих знаков и слов «/» начинает регулярное выражение, а не деление.
_TS_REGEX_AFTER = "(,=:[!&|?{;"
_TS_REGEX_WORDS = frozenset(
    "return typeof case do else in of void throw new delete await yield".split()
)
# Перед «{» стоит такой знак — это тип-объект в подписи, а не тело функции или класса.
_TS_TYPE_BEFORE = ":|&<,([="
# Строка кончилась таким знаком или следующая с такого началась — оператор продолжается.
_TS_CONT_TAIL = "=,+-*?:|&."
_TS_CONT_HEAD = ".?:+-*/%|&,=)]}^"
_TS_STARTS = re.compile(
    r"(?:export|import|function|class|const|let|var|interface|type|enum|declare|namespace|abstract|async)\b"
)
_TS_HEAD = re.compile(
    r"(?<![\w$.])(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:(?P<fn>function)\s*\*?\s*(?P<fn_name>" + _ID + r")"
    r"|(?:const\s+)?(?P<block>class|interface|enum|namespace)\s+(?P<block_name>"
    + _ID
    + r")"
    r"|(?P<alias>type)\s+(?P<alias_name>" + _ID + r")(?=\s*(?:<[^=;{}]*>)?\s*=[^=>])"
    r"|(?P<var>const|let|var)\s+(?P<var_name>" + _ID + r"))"
)
_TS_MEMBER = re.compile(
    r"^[ \t]*(?:(?:public|private|protected|static|readonly|override|abstract|async|declare|accessor|get|set)"
    r"\s+)*[*#]?(?P<name>" + _ID + r")[ \t]*(?P<next><|\(|[?!]?:|=(?![=>])|;|$)",
    re.M,
)


@dataclass(frozen=True)
class _Decl:
    name: str
    start: int  # где начинается объявление: позиция в тексте
    inside: int  # откуда начинается его содержимое: вложенные имена ищутся дальше этой позиции
    end: int  # последний знак объявления
    depth: int  # глубина фигурных скобок, на которой оно стоит


def _ts_quote_end(src: str, i: int) -> int:
    """Позиция закрывающей кавычки строки, открытой в i; -1 — на этой строке пары нет."""
    quote, j = src[i], i + 1
    while j < len(src):
        ch = src[j]
        if ch == "\\":
            j += 2
            continue
        if ch == quote:
            return j
        if ch == "\n":
            return -1
        j += 1
    return -1


def _ts_regex_end(src: str, i: int) -> int:
    """Позиция закрывающего «/» регулярного выражения, открытого в i; -1 — на этой строке его нет."""
    j, in_class = i + 1, False
    while j < len(src):
        ch = src[j]
        if ch == "\n":
            return -1
        if ch == "\\":
            j += 2
            continue
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            return j
        j += 1
    return -1


def _ts_regex_here(out: list[str], i: int) -> bool:
    """Начинает ли «/» в позиции i регулярное выражение: по последнему знаку кода перед ним."""
    j = i - 1
    while j >= 0 and out[j] in " \t\n":
        j -= 1
    if j < 0 or out[j] in _TS_REGEX_AFTER:
        return True
    if not (out[j].isalnum() or out[j] in "_$"):
        return False
    k = j
    while k >= 0 and (out[k].isalnum() or out[k] in "_$"):
        k -= 1
    return "".join(out[k + 1 : j + 1]) in _TS_REGEX_WORDS


def _ts_mask(src: str) -> str:
    """Тот же текст той же длины, где всё, что не код, закрыто пробелами: содержимое строк и регулярных
    выражений, шаблонные строки, комментарии. Переводы строк и сами кавычки остаются на месте. Кавычка без
    пары на своей строке — апостроф в тексте JSX: закрывается одна она."""
    out = list(src)
    n = len(src)

    def blank(a: int, b: int) -> None:
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    i, depth = 0, 0
    opened: list[int] = []  # глубины скобок, на которых открыты подстановки ${…}
    in_template = False
    while i < n:
        ch = src[i]
        if in_template:
            if ch == "\\":
                blank(i, i + 2)
                i += 2
            elif ch == "`":
                in_template = False
                i += 1
            elif src.startswith("${", i):
                blank(i, i + 2)
                opened.append(depth)
                in_template = False
                i += 2
            else:
                blank(i, i + 1)
                i += 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
            continue
        if ch == "`":
            in_template = True
        elif ch in "'\"":
            j = _ts_quote_end(src, i)
            if j < 0:
                out[i] = " "
            else:
                blank(i + 1, j)
                i = j
        elif ch == "/" and _ts_regex_here(out, i):
            j = _ts_regex_end(src, i)
            if j > 0:
                blank(i + 1, j)
                i = j
        elif ch == "{":
            depth += 1
        elif ch == "}":
            if opened and opened[-1] == depth:
                opened.pop()
                out[i] = " "
                in_template = True
            else:
                depth -= 1
        i += 1
    return "".join(out)


def _ts_depths(masked: str) -> tuple[list[int], list[int]]:
    """Глубина перед каждым знаком: фигурных скобок и круглых с квадратными."""
    braces, rounds = [], []
    b = r = 0
    for ch in masked:
        braces.append(b)
        rounds.append(r)
        if ch == "{":
            b += 1
        elif ch == "}":
            b -= 1
        elif ch in "([":
            r += 1
        elif ch in ")]":
            r -= 1
    return braces, rounds


def _ts_close(masked: str, i: int) -> int:
    """Позиция скобки, парной к открывающей в i."""
    depth = 0
    for j in range(i, len(masked)):
        ch = masked[j]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return j
    return len(masked) - 1


def _ts_prev(masked: str, i: int) -> int:
    """Позиция последнего знака кода перед i; -1 — такого нет."""
    j = i - 1
    while j >= 0 and masked[j] in " \t\n":
        j -= 1
    return j


def _ts_body(masked: str, i: int) -> tuple[int, int]:
    """Тело функции или класса, чья подпись продолжается с i: (позиция «{», позиция парной «}»).
    Тела нет (подпись без тела, объявление declare) — (-1, позиция конца подписи). «{» внутри угловых
    скобок и после знака типа — тип-объект в подписи, а не тело."""
    n = len(masked)
    angle = 0  # глубина угловых скобок: Repo<T extends { id: string }>
    while i < n:
        ch = masked[i]
        if ch == ";":
            return -1, i
        if ch in "([":
            i = _ts_close(masked, i) + 1
            continue
        if ch == "<":
            angle += 1
        elif ch == ">" and masked[i - 1] != "=":
            angle = max(angle - 1, 0)
        if ch == "{":
            j = _ts_prev(masked, i)
            arrow = j > 0 and masked[j] == ">" and masked[j - 1] == "="
            if angle or (j >= 0 and (masked[j] in _TS_TYPE_BEFORE or arrow)):
                i = _ts_close(masked, i) + 1
                continue
            return i, _ts_close(masked, i)
        if ch in ")]}":
            return -1, i - 1
        if ch == "\n":
            j = i + 1
            while j < n and masked[j] in " \t\n":
                j += 1
            if _TS_STARTS.match(masked, j):
                return -1, i - 1
        i += 1
    return -1, n - 1


def _ts_statement_end(masked: str, i: int, indent: int) -> int:
    """Позиция последнего знака оператора, который продолжается с i. Оператор кончается на «;» вне скобок,
    на скобке, которая закрывает его окружение, или в конце строки вне скобок — когда строка не оборвана на
    знаке продолжения, а следующая непустая строка не глубже отступа indent и не начинается с такого знака."""
    n = len(masked)
    depth, last = 0, i - 1
    while i < n:
        ch = masked[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return last
            depth -= 1
        elif ch == ";" and depth == 0:
            return i
        elif ch == "\n" and depth == 0:
            j = i + 1
            while j < n and masked[j] in " \t\n":
                j += 1
            if j >= n:
                return last
            tail = masked[last] if last >= 0 else ""
            arrow = tail == ">" and last > 0 and masked[last - 1] == "="
            deeper = j - (masked.rfind("\n", 0, j) + 1) > indent
            if not (
                tail in _TS_CONT_TAIL or arrow or deeper or masked[j] in _TS_CONT_HEAD
            ):
                return last
        if ch not in " \t\n":
            last = i
        i += 1
    return last


def _ts_equals(masked: str, i: int) -> int:
    """Позиция «=» объявления переменной, чьё имя кончилось в i; -1 — значения у объявления нет."""
    n = len(masked)
    while i < n and masked[i] in " \t":
        i += 1
    if masked[i : i + 1] == "!":
        i += 1
    if masked[i : i + 1] == "=":
        return i if masked[i + 1 : i + 2] not in ("=", ">") else -1
    if masked[i : i + 1] != ":":
        return -1
    depth = 0
    i += 1
    while i < n:
        ch = masked[i]
        if ch in "([{<":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return -1
            depth -= 1
        elif ch == ">":
            if masked[i - 1] != "=":
                depth = max(depth - 1, 0)
        elif ch == "=" and depth == 0 and masked[i + 1 : i + 2] != ">":
            return i
        elif ch in ";\n" and depth == 0:
            return -1
        i += 1
    return -1


def _ts_indent(masked: str, i: int) -> int:
    """Отступ строки, в которой стоит позиция i."""
    line = masked[masked.rfind("\n", 0, i) + 1 : i]
    return len(line) - len(line.lstrip(" \t")) if line.strip() else len(line)


def _ts_decls(masked: str) -> list[_Decl]:
    """Объявления файла по порядку: функции, классы с методами и полями, interface, enum, type,
    const, let и var со значением."""
    braces, rounds = _ts_depths(masked)
    out: list[_Decl] = []
    for found in _TS_HEAD.finditer(masked):
        start, depth = found.start(), braces[found.start()]
        indent = _ts_indent(masked, start)
        if found["fn"]:
            params = masked.find("(", found.end())
            if params < 0:
                continue
            _, end = _ts_body(masked, _ts_close(masked, params) + 1)
            out.append(_Decl(found["fn_name"], start, found.end(), end, depth))
        elif found["block"]:
            opened, end = _ts_body(masked, found.end())
            out.append(_Decl(found["block_name"], start, found.end(), end, depth))
            if found["block"] == "class" and opened >= 0:
                out += _ts_members(masked, opened, end, braces, rounds)
        elif found["alias"]:
            end = _ts_statement_end(masked, found.end(), indent)
            out.append(_Decl(found["alias_name"], start, found.end(), end, depth))
        else:
            equals = _ts_equals(masked, found.end())
            if equals < 0:
                continue
            end = _ts_statement_end(masked, equals + 1, indent)
            out.append(_Decl(found["var_name"], start, found.end(), end, depth))
    return sorted(out, key=lambda decl: decl.start)


def _ts_members(
    masked: str, opened: int, closed: int, braces: list[int], rounds: list[int]
) -> list[_Decl]:
    """Методы и поля класса, чьё тело стоит между скобками opened и closed."""
    out: list[_Decl] = []
    inner = braces[opened] + 1
    for found in _TS_MEMBER.finditer(masked, opened + 1, closed):
        at = found.start("name")
        if braces[at] != inner or rounds[at] != rounds[opened]:
            continue
        start = found.end() - len(found.group(0).lstrip(" \t"))
        if found["next"] in ("(", "<"):
            params = masked.find("(", found.end("name"))
            if params < 0 or params > closed:
                continue
            _, end = _ts_body(masked, _ts_close(masked, params) + 1)
        else:
            end = _ts_statement_end(
                masked, found.end("name"), _ts_indent(masked, start)
            )
        out.append(_Decl(found["name"], start, found.end("name"), end, inner))
    return out


@functools.lru_cache(maxsize=64)
def _ts_parsed(text: str) -> tuple[_Decl, ...]:
    """Объявления файла; на один файл ведёт много ссылок, поэтому разбор запоминается."""
    return tuple(_ts_decls(_ts_mask(text)))


def _ts_pick(decls: tuple[_Decl, ...], parts: list[str]) -> _Decl | None:
    """Объявление по частям имени: первая часть — на верхнем уровне файла, следующая — внутри найденного."""
    current: _Decl | None = None
    for part in parts:
        if current is None:
            found = [d for d in decls if d.name == part and d.depth == 0]
        else:
            found = [
                d
                for d in decls
                if d.name == part
                and d is not current
                and current.inside <= d.start
                and d.end <= current.end
            ]
        if not found:
            return None
        current = min(found, key=lambda d: (d.depth, d.start))
    return current


def _ts_find(text: str, parts: list[str]) -> tuple[int, int] | None:
    decl = _ts_pick(_ts_parsed(text), parts)
    if decl is None:
        return None
    starts = [0] + [i + 1 for i, ch in enumerate(text) if ch == "\n"]
    first = bisect.bisect_right(starts, decl.start)
    return first, max(first, bisect.bisect_right(starts, decl.end))


def _ts_names(text: str) -> list[str]:
    decls = _ts_parsed(text)
    out: list[str] = []
    for decl in decls:
        chain = [decl.name]
        outer = decl
        while True:
            around = [
                d
                for d in decls
                if d is not outer and d.inside <= outer.start and outer.end <= d.end
            ]
            if not around:
                break
            outer = max(around, key=lambda d: d.start)
            chain.insert(0, outer.name)
        # имя находится, только если цепочка начинается на верхнем уровне файла
        if outer.depth == 0:
            out.append(".".join(chain))
    return list(dict.fromkeys(out))


# ─── языки ─────────────────────────────────────────────────────────────────────────────────────────

PYTHON = Lang(find=_py_find, names=_py_names)
TYPESCRIPT = Lang(find=_ts_find, names=_ts_names)
# Расширение файла → разбор его языка. Расширения нет в таблице — файл берётся целиком.
LANGS: dict[str, Lang] = {
    ".py": PYTHON,
    ".pyi": PYTHON,
    ".ts": TYPESCRIPT,
    ".tsx": TYPESCRIPT,
    ".mts": TYPESCRIPT,
    ".cts": TYPESCRIPT,
    ".js": TYPESCRIPT,
    ".jsx": TYPESCRIPT,
    ".mjs": TYPESCRIPT,
    ".cjs": TYPESCRIPT,
}


def find(path: Path, name: str = "") -> Symbol | None:
    """Имя в файле: строки, текст и сумма. None — файла нет или имени в нём нет. Без имени и у файла
    неизвестного языка — файл целиком (Symbol.whole)."""
    text = read(path)
    if text is None:
        return None
    lines = text.split("\n")
    if lines and not lines[-1]:
        lines.pop()
    lang = LANGS.get(path.suffix.lower())
    if not name or lang is None:
        return Symbol(name, 1, max(len(lines), 1), text, checksum(text), True)
    span = lang.find(text, name.split("."))
    if span is None:
        return None
    body = "\n".join(lines[span[0] - 1 : span[1]])
    return Symbol(name, span[0], span[1], body, checksum(body), False)


def names(path: Path) -> list[str]:
    """Все имена файла, которые умеет находить find: вложенные — через точку. Файла нет, язык неизвестен
    или файл не разбирается — пустой список."""
    text = read(path)
    lang = LANGS.get(path.suffix.lower())
    return lang.names(text) if text is not None and lang is not None else []


def similar(path: Path, name: str, limit: int = 3) -> list[str]:
    """Имена файла, похожие на name: для подсказки, когда имя не нашлось."""
    known = names(path)
    tail = name.rsplit(".", 1)[-1]
    close = difflib.get_close_matches(name, known, n=limit, cutoff=0.6)
    close += [item for item in known if item.rsplit(".", 1)[-1] == tail]
    return list(dict.fromkeys(close))[:limit]


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def _repo(root: str | None) -> Path:
    """Корень репо — папка над корнем карты; без root — над картой, в которой лежит этот файл."""
    if root:
        return Path(root).resolve().parent
    here = Path(__file__).resolve()
    for folder in here.parents:
        if (folder / "project" / "settings.yaml").is_file():
            return folder.parent
    return here.parents[3]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="symbols.py",
        description="Имя в файле кода: строки начала и конца и контрольная сумма текста."
        " Подробности — в шапке файла.",
    )
    parser.add_argument(
        "ref", metavar="ПУТЬ[::ИМЯ]", help="путь файла от корня репо и имя в нём"
    )
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    args = parser.parse_args(argv)
    rel, _, name = args.ref.partition("::")
    path = Path(rel)
    if not path.is_absolute():
        path = _repo(args.root) / rel
    if not path.is_file():
        print(f"symbols: файла нет: {rel}", file=sys.stderr)
        return 1
    found = find(path, name)
    if found is None:
        close = similar(path, name)
        hint = f"; похожие: {', '.join(close)}" if close else ""
        print(f"symbols: имени {name} нет в {rel}{hint}", file=sys.stderr)
        return 1
    print(args.ref)
    if found.whole and name:
        print(
            f"язык файла неизвестен — имя {name} не искалось, взят файл целиком",
        )
    print(f"строки: {found.start}–{found.end}")
    print(f"сумма: {found.sum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
