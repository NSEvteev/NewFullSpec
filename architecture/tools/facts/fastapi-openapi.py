"""Часть фактов «fastapi-openapi»: методы сервиса на FastAPI — из живой схемы /openapi.json, а без неё — из кода.

Зачем. У метода есть документ methods/<имя>.md — договор словами: что делает, ошибки, доступ. Есть ли метод
вообще, его обработчик, нужен ли вход, поля запроса и ответа — отсюда: сборщик ставит их в блок метода полосой
«из кода», проверка находит метод без документа и документ без метода.

Кто зовёт. Скрипт фактов architecture/tools/extract.py — для сервиса, у которого в поле facts реестра есть
«fastapi-openapi». Команд и кодов выхода у части нет: договор части — architecture/tools/facts/__init__.py.

Что читает.
  - живую схему по адресу из поля openapi записи реестра (сервис должен быть поднят; без прокси);
  - код: файлы .py в папке кода сервиса и в общих пакетах реестра (вид package; записи с code: false
    пропускаются) — обработчик метода из схемы ищется по operationId;
  - схемы нет — адреса нет в реестре или сервис не отвечает — методы берутся из кода: декораторы
    @<роутер>.get("/путь") и другие, приставки APIRouter(prefix=…) и include_router(…, prefix=…), поля — из
    подписи обработчика и моделей pydantic. Раздел тогда помечен live: false и причиной в reason.

Раздел .facts.json:
  url, live          адрес схемы (пусто — в реестре его нет); удалось ли её взять (нет — reason: почему)
  count              сколько методов
  methods[]          method, path — ключ метода «METHOD путь»; function, ref — обработчик: имя функции и ссылка
                     «путь::имя», как в поле «Код:» документа; summary — краткое описание; auth — нужен ли вход
                     (у метода в схеме есть security; из кода этого не видно — null); in_schema — взят ли метод
                     из живой схемы; request[] — name, type, required, in (path, query, body); response[] — name,
                     type (ответ-список — имена полей его записи с приставкой «[].»)
  Тип поля — как в схеме: string, integer, number, boolean, object, array<…>, имя схемы; формат — в скобках
  (string(date-time)); «или» — через « | ».

Чего не делает. При живой схеме методы, которых в ней нет, не ищет. Из кода не видит: метод, добавленный не
декоратором (add_api_route); приставку, собранную не строкой и не постоянной своего файла; нужен ли вход; поля
тела без модели pydantic (body: dict). Сами методы не зовёт, ничего не пишет.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from facts._base import (
    Ctx,
    call_name,
    code_dir,
    diff,
    http_json,
    iter_files,
    named,
    parse,
)

HTTP = ("get", "post", "put", "patch", "delete")
FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
# Кто держит методы: у переменной с таким объектом — декораторы методов и приставка пути.
ROUTERS = ("APIRouter", "FastAPI")
# Параметры обработчика, которые не поля запроса: их подставляет FastAPI или они идут не в адресе и не в теле.
INJECTED = {
    "Request",
    "Response",
    "BackgroundTasks",
    "WebSocket",
    "HTTPConnection",
    "SecurityScopes",
}
NOT_FIELDS = {"Depends", "Security", "Header", "Cookie", "File", "Form"}
SCALARS = {
    "str",
    "int",
    "float",
    "bool",
    "bytes",
    "UUID",
    "datetime",
    "date",
    "time",
    "Decimal",
}
PY_TYPES = {
    "str": "string",
    "int": "integer",
    "float": "number",
    "bool": "boolean",
    "dict": "object",
    "list": "array<any>",
    "Any": "any",
    "None": "null",
    "UUID": "string(uuid)",
    "datetime": "string(date-time)",
    "date": "string(date)",
}
LISTS = {"list", "List", "set", "Set", "tuple", "Tuple", "Sequence", "Iterable"}


def _dirs(ctx: Ctx) -> list[Path]:
    """Папки, где ищутся обработчики: код сервиса и общие пакеты реестра, у которых код есть в репо."""
    dirs = [ctx.package]
    for key, info in ctx.registry.items():
        if key == ctx.service or not isinstance(info, dict):
            continue
        folder = code_dir(ctx.repo, info) if info.get("kind") == "package" else None
        if folder is not None:
            dirs.append(folder)
    return [d for d in dirs if d.is_dir()]


def _trees(ctx: Ctx) -> list[tuple[Path, str, ast.Module]]:
    """Разобранные файлы .py этих папок: (файл, текст, дерево); файл, попавший в две папки, — один раз."""
    out, seen = [], set()
    for folder in _dirs(ctx):
        for path in iter_files(folder, (".py",)):
            tree = None if path in seen else parse(path)
            seen.add(path)
            if tree:
                src = path.read_text(encoding="utf-8", errors="replace")
                out.append((path, src, tree))
    return out


# ─── живая схема ───────────────────────────────────────────────────────────────────────────────────


def _function_index(ctx: Ctx) -> dict[str, list[dict]]:
    """Имя функции → где объявлена (ссылка «путь::имя») и её декораторы."""
    idx: dict[str, list[dict]] = {}
    for path, src, tree in _trees(ctx):
        for name, node in named(tree.body):
            if isinstance(node, FUNCS):
                decos = [
                    ast.get_source_segment(src, x) or "" for x in node.decorator_list
                ]
                found = {"ref": ctx.ref(path, name), "decos": decos}
                idx.setdefault(node.name, []).append(found)
    return idx


class _Schema:
    def __init__(self, spec: dict):
        self.comp = (spec.get("components") or {}).get("schemas") or {}

    def resolve(self, s: dict, depth: int = 0) -> dict:
        while isinstance(s, dict) and "$ref" in s and depth < 20:
            s = self.comp.get(s["$ref"].rsplit("/", 1)[-1], {})
            depth += 1
        return s or {}

    def tname(self, s: dict, depth: int = 0) -> str:
        if not isinstance(s, dict) or depth > 6:
            return "any"
        if "$ref" in s:
            return s["$ref"].rsplit("/", 1)[-1]
        for k in ("anyOf", "oneOf"):
            if k in s:
                return " | ".join(self.tname(x, depth + 1) for x in s[k])
        if "allOf" in s and len(s["allOf"]) == 1:
            return self.tname(s["allOf"][0], depth + 1)
        t = s.get("type", "any")
        if t == "array":
            return f"array<{self.tname(s.get('items') or {}, depth + 1)}>"
        return f"{t}({s['format']})" if s.get("format") else t

    def fields(self, s: dict, prefix: str = "", required: bool = True) -> list[dict]:
        """Поля объекта: имя, тип, обязательность; у списка объектов — поля записи с приставкой «[].»."""
        s = self.resolve(s)
        if "anyOf" in s:  # «объект или null» — поля объекта
            objs = [self.resolve(x) for x in s["anyOf"]]
            objs = [x for x in objs if x.get("properties")]
            if len(objs) == 1:
                s = objs[0]
        if s.get("type") == "array":
            item = self.resolve(s.get("items") or {})
            if item.get("properties"):
                return self.fields(item, prefix + "[].", required)
            if prefix:
                return []
            return [{"name": "[]", "type": self.tname(s), "required": required}]
        props = s.get("properties") or {}
        req = set(s.get("required") or [])
        return [
            {"name": prefix + k, "type": self.tname(v), "required": k in req}
            for k, v in props.items()
        ]


def _io(sch: _Schema, op: dict) -> tuple[list[dict], list[dict]]:
    request = []
    for p in op.get("parameters", []):
        p = sch.resolve(p)
        if p.get("in") in ("path", "query"):
            request.append(
                {
                    "name": p["name"],
                    "type": sch.tname(p.get("schema") or {}),
                    "required": bool(p.get("required")),
                    "in": p["in"],
                }
            )
    body = (op.get("requestBody") or {}).get("content") or {}
    js = body.get("application/json") or next(iter(body.values()), None)
    if js:
        for f in sch.fields(js.get("schema") or {}):
            request.append({**f, "in": "body"})
    response = []
    for code, r in sorted((op.get("responses") or {}).items()):
        if not str(code).startswith("2"):
            continue
        content = sch.resolve(r).get("content") or {}
        js = content.get("application/json") or next(iter(content.values()), None)
        if js:
            fields = sch.fields(js.get("schema") or {})
            response = [{"name": f["name"], "type": f["type"]} for f in fields]
        break
    return request, response


def _from_schema(ctx: Ctx, spec: dict) -> list[dict]:
    idx = _function_index(ctx)
    sch = _Schema(spec)
    methods = []
    for path, ops in (spec.get("paths") or {}).items():
        for method, op in ops.items():
            if method not in HTTP:
                continue
            opid = op.get("operationId", "")
            suffix = re.sub(r"\W", "_", path) + "_" + method
            fname = opid[: -len(suffix)] if opid.endswith(suffix) else opid
            cands = idx.get(fname, [])
            tail = path.rstrip("/").rsplit("/", 1)[-1]
            mark = f".{method}("
            best = (
                next(
                    (
                        c
                        for c in cands
                        if any(mark in d and tail in d for d in c["decos"])
                    ),
                    None,
                )
                or next((c for c in cands if any(mark in d for d in c["decos"])), None)
                or (cands[0] if cands else None)
            )
            request, response = _io(sch, op)
            methods.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "function": fname,
                    "ref": best["ref"] if best else "",
                    "summary": op.get("summary", ""),
                    "auth": bool(op.get("security")),
                    "in_schema": True,
                    "request": request,
                    "response": response,
                }
            )
    return methods


# ─── из кода, когда живой схемы нет ────────────────────────────────────────────────────────────────

Key = tuple[Path, str]  # (файл, имя в нём): роутер или класс


def _last(node: ast.AST | None) -> str:
    """Последнее имя выражения: UUID у uuid.UUID, Order у Order; у остального — пусто."""
    return getattr(node, "id", getattr(node, "attr", ""))


def _args(node: ast.Subscript) -> list[ast.AST]:
    return list(node.slice.elts) if isinstance(node.slice, ast.Tuple) else [node.slice]


def _annotated(node: ast.AST | None) -> tuple[ast.AST | None, set[str]]:
    """Annotated[X, Query(…), Depends(…)] → (X, {«Query», «Depends»}); иначе — (как есть, пусто)."""
    if isinstance(node, ast.Subscript) and _last(node.value) == "Annotated":
        first, *rest = _args(node)
        return first, {call_name(x) or _last(x) for x in rest}
    return node, set()


def _plain(node: ast.AST | None) -> ast.AST | None:
    """Тип без «или пусто»: Optional[X], X | None → X."""
    node, _ = _annotated(node)
    if isinstance(node, ast.Subscript) and _last(node.value) == "Optional":
        return _plain(_args(node)[0])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        sides = [node.left, node.right]
        real = [
            x for x in sides if not (isinstance(x, ast.Constant) and x.value is None)
        ]
        return _plain(real[0]) if len(real) == 1 else node
    return node


def _tname(node: ast.AST | None) -> str:
    """Тип поля словами схемы: str — string, list[int] — array<integer>, X | None — X | null."""
    if node is None:
        return "any"
    if isinstance(node, ast.Constant):
        return "null" if node.value is None else str(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return f"{_tname(node.left)} | {_tname(node.right)}"
    if isinstance(node, ast.Subscript):
        head, args = _last(node.value), _args(node)
        if head == "Annotated":
            return _tname(args[0])
        if head == "Optional":
            return f"{_tname(args[0])} | null"
        if head == "Union":
            return " | ".join(_tname(a) for a in args)
        if head in LISTS:
            return f"array<{_tname(args[0])}>"
        if head in ("dict", "Dict", "Mapping"):
            return "object"
        return ast.unparse(node)
    name = _last(node)
    return PY_TYPES.get(name, name) or "any"


def _query_required(default: ast.AST | None) -> bool:
    """Обязателен ли параметр адреса: умолчания нет, или оно — Query() без значения либо Query(...)."""
    if default is None:
        return True
    if call_name(default) != "Query":
        return False
    given = default.args[:1] or [
        k.value for k in default.keywords if k.arg == "default"
    ]
    if not given:
        return True
    return isinstance(given[0], ast.Constant) and given[0].value is Ellipsis


def _keyword(call: ast.Call, name: str) -> ast.AST | None:
    return next((k.value for k in call.keywords if k.arg == name), None)


def _string(node: ast.AST | None, consts: dict[str, str]) -> str:
    """Строка из кода: написана на месте или постоянной своего файла; иначе — пусто."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return consts.get(node.id, "") if isinstance(node, ast.Name) else ""


