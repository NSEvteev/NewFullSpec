"""Открыть страницу карты в браузере человека.

Зачем. Страницы карты собирает build.py; человек смотрит их в своём браузере по умолчанию, с диска (file://).
Страница самодостаточна: оформление подключено относительными путями (html/_shared/), из сети — только шрифты;
без сети шрифт заменяется системным. Сервер не нужен.

Кто зовёт. Сессия — чтобы показать страницу решающему; сам человек — из терминала. Из корня репо:

  python architecture/tools/open.py                 страница системы — html/ASIS/index.html
  python architecture/tools/open.py <сервис>        страница сервиса или пакета — html/ASIS/<сервис>/service.html
  python architecture/tools/open.py <процесс>       страница процесса — html/ASIS/_processes/<процесс>.html
                                                    (ключ процесса — имя его md)
  python architecture/tools/open.py change          страница изменения — html/TOBE/change.html
  python architecture/tools/open.py <путь к .html>  она же
  … --list     все страницы по порядку — система, сервисы по реестру, процессы, изменение; ничего не открывает
  … --print    только напечатать путь страницы, не открывать: для тестов и агентов
  … --root <корень карты>   другая карта: папка с project/ и md/; без флага — карта репо

Что читает: какие html лежат под <корень карты>/html/ и реестр project/services.yaml (порядок сервисов
в --list). Ничего не пишет; печатает путь страницы.

Коды выхода: 0 — открыто, путь или список напечатан; 1 — страницы нет (нужна сборка: build.py) или имя подходит
и сервису, и процессу — обе страницы названы, ничего не открыто; 2 — ошибка вызова: это не корень карты.
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapdoc  # noqa: E402

BUILD = "python architecture/tools/build.py"
SYSTEM = "html/ASIS/index.html"
CHANGE = "html/TOBE/change.html"


def services(root: Path) -> list[str]:
    """Сервисы и пакеты в порядке реестра; реестр не читается — пусто."""
    path = root / "project" / "services.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return []
    return [str(name) for name in data] if isinstance(data, dict) else []


def pages_in_order(root: Path) -> list[Path]:
    """Собранные страницы по порядку показа: система, сервисы по реестру, процессы, изменение."""
    out = [root / SYSTEM]
    out += [root / "html" / "ASIS" / name / "service.html" for name in services(root)]
    out += sorted((root / "html" / "ASIS" / "_processes").glob("*.html"))
    out.append(root / CHANGE)
    return [page for page in out if page.is_file()]


def find(root: Path, what: str | None) -> list[Path]:
    """Страницы, которые подходят под названное: одна — её и открывать; несколько — имя неоднозначно."""
    if not what:
        return [root / SYSTEM]
    if what.endswith(".html"):
        return [Path(what)]
    if what == "change":
        return [root / CHANGE]
    asis = root / "html" / "ASIS"
    named = [asis / what / "service.html", asis / "_processes" / f"{what}.html"]
    return [page for page in named if page.is_file()] or named[:1]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="open.py",
        description="Открыть страницу карты в браузере. Подробности — в шапке файла.",
    )
    parser.add_argument(
        "what", nargs="?", help="сервис, процесс, change или путь к .html"
    )
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    parser.add_argument("--list", action="store_true", help="все страницы по порядку")
    parser.add_argument(
        "--print", action="store_true", help="напечатать путь, не открывать"
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else mapdoc.default_root()
    if not (root / "project" / "settings.yaml").is_file():
        print(
            f"open: {root} — не корень карты: нет project/settings.yaml",
            file=sys.stderr,
        )
        return 2
    if args.list:
        pages = pages_in_order(root)
        for number, page in enumerate(pages, 1):
            print(f"{number:>3}  {page.relative_to(root).as_posix()}")
        if not pages:
            print(f"страниц нет — собери: {BUILD}")
        return 0
    found = find(root, args.what)
    if len(found) > 1:
        print("имя подходит и сервису, и процессу — назови страницу путём:")
        for page in found:
            print(f"  {page.resolve()}")
        return 1
    page = found[0].resolve()
    if not page.is_file():
        print(f"страницы нет: {page} — собери: {BUILD}")
        return 1
    if args.print:
        print(page)
        return 0
    webbrowser.open(page.as_uri())
    print(f"открыто: {page}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
