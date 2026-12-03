"""Снимки страниц: вход, ширины, ошибки консоли и прокрутка вбок — одной командой, в своём окне браузера.

Зачем. Снимок нужен описанию, блоку и сдаче, и каждый раз сессия заново собирала вход с пропуском, ширины и сервер для
страниц карты. Браузер без своего имени — общий на всю машину: другая сессия перехватывает его посреди съёмки.

Кто зовёт. Скиллы /dev-describe, /dev-block, /dev-deliver. Из корня репо; для страниц интерфейса сервисы подняты:
  python architecture/tools/devShot.py /orders --out <папка>                 страница интерфейса, вход — ролью user
  python architecture/tools/devShot.py /orders --role admin --out <папка>    вход админом: его действия могут
                                                                             сохраниться в данных
  python architecture/tools/devShot.py /orders --cookie <имя>=<значение> --out <папка>
                                                                             вход кукой: ставится до перехода на
                                                                             страницу, домен — из адреса, путь /
  python architecture/tools/devShot.py --map ASIS/index.html --out <папка>   страница карты «как есть»
  python architecture/tools/devShot.py --map TOBE/change.html --out <папка>  страница изменения «как будет»
  python architecture/tools/devShot.py --map "ASIS/_processes/<процесс>.html?mode=brief" --out <папка>
                                                                             страница карты с параметром адреса
  … --size 1920x1080 [--size 2560x1440 …]   ширины; по умолчанию — ui.sizes настроек, а без них — SIZES
  … --name <приставка>                      имя файлов; по умолчанию — из адреса
  … --dry-run                               что будет сделано; пропуск и значение куки в выводе скрыты
  … --root <корень карты>                   другая карта: её страницы и её ключ ui; без флага — карта репо
  python architecture/tools/devShot.py --selftest                            самопроверка без браузера
Страницу /orders Git Bash подменяет на C:/Program Files/Git/orders — скрипт возвращает её сам, MSYS_NO_PATHCONV не нужен.

Страница карты (--map) задаётся путём от папки html/ карты: ASIS/index.html, ASIS/<сервис>/service.html,
ASIS/_processes/<процесс>.html, TOBE/change.html — те же пути, что у md, с другим расширением. Страницы собирает
build.py: страницы нет в html/ — код 2 и слова «собери». Сервер на папку <корень карты>/html скрипт поднимает и гасит
сам (file:// браузер playwright-cli не открывает); вход для страниц карты не нужен, сервисы — тоже. Параметры адреса,
которые понимают страницы (?mode=brief, ?path=<ключ процесса>, ?cols=all), — шапка build.py.

Что печатает. Строку на снимок: файл, ответ страницы (код HTTP), прокрутка вбок, ошибки консоли. Ответ 400 и выше —
беда: страницы нет или вход не прошёл, снимок показывает не то. Картинки в контекст не несёт: открыть файл через Read —
дело сессии, только там, где нужно смотреть.

Настройка — ключ ui в project/settings.yaml (адрес интерфейса, команда входа, ключ localStorage, ширины): своего адреса и
своего входа у скрипта нет. Ключа нет — снимаются только страницы карты (--map) и страницы с полным адресом; вход — только
кукой (--cookie).

Что читает и пишет. Команда входа ui.login_command печатает значение для localStorage; ни оно, ни значение --cookie в вывод
скрипта не попадают; playwright-cli в своём окне -s=<имя>, запускается из папки --out: из репо он мусорит своей папкой.
Сообщения консоли playwright-cli отдаёт файлом в своей папке — скрипт читает его оттуда. Пишет только в --out. Репо и базу
не меняет; действия под admin страница может сохранить как настройки человека: поэтому умолчание — роль user.

Коды выхода: 0 — снято, бед нет; 1 — беда в строке снимка (ответ 400 и выше, прокрутка вбок, ошибки консоли) или снимок
не вышел; 2 — ошибка вызова: нет страницы или --out, страницы карты нет в html/, нет ui.origin, не та ширина или кука.

Чего не делает. Не кликает и не подменяет ответы сервисов: сценарии — playwright-cli run-code, как в PROJECT.md,
«Снимки интерфейса».
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
SIZES = ("1920x1080", "2560x1440")
SIZE_RE = re.compile(r"^(\d{3,5})x(\d{3,5})$")
PLAYWRIGHT = "playwright-cli.cmd" if os.name == "nt" else "playwright-cli"
STATUS_JS = "performance.getEntriesByType('navigation')[0]?.responseStatus ?? 0"  # код ответа самой страницы

Cli = Callable[[list[str]], tuple[int, str]]


def load_ui(root: Path = TOOLS.parent) -> dict:
    """Ключ ui настроек проекта: адрес интерфейса, вход, ширины. Нет ключа — пустой словарь."""
    data = (
        yaml.safe_load((root / "project" / "settings.yaml").read_text(encoding="utf-8"))
        or {}
    )
    return data.get("ui") or {}


def login_value(ui: dict, role: str) -> str | None:
    """Значение localStorage для входа — вывод команды проекта; команды нет — входа нет."""
    command = ui.get("login_command")
    if not command:
        return None
    args = shlex.split(str(command).replace("{role}", role))
    if args and args[0] == "python":  # тот же интерпретатор, каким запущен скрипт
        args[0] = sys.executable
    res = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=REPO,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise ValueError(
            f"вход не получен: ui.login_command вернула код {res.returncode}"
        )
    return res.stdout.strip()


def page_path(target: str) -> str:
    """Git Bash превращает аргумент /orders в C:/Program Files/Git/orders: вернуть как было."""
    m = re.match(r"^[A-Za-z]:/.*?/Git(/.*)$", target.replace("\\", "/"))
    return m.group(1) if m else target


def map_page(root: Path, page: str) -> tuple[Path, str]:
    """Страница карты по пути от папки html/ карты: (папка для сервера, путь страницы в адресе). Параметры
    адреса (?mode=brief) и якорь остаются в пути; файла страницы нет — ValueError со словами «собери»."""
    rel = page.replace("\\", "/").lstrip("/")
    name = re.split(r"[?#]", rel, maxsplit=1)[0]
    html = root / "html"
    if not name or not (html / name).is_file():
        raise ValueError(
            f"страницы карты нет: {root.name}/html/{name} — путь задаётся от папки html/ карты"
            " (ASIS/index.html, TOBE/change.html); страницы не собраны — собери:"
            " python architecture/tools/build.py"
        )
    return html, rel


def file_name(target: str) -> str:
    name = re.sub(r"[^\w-]+", "-", target.split("?")[0]).strip("-")
    return name or "page"


def parse_sizes(sizes: list[str]) -> list[tuple[int, int]]:
    out = []
    for s in sizes:
        m = SIZE_RE.match(s)
        if not m:
            raise ValueError(f"ширина «{s}» — нужно видом 1920x1080")
        out.append((int(m.group(1)), int(m.group(2))))
    return out


def parse_cookie(text: str) -> tuple[str, str]:
    """--cookie имя=значение; значение может само содержать «=»."""
    name, sep, value = text.partition("=")
    if not sep or not name.strip() or not value:
        raise ValueError("кука — видом <имя>=<значение>")
    return name.strip(), value


def plan(
    url: str,
    sizes: list[tuple[int, int]],
    name: str,
    auth: str | None,
    key: str = "auth",
    cookie: tuple[str, str] | None = None,
) -> list[tuple[list[str], str]]:
    """Команды playwright-cli по порядку: (аргументы, что ждём). Вход — до перехода на страницу."""
    origin = re.match(r"^https?://[^/]+", url).group(0)
    steps: list[tuple[list[str], str]] = [(["open", origin], "")]
    if auth:
        steps.append((["localstorage-set", key, auth], ""))
    if cookie:
        host = urllib.parse.urlsplit(url).hostname or ""
        steps.append(
            (["cookie-set", cookie[0], cookie[1], "--domain", host, "--path", "/"], "")
        )
    for w, h in sizes:
        steps += [
            (["resize", str(w), str(h)], ""),
            (["goto", url], ""),
            (["eval", STATUS_JS], f"status:{w}"),
            (["screenshot", f"--filename={name}-{w}.png"], f"shot:{w}"),
            (
                ["eval", "document.documentElement.scrollWidth > window.innerWidth"],
                f"scroll:{w}",
            ),
            (["console", "error"], f"console:{w}"),
        ]
    steps.append((["close"], ""))
    return steps


def shoot(
    steps: list[tuple[list[str], str]], cli: Cli, say: Callable[[str], None]
) -> bool:
    """Исполняет план, печатает строку на снимок. Окно закрывает всегда."""
    ok = True
    results: dict[int, dict[str, str]] = {}
    try:
        for args, mark in steps:
            if args[0] == "close":
                continue
            code, out = cli(args)
            if code and not mark.startswith("console"):
                say(f"не вышло: {args[0]}: {out[:200]}")
                return False
            if mark:
                kind, width = mark.split(":")
                results.setdefault(int(width), {})[kind] = out
    finally:
        cli(["close"])
    for width, got in sorted(results.items()):
        status = response_status(got.get("status", ""))
        failed = bool(status and status >= 400)
        scroll = "true" in got.get("scroll", "").lower()
        errors = len(
            re.findall(r"\[error\]|^error", got.get("console", ""), re.I | re.M)
        )
        path = re.search(r"[^\s()\[\]]+\.png", got.get("shot", ""))
        if failed or scroll or errors:
            ok = False
        answer = f"{status} — ОШИБКА" if failed else str(status or "?")
        say(
            f"{width}: {path.group(0) if path else '?'} · ответ страницы: {answer} · "
            f"прокрутка вбок: {'ЕСТЬ' if scroll else 'нет'} · ошибок консоли: {errors}"
        )
    return ok


def response_status(text: str) -> int | None:
    """Код ответа из вывода eval: строка из одного числа; 0 и непонятный вывод — None: код не узнан."""
    m = re.search(r"^\s*(\d{1,3})\s*$", text, re.M)
    if not m or int(m.group(1)) == 0:
        return None
    return int(m.group(1))


def with_logs(text: str, folder: Path) -> str:
    """playwright-cli отдаёт сообщения консоли ссылкой на файл [Console](….log): дописать к выводу текст файла."""
    for rel in re.findall(r"\]\(([^)]+\.log)\)", text):
        path = folder / rel.replace("\\", "/")
        if path.is_file():
            text += "\n" + path.read_text(encoding="utf-8", errors="replace")
    return text


class MapServer:
    """Страницы карты браузеру отдаёт сервер: file:// playwright-cli не открывает."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.proc: subprocess.Popen | None = None
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    def __enter__(self) -> "MapServer":
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "http.server",
                str(self.port),
                "--bind",
                "127.0.0.1",
                "--directory",
                str(self.directory),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(50):
            try:
                urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                    f"http://127.0.0.1:{self.port}/", timeout=1
                )
                return self
            except OSError:
                time.sleep(0.1)
        return self

    def __exit__(self, *_) -> None:
        if self.proc:
            self.proc.terminate()
            self.proc.wait(timeout=10)