class _Code:
    """Код сервиса и общих пакетов, как его видно без запуска: модули и импорты, роутеры с приставками
    и подключениями, классы с полями."""

    def __init__(self, ctx: Ctx, trees: list[tuple[Path, str, ast.Module]]):
        # имя модуля через точки → файл; None — имя неоднозначно
        self.modules: dict[str, Path | None] = {}
        # файл → местное имя → (модуль, имя в нём; пусто — сам модуль)
        self.imports: dict[Path, dict[str, tuple[str, str]]] = {}
        # файл → строковые постоянные верхнего уровня
        self.consts: dict[Path, dict[str, str]] = {}
        self.routers: dict[Key, str] = {}  # роутер → своя приставка
        self.mounts: dict[Key, list] = {}  # роутер → [(кто подключил, приставка)]
        self.classes: dict[Key, dict] = {}  # класс → основания и поля
        for path, _, tree in trees:
            parts = list(Path(ctx.rel(path)).with_suffix("").parts)
            parts = parts[:-1] if parts[-1] == "__init__" else parts
            for i in range(len(parts)):
                key = ".".join(parts[i:])
                self.modules[key] = None if key in self.modules else path
            own = parts if path.name == "__init__.py" else parts[:-1]
            self.imports[path] = self._imports(own, tree)
            self._declared(path, tree)
        for path, _, tree in trees:  # подключения — когда известны все роутеры
            for node in ast.walk(tree):
                attr = getattr(getattr(node, "func", None), "attr", "")
                if (
                    not (isinstance(node, ast.Call) and node.args)
                    or attr != "include_router"
                ):
                    continue
                child = self.locate(path, node.args[0], self.routers)
                if child is not None:
                    parent = self.locate(path, node.func.value, self.routers)
                    prefix = _string(_keyword(node, "prefix"), self.consts[path])
                    self.mounts.setdefault(child, []).append((parent, prefix))

    @staticmethod
    def _imports(own: list[str], tree: ast.Module) -> dict[str, tuple[str, str]]:
        """Импорты файла; own — пакет, в котором он лежит: от него считается from . import."""
        out: dict[str, tuple[str, str]] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local = alias.asname or alias.name.split(".")[0]
                    out[local] = (alias.name if alias.asname else local, "")
            elif isinstance(node, ast.ImportFrom):
                base = own[: len(own) - (node.level - 1)] if node.level else []
                module = ".".join(
                    [*base, *(node.module.split(".") if node.module else [])]
                )
                for alias in node.names:
                    out[alias.asname or alias.name] = (module, alias.name)
        return out

    def _declared(self, path: Path, tree: ast.Module) -> None:
        """Постоянные-строки, роутеры и классы одного файла."""
        consts: dict[str, str] = {}
        for st in tree.body:
            value = getattr(st, "value", None)
            targets = getattr(st, "targets", None) or [getattr(st, "target", None)]
            names = [t.id for t in targets if isinstance(t, ast.Name)]
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                consts.update(dict.fromkeys(names, value.value))
        self.consts[path] = consts
        for node in ast.walk(tree):
            value = getattr(node, "value", None)
            if (
                isinstance(node, (ast.Assign, ast.AnnAssign))
                and call_name(value) in ROUTERS
            ):
                targets = getattr(node, "targets", None) or [node.target]
                prefix = _string(_keyword(value, "prefix"), consts)
                for target in targets:
                    if isinstance(target, ast.Name):
                        self.routers[(path, target.id)] = prefix
        for name, node in named(tree.body):
            if isinstance(node, ast.ClassDef) and "." not in name:
                fields = [
                    (st.target.id, st.annotation, st.value is not None)
                    for st in node.body
                    if isinstance(st, ast.AnnAssign)
                    and isinstance(st.target, ast.Name)
                    and st.target.id != "model_config"
                ]
                self.classes[(path, name)] = {
                    "bases": list(node.bases),
                    "fields": fields,
                }

    def locate(self, path: Path, node: ast.AST | None, known: dict) -> Key | None:
        """Что стоит за выражением в файле path — среди known (роутеры или классы): имя своего файла (router),
        импортированное имя, имя в модуле (api.router, orders.api.router). None — не узнать."""
        chain: list[str] = []
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            chain = node.value.split(".")  # тип, записанный строкой: "Item"
        else:
            while isinstance(node, ast.Attribute):
                chain.insert(0, node.attr)
                node = node.value
            if not isinstance(node, ast.Name):
                return None
            chain.insert(0, node.id)
        *head, var = chain
        imports = self.imports.get(path, {})
        if not head:
            if (path, var) in known:
                return path, var
            module, name = imports.get(var, ("", ""))
            file = self.modules.get(module) if name else None
            return (file, name) if file and (file, name) in known else None
        module, name = imports.get(head[0], ("", ""))
        if not module and not name:
            return None
        file = self.modules.get(".".join(x for x in (module, name, *head[1:]) if x))
        return (file, var) if file and (file, var) in known else None

    def bases(self, key: Key | None, seen: tuple = ()) -> list[str]:
        """Все приставки пути у роутера: подключения снаружи внутрь и своя."""
        if key is None:
            return [""]
        own = self.routers.get(key, "")
        ups = [m for m in self.mounts.get(key, []) if m[0] != key and m[0] not in seen]
        if not ups:
            return [own]
        out = []
        for parent, prefix in ups:
            out += [b + prefix + own for b in self.bases(parent, (*seen, key))]
        return out

    def model_fields(self, key: Key | None, seen: tuple = ()) -> list[tuple] | None:
        """Поля модели pydantic вместе с унаследованными; None — это не модель из разобранного кода."""
        cls = self.classes.get(key)
        if cls is None or key in seen:
            return None
        fields: list[tuple] = []
        is_model = False
        for base in cls["bases"]:
            if _last(base).endswith("BaseModel"):
                is_model = True
                continue
            parent = self.locate(key[0], base, self.classes)
            inherited = self.model_fields(parent, (*seen, key))
            if inherited is not None:
                is_model = True
                fields += inherited
        return [*fields, *cls["fields"]] if is_model else None

    def model(self, path: Path, node: ast.AST | None) -> Key | None:
        """Класс за типом: по имени в файле и его импортам; так не нашёлся — единственная модель pydantic
        с этим именем во всём разобранном коде."""
        key = self.locate(path, node, self.classes)
        if key is not None:
            return key
        name = node.value if isinstance(node, ast.Constant) else _last(node)
        same = [k for k in self.classes if k[1] == name and self.model_fields(k)]
        return same[0] if len(same) == 1 else None

    def fields(
        self, path: Path, node: ast.AST | None, prefix: str = ""
    ) -> list[dict] | None:
        """Поля тела или ответа по типу: модель — её поля, список моделей — поля записи с приставкой «[].»;
        None — тип не модель."""
        node = _plain(node)
        if (
            isinstance(node, ast.Subscript)
            and _last(node.value) in LISTS
            and not prefix
        ):
            return self.fields(path, _args(node)[0], "[].")
        found = self.model_fields(self.model(path, node)) if node is not None else None
        if found is None:
            return None
        return [
            {"name": prefix + name, "type": _tname(ann), "required": not has_default}
            for name, ann, has_default in found
        ]

    def request(self, path: Path, fn: ast.FunctionDef, url: str) -> list[dict]:
        """Поля запроса по подписи обработчика: из адреса, из строки запроса и из тела-модели."""
        in_path = set(re.findall(r"\{(\w+)(?::[^}]*)?\}", url))
        a = fn.args
        plain = [*a.posonlyargs, *a.args]
        defaults = [None] * (len(plain) - len(a.defaults)) + list(a.defaults)
        out = []
        for arg, default in [*zip(plain, defaults), *zip(a.kwonlyargs, a.kw_defaults)]:
            ann, marks = _annotated(arg.annotation)
            marks = marks | {call_name(default)}
            kind = _last(_plain(ann))
            if arg.arg in ("self", "cls") or marks & NOT_FIELDS or kind in INJECTED:
                continue
            one = {"name": arg.arg, "type": _tname(ann)}
            if arg.arg in in_path:
                out.append({**one, "required": True, "in": "path"})
                continue
            body = self.fields(path, ann)
            if body is not None:
                out += [{**f, "in": "body"} for f in body]
            elif "Body" in marks:
                continue  # тело без модели: полей из кода не видно
            elif "Query" in marks or ann is None or kind in SCALARS:
                out.append({**one, "required": _query_required(default), "in": "query"})
        return out


