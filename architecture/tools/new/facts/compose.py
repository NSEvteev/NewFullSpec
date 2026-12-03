"""Часть фактов «compose»: как сервис запускается контейнером — порт, тома, переменные, команда, проверка здоровья.

Зачем. Как сервис запускается, словами не пишется — это видно из compose-файла; а часть pydantic-settings узнаёт
отсюда, откуда у настройки значение: из environment сервиса или из env_file. Поэтому compose идёт первой.

Кто зовёт. Скрипт фактов architecture/tools/extract.py — для сервиса, у которого в поле facts реестра есть
«compose». Команд и кодов выхода у части нет: договор части — architecture/tools/facts/__init__.py.

Что читает. Ключ compose в project/settings.yaml: file — compose-файл, env — его файл переменных для подстановки
${VAR}, project — имя проекта (контейнер — <проект>-<сервис>-1). Имя сервиса в compose — поле compose записи
реестра, а если его нет — ключ сервиса. Записи реестра с code: false пропускает: у них нет папки кода.

Раздел .facts.json:
  service, container, ref       имя в compose, имя контейнера, compose-файл — путь от корня репо
  ports[]                       host, container, bind (адрес, к которому привязан порт; пусто — все)
  volumes[]                     kind (bind — папка с диска, volume — том docker, anon — безымянный), host — у bind
                                путь от корня репо (вне репо — через ../), container, mode (ro/rw), code (bind
                                папки кода записи реестра — правка кода видна в контейнере сразу), raw
  env_files[]                   path — от корня репо
  environment[]                 name, raw — как в compose (умолчание секрета скрыто), value — после подстановки
                                (секрет — ‹секрет›, пароль в адресе — ***)
  depends_on[]                  от каких сервисов compose зависит запуск
  command                       text — команда запуска
  healthcheck                   url — адрес проверки или начало команды
Ссылка на код одна — ref раздела: у записей compose-файла имён нет, а номера строк в факты не пишутся.

Чего не делает. Не запускает docker и не смотрит, поднят ли контейнер: только файл compose. Ничего не пишет.
"""

from __future__ import annotations

import re
from pathlib import Path

from facts._base import (
    Ctx,
    code_dir,
    compose_paths,
    diff,
    interpolate,
    load_compose,
    load_env_file,
)


def _is_code(ctx: Ctx, host: Path) -> bool:
    """Папка кода: корень записи реестра или папка внутри него (код того, кто её монтирует или подключает)."""
    for info in ctx.registry.values():
        if code_dir(ctx.repo, info) is None:
            continue
        root = (ctx.repo / info["root"]).resolve()
        if host == root or host.is_relative_to(root):
            return True
    return False


def _items(value) -> list:
    """Значение ключа compose списком: одно значение — список из него, пусто — пустой список."""
    if value in (None, ""):
        return []
    return value if isinstance(value, list) else [value]


def _text(value) -> str:
    """Команда строкой: список слов — через пробел."""
    return " ".join(str(x) for x in value) if isinstance(value, list) else str(value)


def _port(item, env: dict) -> dict:
    if isinstance(item, dict):  # длинная запись: target, published, host_ip
        host, cont = item.get("published", ""), item.get("target", "")
        return {"host": host, "container": cont, "bind": item.get("host_ip", "")}
    parts = interpolate(str(item), env).split(":")
    bind = parts[0] if len(parts) == 3 else ""
    host, cont = (parts[-2], parts[-1]) if len(parts) >= 2 else ("", parts[0])
    return {"host": host, "container": cont, "bind": bind}


def _volume(ctx: Ctx, item, env: dict, base: Path) -> dict:
    if isinstance(item, dict):  # длинная запись: source, target, read_only
        raw = f"{item.get('source', '')}:{item.get('target', '')}".lstrip(":")
        raw += ":ro" if item.get("read_only") == "true" else ""
    else:
        raw = str(item)
    segs = interpolate(raw, env).split(":")
    mode = "rw"
    if len(segs) >= 3 and segs[-1] in ("ro", "rw"):
        mode = segs[-1]
        segs = segs[:-1]
    if len(segs) == 1:
        return {
            "kind": "anon",
            "container": segs[0],
            "host": "",
            "mode": mode,
            "raw": raw,
        }
    src, dst = ":".join(segs[:-1]), segs[-1]
    if src.startswith((".", "/", "~")) or re.match(r"^[A-Za-z]:", src):
        hp = Path(src).expanduser()
        hp = (hp if hp.is_absolute() else base / hp).resolve()
        return {
            "kind": "bind",
            "host": ctx.rel(hp),
            "container": dst,
            "mode": mode,
            "code": _is_code(ctx, hp),
            "raw": raw,
        }
    return {"kind": "volume", "host": src, "container": dst, "mode": mode, "raw": raw}


def _environment(ctx: Ctx, value, env: dict) -> list[dict]:
    pairs = []
    if isinstance(value, dict):
        pairs = [(k, str(v)) for k, v in value.items()]
    for item in value if isinstance(value, list) else []:
        k, _, v = str(item).partition("=")
        pairs.append((k, v))
    out = []
    for name, raw in pairs:
        # умолчание секретной переменной в ${ПАРОЛЬ:-…} — тоже секрет
        shown = re.sub(
            r"\$\{(\w+)(:?[-?])([^}]*)\}",
            lambda m: (
                f"${{{m[1]}{m[2]}‹секрет›}}" if ctx.is_secret(m[1]) and m[3] else m[0]
            ),
            raw,
        )
        final = ctx.mask(name, interpolate(raw, env))
        out.append({"name": name, "raw": shown, "value": final})
    return out


def extract(ctx: Ctx) -> dict:
    file, env_file, project = compose_paths(ctx)
    name = ctx.info.get("compose") or ctx.service
    if not file or not file.is_file():
        return {"error": "нет compose-файла: ключ compose.file в project/settings.yaml"}
    env = load_env_file(ctx.repo, env_file) if env_file else {}
    services = load_compose(file).get("services")
    node = services.get(name) if isinstance(services, dict) else None
    if not isinstance(node, dict):
        return {"error": f"сервиса {name} нет в {ctx.rel(file)}"}
    out: dict = {
        "service": name,
        "container": f"{project}-{name}-1",
        "ref": ctx.ref(file),
    }
    out["ports"] = [_port(p, env) for p in _items(node.get("ports"))]
    out["volumes"] = [
        _volume(ctx, v, env, file.parent) for v in _items(node.get("volumes"))
    ]
    out["env_files"] = [
        {
            "path": ctx.rel(
                (
                    file.parent / (e.get("path", "") if isinstance(e, dict) else e)
                ).resolve()
            )
        }
        for e in _items(node.get("env_file"))
    ]
    out["environment"] = _environment(ctx, node.get("environment"), env)
    dep = node.get("depends_on")
    out["depends_on"] = (
        list(dep) if isinstance(dep, dict) else [str(x) for x in _items(dep)]
    )
    cmd = node.get("command")
    if cmd is not None:
        out["command"] = {"text": _text(cmd)}
    hc = node.get("healthcheck")
    if isinstance(hc, dict) and "test" in hc:
        text = _text(hc["test"])
        m = re.search(r"https?://localhost:\d+[^\s\"')\\]*", text)
        out["healthcheck"] = {"url": m[0] if m else text[:120]}
    return out


def compare(old: dict, new: dict) -> list[str]:
    ids = {"ports": "container", "volumes": "container", "environment": "name"}
    return diff(old, new, "compose", ids=ids)