def selftest() -> int:
    bad: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "project").mkdir()
        (root / "project" / "settings.yaml").write_text("name: x\n", encoding="utf-8")
        if load_ui(root) != {}:
            bad.append("настройки без ключа ui должны дать пустой словарь")
        (root / "project" / "settings.yaml").write_text(
            "ui:\n  origin: http://localhost:5000\n", encoding="utf-8"
        )
        if load_ui(root).get("origin") != "http://localhost:5000":
            bad.append("ключ ui не прочитан")
        # страница карты — путём от папки html/ карты; сервер встаёт на эту папку
        (root / "html" / "ASIS" / "_processes").mkdir(parents=True)
        (root / "html" / "ASIS" / "index.html").write_text(
            "<html>система</html>", encoding="utf-8"
        )
        (root / "html" / "ASIS" / "_processes" / "pay.html").write_text(
            "<html>процесс</html>", encoding="utf-8"
        )
        if map_page(root, "ASIS/index.html") != (root / "html", "ASIS/index.html"):
            bad.append("страница карты: путь от папки html/ и папка для сервера")
        got_page = map_page(root, "ASIS/_processes/pay.html?mode=brief")
        if got_page != (root / "html", "ASIS/_processes/pay.html?mode=brief"):
            bad.append(f"страница карты с параметром адреса: {got_page}")
        for missing in ("TOBE/change.html", "html/ASIS/index.html", ""):
            try:
                map_page(root, missing)
                bad.append(
                    f"страница карты «{missing}», которой нет в html/, не поймана"
                )
            except ValueError as error:
                if "build.py" not in str(error):
                    bad.append(f"отказ без слов «собери»: {error}")
        with MapServer(root / "html") as server:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            body = opener.open(
                f"http://127.0.0.1:{server.port}/ASIS/index.html", timeout=5
            ).read()
            if "система".encode() not in body:
                bad.append(
                    "сервер на папке html/ не отдал страницу карты по пути от неё"
                )
        common = [
            "--out",
            str(root / "out"),
            "--root",
            str(root),
            "--size",
            "1920x1080",
            "--dry-run",
        ]
        said_out, said_err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said_out), contextlib.redirect_stderr(said_err):
            codes = [
                main(["--map", "TOBE/change.html", *common]),
                main(["--map", "ASIS/index.html", *common]),
            ]
        if codes != [2, 0] or "собери" not in said_err.getvalue():
            bad.append(
                f"вызов --map: страницы нет — код 2 и «собери», страница есть — код 0: {codes}"
            )
        if not re.search(
            r"goto http://127\.0\.0\.1:\d+/ASIS/index\.html$", said_out.getvalue(), re.M
        ):
            bad.append(f"адрес страницы карты — от папки html/: {said_out.getvalue()}")
    if login_value({}, "user") is not None:
        bad.append("без команды входа вход не нужен")
    got = login_value({"login_command": "python -c \"print('entry-{role}')\""}, "user")
    if got != "entry-user":
        bad.append(f"вывод команды входа: {got}")
    try:
        login_value({"login_command": 'python -c "raise SystemExit(3)"'}, "user")
        bad.append("упавшая команда входа не поймана")
    except ValueError:
        pass
    token = "значение-входа"
    steps = plan(
        "http://localhost:5000/orders",
        parse_sizes(["1920x1080", "2560x1440"]),
        "orders",
        token,
        "store",
    )
    if ["localstorage-set", "store", token] not in [a for a, _ in steps]:
        bad.append("ключ localStorage не из настроек")
    names = [a[0] for a, _ in steps]
    if names.index("localstorage-set") > names.index("goto"):
        bad.append("вход должен быть до перехода на страницу")
    if names.count("screenshot") != 2 or names[0] != "open" or names[-1] != "close":
        bad.append(f"порядок команд: {names}")
    try:
        parse_sizes(["1920"])
        bad.append("ширина без высоты не поймана")
    except ValueError:
        pass
    steps = plan(
        "http://localhost:8090/media?x=1",
        [(1920, 1080)],
        "m",
        None,
        cookie=parse_cookie("sess=a.b=c"),
    )
    names = [a[0] for a, _ in steps]
    if ["cookie-set", "sess", "a.b=c", "--domain", "localhost", "--path", "/"] not in [
        a for a, _ in steps
    ]:
        bad.append(f"кука: имя, значение с «=» или домен из адреса: {steps[1]}")
    if names.index("cookie-set") > names.index("goto"):
        bad.append("кука должна стоять до перехода на страницу")
    for wrong in ("sess", "=v", "sess="):
        try:
            parse_cookie(wrong)
            bad.append(f"кука «{wrong}» без имени или значения не поймана")
        except ValueError:
            pass
    said: list[str] = []

    if (
        page_path("C:/Program Files/Git/orders") != "/orders"
        or page_path("/report") != "/report"
    ):
        bad.append("путь страницы из Git Bash не восстановлен")
    closed: list[str] = []

    def fake(
        status: str = "### Result\n200\n### Ran Playwright code",
        scroll: str = "false",
        console: str = "",
    ) -> Cli:
        """Подставной playwright-cli: eval кода ответа и eval прокрутки различаются по выражению."""

        def cli(args: list[str]) -> tuple[int, str]:
            closed.append(args[0])
            if args[0] == "eval":
                return 0, status if args[1] == STATUS_JS else scroll
            return 0, {
                "screenshot": "- [Screenshot of viewport](a-1920.png)",
                "console": console,
            }.get(args[0], "")

        return cli

    if (
        not shoot(plan("http://x/p", [(1920, 1080)], "a", None), fake(), said.append)
        or said[-1]
        != "1920: a-1920.png · ответ страницы: 200 · прокрутка вбок: нет · ошибок консоли: 0"
    ):
        bad.append(f"чистый снимок: {said}")
    closed.clear()
    if (
        shoot(
            plan("http://x/p", [(1920, 1080)], "a", None),
            fake(scroll="true"),
            lambda _: None,
        )
        or "close" not in closed
    ):
        bad.append("прокрутка вбок не поймана или окно не закрыто")
    if shoot(
        plan("http://x/p", [(1920, 1080)], "a", None),
        fake(console="[ERROR] значения не получены"),
        lambda _: None,
    ):
        bad.append("ошибка консоли не поймана")
    if (
        shoot(
            plan("http://x/p", [(1920, 1080)], "a", None),
            fake(status="### Result\n404\n"),
            said.append,
        )
        or "ответ страницы: 404 — ОШИБКА" not in said[-1]
    ):
        bad.append(f"ответ 404 не пойман: {said[-1]}")
    if (
        not shoot(
            plan("http://x/p", [(1920, 1080)], "a", None), fake(status="0"), said.append
        )
        or "ответ страницы: ?" not in said[-1]
    ):
        bad.append(f"неузнанный ответ — не беда, а «?»: {said[-1]}")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / ".playwright-cli").mkdir()
        (Path(tmp) / ".playwright-cli" / "console-1.log").write_text(
            "Total messages: 1 (Errors: 1)\n\n[ERROR] 401 @ /api\n", encoding="utf-8"
        )
        text = with_logs(
            "### Result\n- [Console](.playwright-cli\\console-1.log)", Path(tmp)
        )
        if shoot(
            plan("http://x/p", [(1920, 1080)], "a", None),
            fake(console=text),
            said.append,
        ) or not said[-1].endswith("ошибок консоли: 1"):
            bad.append(
                f"ошибки консоли из файла playwright-cli не прочитаны: {said[-1]}"
            )
    closed.clear()

    def fails(args: list[str]) -> tuple[int, str]:
        closed.append(args[0])
        return (1, "нет браузера") if args[0] == "goto" else (0, "")

    if (
        shoot(plan("http://x/p", [(1920, 1080)], "a", None), fails, lambda _: None)
        or "close" not in closed
    ):
        bad.append("сбой перехода не остановил или окно не закрыто")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "i.html").write_text("<html>карта</html>", encoding="utf-8")
        with MapServer(Path(tmp)) as server:
            body = (
                urllib.request.build_opener(urllib.request.ProxyHandler({}))
                .open(f"http://127.0.0.1:{server.port}/i.html", timeout=5)
                .read()
            )
            if "карта".encode() not in body:
                bad.append("сервер карты не отдал страницу")
        if server.proc and server.proc.poll() is None:
            bad.append("сервер карты не погашен")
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
        prog="devShot.py", description="Снимки страниц (шапка файла — подробно)."
    )
    ap.add_argument("page", nargs="?")
    ap.add_argument("--map", dest="map_page")
    ap.add_argument("--out")
    ap.add_argument("--role", default="user", choices=("user", "admin"))
    ap.add_argument("--cookie")
    ap.add_argument("--size", action="append", default=[])
    ap.add_argument("--name")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--root", help="корень карты: папка с project/ и html/; без флага — карта репо"
    )
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    target = a.map_page or (page_path(a.page) if a.page else None)
    if not target or not a.out:
        print("ошибка: нужна страница или --map, и --out <папка>", file=sys.stderr)
        return 2
    root = Path(a.root).resolve() if a.root else TOOLS.parent
    if not (root / "project" / "settings.yaml").is_file():
        print(
            f"ошибка: {root} — не корень карты: нет project/settings.yaml",
            file=sys.stderr,
        )
        return 2
    ui = load_ui(root)
    try:
        sizes = parse_sizes(a.size or [str(s) for s in ui.get("sizes") or SIZES])
        cookie = parse_cookie(a.cookie) if a.cookie else None
        auth = None if a.map_page else login_value(ui, a.role)
        # путь с косой в начале Git Bash подменяет так же, как страницу интерфейса: вернуть как было
        html, page = (None, "")
        if a.map_page:
            html, page = map_page(root, page_path(a.map_page))
    except ValueError as e:
        print(f"ошибка: {e}", file=sys.stderr)
        return 2
    secrets = [
        x for x in (auth, cookie[1] if cookie else None) if x
    ]  # в вывод не попадают
    name = a.name or file_name(target)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    session = f"devshot-{os.getpid()}"

    def cli(args: list[str]) -> tuple[int, str]:
        res = subprocess.run(
            [PLAYWRIGHT, f"-s={session}", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=out,
        )
        text = (res.stdout + res.stderr).strip()
        if args[0] == "console":
            text = with_logs(text, out)
        for secret in secrets:
            text = text.replace(secret, "<вход>")
        return res.returncode, text

    def run(url: str) -> bool:
        steps = plan(
            url, sizes, name, auth, str(ui.get("storage_key") or "auth"), cookie
        )
        if a.dry_run:
            for args, _ in steps:
                print(
                    "сделаю: playwright-cli "
                    + " ".join("<вход>" if x in secrets else x for x in args)
                )
            return True
        return shoot(steps, cli, print)

    if html:
        with MapServer(html) as server:
            ok = run(f"http://127.0.0.1:{server.port}/{page}")
    else:
        if not target.startswith("http") and not ui.get("origin"):
            print(
                "ошибка: нет ui.origin в project/settings.yaml — дай полный адрес страницы или заполни настройку",
                file=sys.stderr,
            )
            return 2
        ok = run(
            target
            if target.startswith("http")
            else str(ui["origin"]).rstrip("/") + "/" + target.lstrip("/")
        )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
