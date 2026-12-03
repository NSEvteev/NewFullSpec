"""Часть фактов «postgres»: своя база сервиса — таблицы, колонки, типы, описания колонок, уникальные ключи, строки.

Зачем. У таблицы есть документ storage/<имя>.md — что она хранит, словами; у колонки — раздел, только если
описания в базе мало. Сами колонки, их типы, обязательность, умолчание, описание и число строк — отсюда: сборщик
ставит их в блок хранилища, проверка находит таблицу без документа и числовую колонку без единицы.

Кто зовёт. Скрипт фактов architecture/tools/extract.py — для сервиса, у которого в поле facts реестра есть
«postgres». Команд и кодов выхода у части нет: договор части — architecture/tools/facts/__init__.py.

Что читает.
  - адрес базы — настройка DATABASE_URL сервиса (другое имя — поле database реестра) из раздела pydantic-settings:
    пользователь, хост, имя базы; контейнер базы — <проект compose>-<хост>-1;
  - живую базу — через psql в контейнере, только select: колонки (information_schema), уникальные индексы
    (pg_indexes), описания колонок, число строк каждой таблицы;
  - модели в коде (SQLAlchemy: __tablename__, mapped_column / Column) — где объявлены таблица и колонка, описание
    колонки (comment=), а когда база не прочитана — ещё тип, обязательность и умолчание, как они записаны в модели.
NEEDS: pydantic-settings (адрес базы).

База не прочитана — адреса нет в настройках, контейнер не поднят — раздел помечен live: false и причиной в reason,
а таблицы и колонки берутся из моделей: тип — по типу SQLAlchemy (String — varchar, Numeric — numeric,
DateTime(timezone=True) — timestamptz) или по Mapped[…]; умолчание — только server_default.

Раздел .facts.json:
  setting, setting_ref        какая настройка дала адрес и где её значение
  user, host, db, container   куда ходили (пароль не пишется)
  live                        удалось ли прочитать живую базу (нет — reason: почему)
  rows_at                     дата, на которую посчитаны строки, — только когда база прочитана
  tables[]                    name, ref — модель таблицы: «путь::Класс»; in_db, in_code — есть ли в базе и в коде;
                              rows — строк на rows_at; uniques — уникальные индексы, кроме индекса по одному id (как
                              в базе: CREATE UNIQUE INDEX …); columns[] — name, type (короткое имя типа), nullable,
                              default, comment (описание в модели, comment=), db_comment (описание в самой базе;
                              пусто — его там нет; у колонки из модели поля нет), ref — «путь::Класс.колонка»
  Служебная таблица миграций alembic_version сюда не входит — её применённая версия в разделе alembic.

Чего не делает. Ничего не пишет в базу; базы, которую читают через общий пакет, не описывает (её описывает хозяин).
"""

from __future__ import annotations

import ast
import datetime as dt
import re
from pathlib import Path

from facts._base import (
    CODE_EXTS_PY,
    Ctx,
    call_name,
    code_files,
    compose_paths,
    diff,
    named,
    parse,
    psql,
)

NEEDS = ("pydantic-settings",)
DB_URL = re.compile(
    r"postgres(?:ql)?(?:\+\w+)?://(?P<user>[^:@/]+)(?::[^@]*)?@(?P<host>[\w.-]+)(?::\d+)?/(?P<db>\w+)"
)
TYPE_SHORT = {
    "character varying": "varchar",
    "timestamp with time zone": "timestamptz",
    "timestamp without time zone": "timestamp",
    "double precision": "float8",
    "USER-DEFINED": "enum",
}
COLUMN = ("mapped_column", "Column")
FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
# Тип SQLAlchemy → короткое имя типа Postgres, каким его отдаёт живая база.
SA_TYPES = {
    "String": "varchar",
    "Unicode": "varchar",
    "VARCHAR": "varchar",
    "Text": "text",
    "UnicodeText": "text",
    "TEXT": "text",
    "Integer": "integer",
    "INTEGER": "integer",
    "BigInteger": "bigint",
    "BIGINT": "bigint",
    "SmallInteger": "smallint",
    "SMALLINT": "smallint",
    "Numeric": "numeric",
    "NUMERIC": "numeric",
    "DECIMAL": "numeric",
    "Float": "float8",
    "FLOAT": "float8",
    "Double": "float8",
    "REAL": "real",
    "Boolean": "boolean",
    "BOOLEAN": "boolean",
    "Date": "date",
    "DATE": "date",
    "Time": "time without time zone",
    "Interval": "interval",
    "INTERVAL": "interval",
    "DateTime": "timestamp",
    "TIMESTAMP": "timestamp",
    "UUID": "uuid",
    "Uuid": "uuid",
    "JSON": "json",
    "JSONB": "jsonb",
    "LargeBinary": "bytea",
    "BYTEA": "bytea",
    "Enum": "enum",
    "ARRAY": "ARRAY",
}
# Тип Python в Mapped[…] → тип Postgres, когда тип колонки не назван.
PY_TYPES = {
    "int": "integer",
    "str": "varchar",
    "float": "float8",
    "bool": "boolean",
    "datetime": "timestamp",
    "date": "date",
    "Decimal": "numeric",
    "UUID": "uuid",
    "dict": "json",
    "bytes": "bytea",
}
NOT_TYPES = {"ForeignKey", "Identity", "Computed", "Sequence", "FetchedValue"}


