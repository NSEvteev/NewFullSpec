"""Живая проверка: сошлась ли карта с кодом и живым окружением.

Зачем. Карта обещает, что описано всё, что есть в коде, и что описанное не устарело. Проверить это можно только
на живом: вынуть факты кода заново — из кода, живой схемы методов и живой базы — и сравнить с записанными, а потом
прогнать все проверки карты. Две команды подряд легко забыть или прогнать наполовину, поэтому они собраны в одну,
с одним итогом.

Кто зовёт. Основная сессия: на старте изменения (карта сходится с кодом до правок) и на сдаче — после переноса
«как будет» и свежих фактов. Команды — из корня репо:

  python architecture/tools/live.py
      (1) факты всех сервисов вынимаются заново и сравниваются с записанными — то же, что
      extract.py --all --check, ничего не пишется; (2) все проверки карты — то же, что check.py: шаблоны, ссылки,
      суммы функций, полнота. Печатает оба итога подряд и последней строкой — «живая проверка: ошибок N»
  python architecture/tools/live.py --service orders
      факты только этого сервиса; проверка карты — вся
  python architecture/tools/live.py --no-facts
      без живого окружения: только проверка карты
  … --root <корень карты>   другая карта: папка с project/ и md/; без флага — карта репо: ближайшая папка над
                            этим файлом, в которой есть project/settings.yaml

Ошибка — каждое расхождение фактов (строка под именем сервиса), каждая упавшая часть разбора, сервис без
записанных фактов и каждая строка проверки карты. Факты, вынутые при живом окружении, без него расходятся
в поле live: тогда поднять окружение или проверять без фактов.

Что читает: то же, что extract.py (реестр, код, живые схемы и базы — только чтение, записанные факты) и check.py
(карту, код по ссылкам «Код:», суммы, факты). Ничего не пишет. Соседние инструменты — extract.py, check.py,
mapdoc.py — зовёт как модули: они лежат рядом с этим файлом.

Коды выхода: 0 — чисто; 1 — есть ошибки; 2 — неверный вызов: в корне карты нет md/ или реестра, сервиса нет
в реестре или у него code: false, --service вместе с --no-facts.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import extract  # noqa: E402
import mapdoc  # noqa: E402

NOT_LIVE = ".live: true → false"
HINT = (
    "факты вынимались при живом окружении, а сейчас оно не отвечает: подними его"
    " или проверь без фактов — --no-facts"
)


def run(
    root: Path,
    service: str | None = None,
    *,
    facts: bool = True,
    out: Callable[[str], None] = print,
    err: Callable[[str], None] | None = None,
) -> tuple[int, int]:
    """Живая проверка карты с корнем root: (код выхода, число ошибок). service — сверять факты только этого
    сервиса; facts=False — без фактов. Строки итога уходят в out, причина отказа с кодом 2 — в err (без него —
    в stderr)."""
    if err is None:

        def err(line: str) -> None:
            print(line, file=sys.stderr)

    try:
        model = mapdoc.load(root)
    except mapdoc.MapError as error:
        err(f"live: {error}")
        return 2, 0
    errors = 0
    if facts:
        seen: list[str] = []

        def note(line: str) -> None:
            if not seen:
                out("Факты кода против записанных:")
            seen.append(line)
            out(line)

        code, problems = extract.run(
            model.root, [service] if service else None, check=True, out=note, err=err
        )
        if code == 2:
            return 2, 0
        if any(NOT_LIVE in line for line in seen):
            out(HINT)
        errors += problems
    found = check.run(model)
    out("Проверка карты:")
    for item in found:
        out(str(item))
    out(f"ошибок: {len(found)}")
    errors += len(found)
    out(f"живая проверка: ошибок {errors}")
    return (1 if errors else 0), errors


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="live.py",
        description="Живая проверка: факты кода заново против записанных и все проверки карты."
        " Подробности — в шапке файла.",
    )
    parser.add_argument("--service", help="сверять факты только этого сервиса")
    parser.add_argument(
        "--no-facts",
        action="store_true",
        help="без живого окружения: только проверка карты",
    )
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    args = parser.parse_args(argv)
    if args.service and args.no_facts:
        parser.error(
            "--service и --no-facts вместе не задаются: без фактов сервис не нужен"
        )
    root = Path(args.root).resolve() if args.root else mapdoc.default_root()
    code, _ = run(root, args.service, facts=not args.no_facts)
    return code


if __name__ == "__main__":
    sys.exit(main())
