"""Бриф агенту блока: собирается из шаблона и документа блока; основная сессия дописывает только то, что знает
после разведки.

Зачем. Бриф — полный промт: агент не видел разговора. Задание агента — документ блока работ и его ссылки, поэтому
всё, что можно взять из карты, подставляет скрипт: какой блок, какого изменения, в какой ветке и что прочитать.
Руками остаётся граница, проверки и окружение — места шаблона в угловых скобках.

Кто зовёт. Скилл /dev-block, основная сессия. Из корня репо:

  python architecture/tools/devBrief.py b2 --out <файл> [--template <файл шаблона>] [--force]
      бриф блока из шаблона; файл уже есть — отказ, заново — --force. Шаблон по умолчанию —
      .claude/skills/dev-block/templates/brief-block.md того репо, где лежит этот инструмент
  python architecture/tools/devBrief.py --check <файл> [--template <файл шаблона>]
      что в брифе ещё не заполнено; код 1, если не заполнено
  … --root <корень карты>   другая карта: папка с project/ и md/; без флага — карта репо

Что подставляет в шаблон:
  {{блок}}            — b2
  {{название блока}}  — заголовок документа блока
  {{изменение}}       — название из md/TOBE/change.md
  {{ветка}}           — поле «Ветка:»
  {{документ блока}}  — путь md блока от корня репо
  {{читать}}          — список строк «- <путь от корня репо> — <что это>», по порядку чтения: документ блока;
                        каждый документ из его «Документы:» — путь в md/TOBE/ и «было: <путь в md/ASIS/>»,
                        а у документа без прежней версии — «новый»; документы из «Уходят:»; md/TOBE/change.md;
                        файлы требований изменения; документы блоков из «После:»; соседи — документы, на
                        которые документы блока опираются полями связей («Зовёт:», «Пишет:», «Читает:»,
                        «Обрабатывает:») и полем «Метод:» связи: договор, по которому блок пишет код.
                        У блока без «Документы:» — документ блока, change.md и требования.
Комментарий-подсказка <!-- … --> в начале шаблона в бриф не попадает. Неизвестное место {{…}} в шаблоне —
ошибка, код 2. Стандарта письма и шаблонов типов в списке нет: агент блока документы не правит.

Что --check считает незаполненным. Угловые скобки <…> вне кода. Внутри обратных кавычек — `…` и оград ``` — код
(`Promise<MediaFile[]>`, `<script>`, `<MediaPage />`), а не место для заполнения; исключение — места самого
шаблона (`<путь>`, `<линт>`): их угловые скобки и в кавычках — незаполненное. Адрес <a@b.c> — не незаполненное.
Раздел «## Формат ответа» и всё после него не проверяется: его заполняет агент в своём ответе.

Что читает. Карту через mapdoc.py (блок, change.md, документы, требования), шаблон брифа. Пишет только файл
--out: брифу место во временной папке сессии, не в репо.

Коды выхода: 0 — готово; 1 — бриф не готов, файл --out уже есть, блока или изменения нет, блок называет
документ, которого нет; 2 — ошибка вызова, нет карты, нет шаблона или в шаблоне неизвестное место.

Чего не делает. Не заполняет границу и проверки: их знает только основная сессия после разведки. Не запускает
агента.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapdoc  # noqa: E402

# Шаблон брифа лежит в скилле /dev-block того репо, где лежит инструмент.
TEMPLATE = (
    mapdoc.default_root().parent
    / ".claude"
    / "skills"
    / "dev-block"
    / "templates"
    / "brief-block.md"
)
BLOCK_RE = re.compile(r"b?([1-9]\d*)")
# Место для заполнения; адрес в угловых скобках — не оно.
UNFILLED = re.compile(r"<(?![^<>\n]*@)[^<>\n]{1,200}>")
TOKEN = re.compile(r"\{\{[^{}]+\}\}")
# Код: ограда ``` или `…` внутри строки.
CODE = re.compile(r"(`{3,}).*?\1|(`{1,2})[^`\n]+?\2", re.S)
TAIL = "## Формат ответа"
# Виды связи, по которым документ опирается на чужой договор.
NEAR_KINDS = ("обрабатывает", "зовёт", "пишет", "читает")


class Fail(Exception):
    """Бриф собрать нельзя: причина — человеку; код выхода 1."""


class Usage(Exception):
    """Неверный вызов или шаблон; код выхода 2."""


def kit_path(path: Path, repo: Path) -> str:
    """Путь файла набора для брифа: от корня репо, если файл лежит в нём, иначе полный."""
    path = path.resolve()
    inside = path.is_relative_to(repo)
    return path.relative_to(repo).as_posix() if inside else path.as_posix()


def named(doc: mapdoc.Doc) -> str:
    return f"{doc.type or 'документ'} «{doc.title}»"


def reading(model: mapdoc.Model, block: mapdoc.Block) -> list[str]:
    """Строки {{читать}}: что агенту прочитать и что это — по порядку чтения, без повторов."""
    card = f"{model.root.name}/md"
    out = [f"- {card}/{block.doc} — документ блока: что в коде, тесты, «Готово, когда»"]
    touched: list[mapdoc.Doc] = []
    for link in block.docs:
        doc = model.docs.get(link.found)
        if doc is None:
            raise Fail(
                f"блок {block.id} называет в «Документы:» документ, которого нет:"
                f" {link.raw} — поправить блок"
            )
        touched.append(doc)
        if doc.world != "TOBE":
            was = "версии «как будет» нет: блок называет документ «как есть»"
        elif f"ASIS/{doc.rel}" in model.docs:
            was = f"как будет; было: {card}/ASIS/{doc.rel}"
        else:
            was = "как будет; новый"
        out.append(f"- {card}/{doc.path} — {named(doc)} — {was}")
    for link in block.gone:
        doc = model.docs.get(link.found)
        if doc is None:
            raise Fail(
                f"блок {block.id} называет в «Уходят:» документ, которого нет:"
                f" {link.raw} — поправить блок"
            )
        touched.append(doc)
        out.append(f"- {card}/{doc.path} — {named(doc)} — уходит: его код блок удаляет")
    out.append(f"- {card}/TOBE/change.md — изменение: что меняем и зачем, решения")
    files, _ = mapdoc.change_requirements(model)
    for path in files:
        out.append(
            f"- {kit_path(path, model.repo)} — требования изменения: решения решающего"
        )
    blocks = {one.id: one for one in mapdoc.blocks(model)}
    for name in block.after:
        if name in blocks:
            before = blocks[name]
            state = "сделан" if before.done else "ещё не сделан"
            out.append(
                f"- {card}/{before.doc} — блок {name} «{before.title}» — идёт раньше,"
                f" {state}"
            )
    listed = {doc.path for doc in touched}
    near = _near(model, touched, listed)
    # связь называет метод сервиса, которого зовёт: его договор агенту тоже нужен
    near += _near(model, [doc for doc in near if doc.type == "связь"], listed)
    for doc in near:
        if doc.world == "TOBE":
            why = "как будет; его делает правдой другой блок"
        else:
            why = "как есть; блок его не меняет"
        out.append(
            f"- {card}/{doc.path} — {named(doc)} — сосед, на договор которого опирается блок: {why}"
        )
    return list(dict.fromkeys(out))


def _near(
    model: mapdoc.Model, docs: list[mapdoc.Doc], listed: set[str]
) -> list[mapdoc.Doc]:
    """Документы, на которые docs опираются полями связей и полем «Метод:»; listed — уже названные, дополняется."""
    found: list[mapdoc.Doc] = []
    for doc in docs:
        for link in doc.links:
            if link.place != "поле" or not (
                link.kind in NEAR_KINDS or link.field == "Метод"
            ):
                continue
            aim = model.docs.get(link.found or "")
            if aim is not None and aim.path not in listed:
                listed.add(aim.path)
                found.append(aim)
    return found


def build(model: mapdoc.Model, block_id: str, template: str) -> str:
    """Текст брифа: шаблон с подстановками; угловые скобки остаются основной сессии."""
    change = model.docs.get("TOBE/change.md")
    if change is None:
        raise Fail(
            "изменения нет: md/TOBE/change.md нет — бриф блока собирать не из чего"
        )
    block = next((b for b in mapdoc.blocks(model) if b.id == block_id), None)
    if block is None:
        have = ", ".join(b.id for b in mapdoc.blocks(model)) or "блоков нет"
        raise Fail(f"блока {block_id} нет в md/TOBE/blocks/: {have}")
    values = {
        "блок": block.id,
        "название блока": block.title,
        "изменение": change.title,
        "ветка": change.top.value("Ветка").strip("` ") or "?",
        "документ блока": f"{model.root.name}/md/{block.doc}",
        "читать": "\n".join(reading(model, block)),
    }
    text = re.sub(r"\A<!--.*?-->\s*", "", template, flags=re.S)
    unknown = [
        token for token in TOKEN.findall(text) if token[2:-2].strip() not in values
    ]
    if unknown:
        places = ", ".join(dict.fromkeys(unknown))
        known = ", ".join("{{" + key + "}}" for key in values)
        raise Usage(f"в шаблоне неизвестные места: {places}; известные — {known}")
    return TOKEN.sub(lambda m: values[m.group(0)[2:-2].strip()], text)


def template_places(template: Path) -> set[str]:
    """Места шаблона в угловых скобках: в кавычках они тоже незаполненные. Шаблона нет — таких мест нет."""
    if not template.is_file():
        return set()
    return set(UNFILLED.findall(template.read_text(encoding="utf-8-sig")))


def check_text(text: str, places: set[str]) -> list[str]:
    """Что мешает отдать бриф агенту: угловые скобки вне кода; в коде — только места шаблона. Раздел
    «Формат ответа» и всё после него не смотрится."""
    head = text.split(TAIL, 1)[0]
    spans = [m.span() for m in CODE.finditer(head)]
    found = [
        m.group(0)
        for m in UNFILLED.finditer(head)
        if m.group(0) in places or not any(a <= m.start() < b for a, b in spans)
    ]
    return [f"не заполнено: {place}" for place in dict.fromkeys(found)]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="devBrief.py",
        description="Бриф агенту блока. Подробности — в шапке файла.",
    )
    parser.add_argument("block", nargs="?", help="блок: b2")
    parser.add_argument("--out", help="файл брифа — во временной папке сессии")
    parser.add_argument("--force", action="store_true", help="записать поверх")
    parser.add_argument("--check", metavar="ФАЙЛ", help="что в брифе не заполнено")
    parser.add_argument("--template", help="шаблон брифа; без флага — из скилла")
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    args = parser.parse_args(argv)
    template = Path(args.template) if args.template else TEMPLATE
    if args.check:
        path = Path(args.check)
        if not path.is_file():
            print(f"devBrief: файла брифа нет: {path}", file=sys.stderr)
            return 2
        found = check_text(
            path.read_text(encoding="utf-8-sig"), template_places(template)
        )
        print("\n".join(found) if found else "бриф готов: можно запускать агента")
        return 1 if found else 0
    if not args.block or not args.out:
        print("devBrief: нужно <блок> --out <файл> или --check <файл>", file=sys.stderr)
        return 2
    number = BLOCK_RE.fullmatch(args.block)
    if not number:
        print(f"devBrief: блок «{args.block}» — b2 или 2", file=sys.stderr)
        return 2
    out = Path(args.out)
    if out.exists() and not args.force:
        print(
            f"{out}: файл уже есть — это может быть бриф прошлого изменения; заново —"
            " --force"
        )
        return 1
    if not template.is_file():
        print(f"devBrief: шаблона брифа нет: {template}", file=sys.stderr)
        return 2
    try:
        model = mapdoc.load(args.root or mapdoc.default_root())
        text = build(
            model, f"b{number.group(1)}", template.read_text(encoding="utf-8-sig")
        )
    except Fail as error:
        print(f"нельзя: {error}")
        return 1
    except (Usage, mapdoc.MapError) as error:
        print(f"devBrief: {error}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    left = len(check_text(text, template_places(template)))
    print(
        f"{out}: бриф блока из шаблона, заполнить мест: {left}; затем"
        f" python architecture/tools/devBrief.py --check {out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