def coords(ctx: Ctx) -> dict | None:
    """Куда ходить за базой: из значения настройки адреса базы."""
    name = ctx.info.get("database", "DATABASE_URL")
    items = (ctx.facts.get("pydantic-settings") or {}).get("settings", [])
    item = next((s for s in items if s["name"] == name), None)
    if not item or not item["value"]:
        return None
    m = DB_URL.search(item["value"])
    if not m:
        return None
    _, _, project = compose_paths(ctx)
    return {
        "setting": name,
        "setting_ref": item["source_ref"] or item["ref"],
        "user": m["user"],
        "host": m["host"],
        "db": m["db"],
        "container": f"{project}-{m['host']}-1",
    }


def _last(node: ast.AST | None) -> str:
    return getattr(node, "id", getattr(node, "attr", ""))


def _mapped(ann: ast.AST | None) -> tuple[str, bool | None]:
    """Mapped[int], Mapped[str | None], Mapped[Optional[date]] → (тип Python, может ли быть пусто)."""
    if not (isinstance(ann, ast.Subscript) and _last(ann.value) == "Mapped"):
        return "", None
    inner, empty = ann.slice, False
    if isinstance(inner, ast.Subscript) and _last(inner.value) == "Optional":
        inner, empty = inner.slice, True
    if isinstance(inner, ast.BinOp) and isinstance(inner.op, ast.BitOr):
        sides = [inner.left, inner.right]
        real = [
            x for x in sides if not (isinstance(x, ast.Constant) and x.value is None)
        ]
        inner, empty = (real[0] if real else None), len(real) < 2
    return _last(inner), empty


def _default(node: ast.AST | None) -> str:
    """server_default, как его покажет база: func.now() — now(), text("…") — его текст, строка — в кавычках."""
    if node is None:
        return ""
    if isinstance(node, ast.Constant):
        return f"'{node.value}'" if isinstance(node.value, str) else str(node.value)
    if (
        call_name(node) == "text"
        and node.args
        and isinstance(node.args[0], ast.Constant)
    ):
        return str(node.args[0].value)
    return re.sub(r"^(?:\w+\.)*func\.", "", ast.unparse(node))


def _column(
    ctx: Ctx, path: Path, name: str, call: ast.Call, ann: ast.AST | None
) -> dict:
    """Колонка модели: описание и ссылка, а ещё тип, обязательность и умолчание, как они записаны в коде."""
    kw = {k.arg: k.value for k in call.keywords}
    kind = next(
        (
            a
            for a in call.args
            if not isinstance(a, ast.Constant)
            and (call_name(a) or _last(a)) not in NOT_TYPES
        ),
        kw.get("type_"),
    )
    py, empty = _mapped(ann)
    word = call_name(kind) or _last(kind)
    short = SA_TYPES.get(word, word.lower()) if word else PY_TYPES.get(py, "")
    zone = next(
        (k.value for k in getattr(kind, "keywords", []) if k.arg == "timezone"), None
    )
    if short == "timestamp" and isinstance(zone, ast.Constant) and zone.value is True:
        short = "timestamptz"

    def flag(key: str) -> bool | None:
        value = kw.get(key)
        return value.value if isinstance(value, ast.Constant) else None

    nullable = flag("nullable")
    if nullable is None:
        nullable = False if flag("primary_key") else (True if empty is None else empty)
    comment = kw.get("comment")
    return {
        "comment": comment.value if isinstance(comment, ast.Constant) else "",
        "ref": ctx.ref(path, name),
        "type": short,
        "nullable": bool(nullable),
        "default": _default(kw.get("server_default")),
    }


def model_index(ctx: Ctx) -> dict[str, dict]:
    """Таблицы моделей: __tablename__ и колонки, в том числе унаследованные от примесей."""
    classes: dict[str, dict] = {}
    for p in code_files(ctx.package, CODE_EXTS_PY):
        tree = parse(p)
        if not tree:
            continue
        for qual, cls in named(tree.body):
            if not isinstance(cls, ast.ClassDef):
                continue
            tname, cols = None, {}
            for st in cls.body:
                if isinstance(st, FUNCS):
                    declared = any(
                        "declared_attr" in ast.unparse(d) for d in st.decorator_list
                    )
                    call = next(
                        (n for n in ast.walk(st) if call_name(n) in COLUMN), None
                    )
                    if declared and call is not None:
                        cols[st.name] = _column(
                            ctx, p, f"{qual}.{st.name}", call, st.returns
                        )
                    continue
                target, value, ann = None, None, None
                if isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                    target, value, ann = st.target.id, st.value, st.annotation
                elif isinstance(st, ast.Assign) and isinstance(st.targets[0], ast.Name):
                    target, value = st.targets[0].id, st.value
                if target == "__tablename__" and isinstance(value, ast.Constant):
                    tname = value.value
                if target and call_name(value) in COLUMN:
                    first = value.args[0] if value.args else None
                    named_in_db = isinstance(first, ast.Constant) and isinstance(
                        first.value, str
                    )
                    cname = first.value if named_in_db else target
                    cols[cname] = _column(ctx, p, f"{qual}.{target}", value, ann)
            classes[cls.name] = {
                "table": tname,
                "ref": ctx.ref(p, qual),
                "columns": cols,
                "bases": [_last(b) for b in cls.bases],
            }

    def all_cols(name: str, seen: set) -> dict:
        c = classes.get(name)
        if not c or name in seen:
            return {}
        seen.add(name)
        out: dict = {}
        for b in c["bases"]:
            out.update(all_cols(b, seen))
        out.update(c["columns"])
        return out

    return {
        c["table"]: {"ref": c["ref"], "columns": all_cols(n, set())}
        for n, c in classes.items()
        if c["table"]
    }