def _route(
    code: _Code, path: Path, deco: ast.AST, own: bool
) -> tuple[list[str], list[str]] | None:
    """Декоратор обработчика → (способы, адреса с приставками); None — это не метод сервиса.
    own — файл лежит в коде самого сервиса, а не общего пакета."""
    verb = getattr(getattr(deco, "func", None), "attr", "")
    if not isinstance(deco, ast.Call) or verb not in (*HTTP, "api_route"):
        return None
    hidden = _keyword(deco, "include_in_schema")
    if isinstance(hidden, ast.Constant) and hidden.value is False:
        return None
    first = deco.args[0] if deco.args else _keyword(deco, "path")
    if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
        return None
    router = code.locate(path, deco.func.value, code.routers)
    if router is None and not (own and first.value.startswith("/")):
        return None  # чужой декоратор с тем же словом: cache.get("ключ")
    if not own and not code.mounts.get(router):
        return None  # роутер общего пакета, который никто не подключил
    verbs = [verb]
    if verb == "api_route":
        listed = _keyword(deco, "methods")
        items = listed.elts if isinstance(listed, (ast.List, ast.Tuple)) else []
        verbs = [x.value for x in items if isinstance(x, ast.Constant)] or ["get"]
    urls = [base + first.value for base in code.bases(router)]
    return [str(v).upper() for v in verbs], urls