def _read(co: dict) -> tuple[list, list, dict]:
    """Живая база: колонки, уникальные индексы, описания колонок."""
    c, u, d = co["container"], co["user"], co["db"]
    cols = psql(
        c,
        u,
        d,
        "select table_name, column_name, data_type, is_nullable, coalesce(column_default,'') "
        "from information_schema.columns c where table_schema='public' and exists (select 1 from "
        "information_schema.tables t where t.table_schema='public' and t.table_name=c.table_name "
        "and t.table_type='BASE TABLE') order by table_name, ordinal_position",
    )
    idx = psql(
        c,
        u,
        d,
        "select tablename, indexdef from pg_indexes where schemaname='public' "
        "and indexdef like 'CREATE UNIQUE%'",
    )
    described = psql(
        c,
        u,
        d,
        "select cl.relname, a.attname, d.description from pg_description d "
        "join pg_class cl on cl.oid = d.objoid join pg_namespace n on n.oid = cl.relnamespace "
        "join pg_attribute a on a.attrelid = cl.oid and a.attnum = d.objsubid "
        "where n.nspname = 'public' and d.objsubid > 0",
    )
    comments = {
        (t, col): text for t, col, text in (r + [""] * (3 - len(r)) for r in described)
    }
    return cols, idx, comments


def extract(ctx: Ctx) -> dict:
    co = coords(ctx)
    out = dict(co or {})
    models = model_index(ctx)
    cols, idx, db_comments = [], [], {}
    if co is None:
        out["live"] = False
        out["reason"] = (
            "нет адреса базы Postgres в настройках сервиса; таблицы — из моделей в коде"
        )
    else:
        try:
            cols, idx, db_comments = _read(co)
            out["live"] = True
            out["rows_at"] = dt.date.today().isoformat()
        except Exception as e:  # noqa: BLE001 — база не поднята: это не ошибка части
            out["live"] = False
            out["reason"] = f"живая база недоступна: {e}; таблицы — из моделей в коде"
    live: dict[str, list] = {}
    for t, col, typ, nul, dflt in (r + [""] * (5 - len(r)) for r in cols):
        live.setdefault(t, []).append((col, typ, nul, dflt))
    tables = []
    for t in sorted((set(live) | set(models)) - {"alembic_version"}):
        m = models.get(t, {"ref": "", "columns": {}})
        rows = None
        if t in live:
            try:
                rows = int(
                    psql(
                        co["container"],
                        co["user"],
                        co["db"],
                        f'select count(*) from "{t}"',
                    )[0][0]
                )
            except Exception:  # noqa: BLE001
                rows = None
        columns = []
        for col, typ, nul, dflt in live.get(t, []):
            mc = m["columns"].get(col, {"comment": "", "ref": ""})
            columns.append(
                {
                    "name": col,
                    "type": TYPE_SHORT.get(typ, typ),
                    "nullable": nul == "YES",
                    "default": dflt.replace("::character varying", "").replace(
                        "::text", ""
                    ),
                    "comment": mc["comment"],
                    "db_comment": db_comments.get((t, col), ""),
                    "ref": mc["ref"],
                }
            )
        if t not in live:  # только в коде: база не прочитана или таблицы в ней нет
            columns = [
                {
                    "name": k,
                    "type": v["type"],
                    "nullable": v["nullable"],
                    "default": v["default"],
                    "comment": v["comment"],
                    "ref": v["ref"],
                }
                for k, v in m["columns"].items()
            ]
        uniques = [r[1] for r in idx if r and r[0] == t and not r[1].endswith("(id)")]
        tables.append(
            {
                "name": t,
                "ref": m["ref"],
                "in_db": t in live,
                "in_code": t in models,
                "rows": rows,
                "uniques": uniques,
                "columns": columns,
            }
        )
    out["tables"] = tables
    return out


def compare(old: dict, new: dict) -> list[str]:
    ignore = frozenset({"rows", "rows_at", "reason"})
    return diff(
        old, new, "postgres", ignore=ignore, ids={"tables": "name", "columns": "name"}
    )