def _from_code(ctx: Ctx) -> list[dict]:
    trees = _trees(ctx)
    code = _Code(ctx, trees)
    methods: dict[tuple[str, str], dict] = {}
    for path, _, tree in trees:
        own = path.is_relative_to(ctx.package)
        for name, fn in named(tree.body):
            for deco in fn.decorator_list if isinstance(fn, FUNCS) else []:
                route = _route(code, path, deco, own)
                if route is None:
                    continue
                summary = _string(_keyword(deco, "summary"), {})
                answer = _keyword(deco, "response_model") or fn.returns
                response = code.fields(path, answer) or []
                for url in route[1]:
                    for verb in route[0]:
                        one = {
                            "method": verb,
                            "path": url,
                            "function": fn.name,
                            "ref": ctx.ref(path, name),
                            "summary": summary or fn.name.replace("_", " ").title(),
                            "auth": None,
                            "in_schema": False,
                            "request": code.request(path, fn, url),
                            "response": [
                                {"name": f["name"], "type": f["type"]} for f in response
                            ],
                        }
                        methods.setdefault((verb, url), one)
    return list(methods.values())


def extract(ctx: Ctx) -> dict:
    url = ctx.info.get("openapi") or ""
    reason = "у сервиса в реестре нет адреса openapi"
    if url:
        try:
            spec = http_json(url)
        except Exception as e:  # noqa: BLE001 — сервис не поднят: это не ошибка части
            reason = f"живая схема недоступна: {e}"
        else:
            methods = _from_schema(ctx, spec)
            return {"url": url, "live": True, "count": len(methods), "methods": methods}
    methods = _from_code(ctx)
    return {
        "url": url,
        "live": False,
        "reason": f"{reason}; методы — из кода",
        "count": len(methods),
        "methods": methods,
    }


def compare(old: dict, new: dict) -> list[str]:
    ids = {"methods": "method path", "request": "name", "response": "name"}
    return diff(old, new, "fastapi-openapi", ignore=frozenset({"reason"}), ids=ids)
