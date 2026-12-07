"""Команды изменения: начать, взять документ в «как будет», заготовка документа и блока, «блок сделан», «да»
решающего, перенос «как будет» в «как есть», удалить документ, «кто ссылается на документ и кого заденет правка».

Зачем. Каждое из этих действий трогает несколько мест сразу или должно пройти ворота: руками одно из мест
забывается. Команда делает всё вместе, отказывает, когда нельзя, и печатает, что сделала. Ссылки md при
переносе не правятся: документ «как будет» лежит по тому же пути, что и в «как есть», и ссылается на соседей
теми же относительными путями.

Кто зовёт. Основная сессия на шагах /dev — из корня репо:

  python architecture/tools/change.py start payment-retry "Оплата с повтором" payment-retry [--small] [--no-git]
      начать изменение: ветка change/<имя> от текущей (без --no-git), md/TOBE/change.md из шаблона — название,
      «Ветка:», «Требования:» (<папка бэклога>/<тема>/README.md от корня репо; папка — как у backlog.py),
      «Размер: маленькое» при --small, пустые разделы — и папка md/TOBE/blocks/; задача бэклога получает
      в списке строку «в работе: ветка …» (backlog.py; списка или задачи в нём нет — строка-предупреждение,
      не отказ). Отказ: изменение уже идёт; закрыты ворота start (where.py --gate start --task <тема>) — и когда
      задача бэклога не готова к /dev (backlog.py ready <тема>: нет README.md, короткая задача, пустые разделы,
      вопросы, объекты не по формату, **TODO:** без задачи): причины — строками под отказом; ветка
      не создалась
  python architecture/tools/change.py tobe md/ASIS/orders/storage/orders.md
      копия документа «как есть» в md/TOBE/ по тому же пути — её правят целиком; копия уже есть — говорит
      об этом и ничего не меняет (код 0)
  python architecture/tools/change.py new метод orders orders-cancel
      заготовка нового документа в md/TOBE/ из скелета шаблона типа. Тип — по-русски («фоновая работа»)
      или именем шаблона (job). Дальше — части пути типа: обычно <сервис> <имя>; у сервиса и настроек —
      только <сервис>; у процесса — только <процесс>; у среза — <сервис> <процесс>
  python architecture/tools/change.py block 3 "orders: отмена заказа"
      заготовка md/TOBE/blocks/b3.md из шаблона блока
  python architecture/tools/change.py block-done b2 --commits "3f9c2ab 1a2b3c4" --summary "pytest — 6 из 6" [--no-code]
      строка «Сделано: <сегодня> · <хеши> · <чем доказано>» последней строкой блока. До записи сверяет ссылки
      на код в документах блока: у каждого документа «как будет» из его «Документы:» каждая ссылка поля «Код:»
      ведёт на существующий файл и имя в нём (symbols.py — как проверка «функция» в check.py). Нашлись ссылки
      без цели — отказ: строка на каждую, «<документ>[:<раздел>] — нет <путь::имя>». --no-code — не сверять:
      блок без кода, проверочная карта, где кода «как будет» нет. У сервиса с code: false ссылок «Код:» нет,
      у блока без «Документы:» сверять нечего. Суммы кода не трогает: их принимают после переноса
      (check.py --accept). Отказ ещё: блок уже сделан, блока нет, описание не утверждено
  python architecture/tools/change.py approve --commit 7c1e4d2 --words "да, делаем так"
      строка «Описание утверждено: <сегодня> · <коммит> · «<слова>»» в change.md; прежняя строка заменяется.
      Отказ, пока закрыты ворота ready (where.py): в требованиях есть (открыто) или (не согласовано),
      нет документов или блоков, в md/TOBE ошибки разбора, есть ссылки md без цели или они появятся
      после переноса
  python architecture/tools/change.py land [--yes] [--no-git]
      перенос «как будет» в «как есть». Без --yes — только список: что изменит, что добавит, что удалит.
      С --yes: каждый файл md/TOBE/, кроме change.md и blocks/, переезжает на тот же путь в md/ASIS/; документы
      из «## Уходят» удаляются из md/ASIS/; change.md и блоки удаляются; в md/TOBE/ остаётся .gitkeep.
      Отказ: не все блоки сделаны; нет «Описание утверждено:» или после него в требованиях появились пометки;
      в md/TOBE ошибки разбора; после переноса осталась бы без цели ссылка md — и в документе «как есть»,
      которого изменение не трогает; документ и уходит, и лежит в md/TOBE; без --no-git — стоим не на ветке
      изменения. После переноса сверяет ссылки md «как есть» и зовёт check.py, если он лежит рядом
  python architecture/tools/change.py rm md/TOBE/orders/methods/orders-cancel.md
      удалить документ карты: копию, взятую в «как будет» зря, блок, документ «как есть» при мелкой правке
      без «как будет». Хук не даёт удалять md карты командами оболочки — удаляет эта команда. Мир называется
      явно: md/ASIS/… или md/TOBE/…. Печатает ссылки md, которые остались без цели, — их правят через Edit.
      Отказ: документа нет; документ собирает сборщик; change.md — пока в md/TOBE лежат документы и блоки
  python architecture/tools/change.py refs md/ASIS/orders/storage/orders.md#status [--tobe]
      кто ссылается на документ или раздел и кого заденет правка: по строке на место — вид связи, кто,
      где; у метода — кто зовёт через связь; процессы, которые через него проходят, со стрелками и шагами.
      --tobe — смотреть в мире «как будет»: документы md/TOBE поверх «как есть», без уходящих
  … --root <корень карты>   другая карта: папка с project/ и md/; без флага — карта репо

Путь документа в командах — от корня карты (md/ASIS/…), от папки md (ASIS/…) или внутри мира (orders/…).

Что читает. Карту через mapdoc.py, состояние изменения и ворота — через where.py, шаблоны типов (папку даёт
mapdoc.templates_dir; скелет — ограда ``` раздела «## Скелет»), файлы требований; start — задачу бэклога
через backlog.py (папка бэклога, готовность к /dev); block-done — код по ссылкам
«Код:» через symbols.py; git — только start (ворота и создание ветки) и land (имя текущей ветки), оба —
через where.git.
Что пишет. start, new, block — новые файлы в md/TOBE/, start ещё и строку «в работе» в список бэклога
(через backlog.py); tobe — копию; block-done и approve — одну строку в документе; land — md/ASIS/ и md/TOBE/;
rm удаляет один md. Не коммитит и ничего не добавляет в индекс git. Страницы и собранные оглавления
не собирает: после land и rm — build.py.

Коды выхода: 0 — сделано (у land без --yes — показано, что будет сделано); 1 — отказ, ничего не изменено,
причина — строкой «нельзя: …»; 2 — неверный вызов, нет карты или шаблона; 3 — land перенёс, но после переноса
нашлись ссылки md без цели или check.py нашёл ошибки.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backlog  # noqa: E402
import mapdoc  # noqa: E402
import symbols  # noqa: E402
import where  # noqa: E402

TOOLS = Path(__file__).resolve().parent
TOOL = where.TOOL  # команды в подсказках — полным путём от корня репо
# Проверка карты: land зовёт её после переноса, если файл есть.
CHECK = TOOLS / "check.py"
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
SERVICE_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
HASH_RE = re.compile(r"[0-9a-f]{7,40}")
BLOCK_RE = re.compile(r"b?([1-9]\d*)")
CHECK_LINES = 20  # сколько строк check.py показывать, когда он нашёл ошибки
REASON_LINES = 12  # сколько причин отказа land показывать
# Порядок строк «кто ссылается»: сначала связи, потом указатели.
KIND_ORDER = ("обрабатывает", "зовёт", "пишет", "читает", "проблемы", mapdoc.POINTER)


class Fail(Exception):
    """Отказ: ничего не изменено; код выхода 1."""


class Usage(Exception):
    """Неверный вызов или нет нужного файла набора; код выхода 2."""


# ─── файлы и шаблоны ───────────────────────────────────────────────────────────────────────────────


def read_lines(path: Path) -> tuple[list[str], str]:
    """Строки файла и его перевод строки: запись вернёт тот же."""
    text = path.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    return text.replace("\r\n", "\n").split("\n"), eol


def write_lines(path: Path, lines: list[str], eol: str = "\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(eol.join(lines).encode("utf-8"))


def skeleton(template: str) -> list[str]:
    """Скелет документа из шаблона типа: строки ограды ``` раздела «## Скелет»."""
    path = mapdoc.templates_dir() / template
    if not path.is_file():
        raise Usage(f"шаблона нет: {path}")
    lines, _ = read_lines(path)
    try:
        start = lines.index("```", lines.index("## Скелет")) + 1
        end = lines.index("```", start)
    except ValueError:
        raise Usage(f"в шаблоне {path} нет раздела «## Скелет» с оградой ```") from None
    return lines[start:end]


def field_name(line: str) -> str:
    """Имя поля, если строка — поле «<Имя>: …» из таблицы типов; иначе ""."""
    head, colon, _ = line.partition(":")
    return head if colon and head in mapdoc.FIELD_NAMES else ""


def tidy(lines: list[str]) -> list[str]:
    """Те же строки без пустых подряд и с одной пустой в конце: файл кончается переводом строки."""
    out: list[str] = []
    for line in lines:
        if line.strip() or (out and out[-1].strip()):
            out.append(line.rstrip())
    while out and not out[-1]:
        out.pop()
    return [*out, ""]


def one_line(text: str, what: str) -> str:
    """Текст одной строкой; пустой — неверный вызов."""
    text = " ".join(text.split())
    if not text:
        raise Usage(f"{what} — пусто")
    return text


def checked(lines: list[str], rel: str) -> list[str]:
    """Заготовка change.md или блока, которую mapdoc разбирает без ошибок; иначе шаблон и разбор разошлись."""
    _, errors = mapdoc.parse_doc("\n".join(lines), "TOBE", rel)
    if errors:
        raise Usage(f"заготовка md/TOBE/{rel} не проходит разбор: {errors[0]}")
    return lines


def doc_path(spec: str) -> tuple[str, str, str]:
    """Путь документа из команды → (мир, путь в мире, якорь); мир "" — не назван: путь дан внутри мира."""
    path, _, anchor = spec.replace("\\", "/").partition("#")
    inside = re.search(r"(?:^|/)md/(ASIS|TOBE)/(.+)$", path)
    if inside:
        return inside.group(1), inside.group(2), anchor
    for world in mapdoc.WORLDS:
        if path.startswith(world + "/"):
            return world, path[len(world) + 1 :], anchor
    return "", path.removeprefix("./"), anchor


def state_of(root: Path, need_change: bool = True) -> where.State:
    state = where.read(root)
    if need_change and state.change is None:
        raise Fail(
            f"изменения нет: md/TOBE/change.md нет — сначала {TOOL}change.py start"
            ' <имя> "<название>" <тема требований>'
        )
    return state


def after_yes(state: where.State) -> list[str]:
    """Напоминание к новому документу или блоку, когда описание уже утверждено: «да» дают на всё описание."""
    if not state.approved:
        return []
    return [
        "описание уже утверждено: новое после «да» — показать решающему и записать"
        f" новое «да» ({TOOL}change.py approve)"
    ]


# ─── start, tobe, new, block ───────────────────────────────────────────────────────────────────────


def change_lines(title: str, name: str, requirements: str, small: bool) -> list[str]:
    """change.md нового изменения из скелета шаблона: название, ветка, требования — README.md задачи путём
    от корня репо, размер; разделы пустые, «Описание утверждено:» и «Ревью:» появятся на своих шагах."""
    filled = {
        "Ветка": f"Ветка: `change/{name}`",
        # md/TOBE/change.md → корень репо: три папки вверх — TOBE, md, корень карты
        "Требования": f"Требования: [{requirements}](../../../{requirements})",
        "Размер": f"Размер: {where.SMALL}" if small else "",
    }
    out: list[str] = []
    seen: set[str] = set()
    for line in skeleton("change.md"):
        name_of = field_name(line)
        if line.startswith("# "):
            out.append(f"# {title}")
        elif name_of:
            seen.add(name_of)
            out.append(filled.get(name_of, ""))
        elif not line.startswith("- "):
            out.append(line)
    lost = [key for key in ("Ветка", "Требования") if key not in seen]
    if lost:
        raise Usage(f"в скелете шаблона change.md нет поля «{lost[0]}:»")
    return checked(tidy(out), "change.md")


def take_task(root: Path, theme: str, branch: str) -> str:
    """Отмечает в списке бэклога, что задача в работе: строка «в работе: ветка …». Списка бэклога или задачи
    в нём нет — строка-предупреждение: изменение начато, отметку ставят руками."""
    try:
        return f"бэклог: {backlog.take(root, theme, branch)[0]}"
    except (backlog.Fail, OSError) as error:
        return f"предупреждение: задача бэклога не отмечена «в работе» — {error}"


def cmd_start(
    root: Path, name: str, title: str, theme: str, small: bool, use_git: bool
) -> list[str]:
    if not NAME_RE.fullmatch(name) or not NAME_RE.fullmatch(theme):
        raise Usage(
            "имя изменения и тема требований — латиницей, строчными, через дефис"
        )
    title = one_line(title, "название изменения")
    state = state_of(root, need_change=False)
    if state.change is not None:
        raise Fail(
            f"изменение уже идёт: «{state.title}» (md/TOBE/change.md) — одно за раз"
        )
    # та же проверка, что where.py --gate start --task: не готовую к /dev задачу в работу не берут
    ok, why = where.gate(state, "start", use_git, task=theme)
    if not ok:
        raise Fail(f"ворота start закрыты: {why}")
    task = backlog.backlog_dir(state.model.root) / theme / backlog.README
    requirements = task.relative_to(state.model.repo).as_posix()
    lines = change_lines(title, name, requirements, small)
    branch = f"change/{name}"
    out = []
    if use_git:
        done, why = where.git(state.model.repo, "switch", "-c", branch)
        if not done:
            raise Fail(f"ветка {branch} не создана: {why[:200]}")
        out.append(f"ветка {branch} — от текущей")
    else:
        out.append(f"ветка {branch} записана в change.md; git не звали (--no-git)")
    tobe = root / "md" / "TOBE"
    write_lines(tobe / "change.md", lines)
    (tobe / "blocks").mkdir(parents=True, exist_ok=True)
    out.append(
        "md/TOBE/change.md из шаблона: заполнить первый абзац и «Решения»;"
        " разделы, где сказать нечего, убрать"
    )
    out.append("md/TOBE/blocks/ — папка блоков работ")
    out.append(take_task(root, theme, branch))
    return out


def cmd_tobe(root: Path, spec: str) -> list[str]:
    state = state_of(root)
    world, rel, _ = doc_path(spec)
    if world == "TOBE":
        raise Fail("путь ведёт в md/TOBE: в «как будет» берут документ «как есть»")
    doc = state.model.docs.get(f"ASIS/{rel}")
    if doc is None:
        raise Fail(f"документа нет в «как есть»: md/ASIS/{rel}")
    if doc.type and mapdoc.TYPE[doc.type].generated:
        raise Fail(f"md/ASIS/{rel} собирает сборщик: руками его не правят")
    if rel in {link.to_path for link in mapdoc.gone(state.model)}:
        raise Fail(f"md/ASIS/{rel} записан в «Уходят» change.md: копия ему не нужна")
    target = root / "md" / "TOBE" / rel
    if target.exists():
        return [f"копия уже есть: md/TOBE/{rel} — ничего не изменено"]
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "md" / "ASIS" / rel, target)
    return [
        f"md/TOBE/{rel} — копия md/ASIS/{rel}: править целиком, как будет стоять"
        " в «как есть»; поставить в «Документы:» блока",
        f"кого заденет правка: {TOOL}change.py refs md/ASIS/{rel}",
        *after_yes(state),
    ]


def type_of(word: str) -> mapdoc.TypeSpec:
    """Тип нового документа по слову команды: имя типа или имя файла его шаблона без .md."""
    can = [s for s in mapdoc.TYPES if not s.generated and "ASIS" in s.worlds]
    for spec in can:
        if word in (spec.name, spec.template.removesuffix(".md")):
            return spec
    names = ", ".join(f"{s.name} ({s.template.removesuffix('.md')})" for s in can)
    raise Usage(f"нет типа «{word}»; типы: {names}")


def new_path(spec: mapdoc.TypeSpec, parts: list[str]) -> tuple[str, str]:
    """Путь нового документа в мире и его сервис по частям пути из команды."""
    slots = [part for part in spec.path.split("/") if part.startswith("<")]
    if len(parts) != len(slots):
        want = " ".join(slot.removesuffix(".md") for slot in slots)
        raise Usage(f"new «{spec.name}» ждёт: {want} — путь md/TOBE/{spec.path}")
    rel, service = spec.path, ""
    for slot, value in zip(slots, parts):
        if slot in ("<сервис>", "<пакет>"):
            service = value
            if not SERVICE_RE.fullmatch(value):
                raise Usage(f"имя сервиса «{value}» — латиницей, строчными")
        elif not NAME_RE.fullmatch(value):
            raise Usage(f"имя файла «{value}» — латиницей, строчными, через дефис")
        rel = rel.replace(slot.removesuffix(".md"), value, 1)
    return rel, service


def cmd_new(root: Path, word: str, parts: list[str]) -> list[str]:
    spec = type_of(word)
    rel, service = new_path(spec, parts)
    state = state_of(root)
    model = state.model
    if (root / "md" / "TOBE" / rel).exists():
        raise Fail(f"md/TOBE/{rel} уже есть")
    if (root / "md" / "ASIS" / rel).exists():
        raise Fail(
            "такой документ есть в «как есть»: взять копию —"
            f" {TOOL}change.py tobe md/ASIS/{rel}"
        )
    lines = skeleton(spec.template)
    # в заголовке известное подставляется сразу: сервис — из команды, название процесса — из его документа
    known = {"<сервис>": service, "<имя сервиса>": service, "<кто зовёт>": service}
    proc = (
        mapdoc.process(model, Path(rel).stem, "TOBE") if spec.name == "срез" else None
    )
    if proc:
        known["<название процесса>"] = proc.title
    for slot, value in known.items():
        if value and lines and lines[0].startswith("# "):
            lines[0] = lines[0].replace(slot, value)
    # скелет кладётся как есть: места <…> одного имени (два якоря {#<имя>} у настроек) разбор назовёт
    # ошибкой, пока их не заполнят, — это и нужно
    write_lines(root / "md" / "TOBE" / rel, tidy(lines))
    out = [
        f"md/TOBE/{rel} из шаблона «{spec.name}»: заполнить места <…>, лишние поля"
        " и разделы убрать; поставить в «Документы:» блока"
    ]
    if service and service not in model.services:
        out.append(
            f"сервиса {service} нет в реестре project/services.yaml: записать его туда"
        )
    return out + after_yes(state)


def cmd_block(root: Path, number: str, title: str) -> list[str]:
    found = BLOCK_RE.fullmatch(number)
    if not found:
        raise Usage(f"номер блока «{number}» — число с единицы: 3 или b3")
    title = one_line(title, "название блока")
    state = state_of(root)
    rel = f"blocks/b{found.group(1)}.md"
    if (root / "md" / "TOBE" / rel).exists():
        raise Fail(f"md/TOBE/{rel} уже есть")
    lines = []
    for line in skeleton("block.md"):
        if line.startswith("# "):
            lines.append(f"# {title}")
        elif field_name(line) != "Сделано":  # нет поля — блок не сделан
            lines.append(line)
    write_lines(root / "md" / "TOBE" / rel, checked(tidy(lines), rel))
    return [
        f"md/TOBE/{rel} из шаблона: заполнить места <…>; «После:» и «Уходят:» —"
        " только если есть, иначе убрать",
        *after_yes(state),
    ]


# ─── block-done, approve ───────────────────────────────────────────────────────────────────────────


def hashes(text: str) -> str:
    """Хеши коммитов из команды → «`3f9c2ab`, `1a2b3c4`»."""
    found = [x.strip("`") for x in re.split(r"[\s,;]+", text) if x.strip("`")]
    bad = [x for x in found if not HASH_RE.fullmatch(x)]
    if bad or not found:
        raise Usage(
            f"хеш коммита «{bad[0] if bad else text}» — 7–40 знаков 0–9 и a–f;"
            " несколько — через пробел"
        )
    return ", ".join(f"`{x}`" for x in found)


def code_gaps(model: mapdoc.Model, block: mapdoc.Block) -> list[str]:
    """Ссылки «Код:» документов блока, которые никуда не ведут: файла или имени в нём нет. Строка —
    «<документ>[:<раздел>] — нет <путь::имя>». Сверяются документы «как будет» из «Документы:» блока;
    у сервиса без кода в этом репо (code: false в реестре) ссылок «Код:» нет — сверять нечего."""
    out: list[str] = []
    for link in block.docs:
        doc = model.docs.get(link.found)
        if doc is None or doc.world != "TOBE":
            continue
        info = model.services.get(doc.service)
        if isinstance(info, dict) and info.get("code", True) is False:
            continue
        for part in (doc.top, *doc.sections):
            label = "" if part is doc.top else f":{part.anchor or part.title}"
            for ref in part.code:
                key = f"{ref.path}::{ref.name}" if ref.name else ref.path
                path = (model.repo / ref.path).resolve()
                found = path.is_relative_to(model.repo) and path.is_file()
                if not found or symbols.find(path, ref.name) is None:
                    out.append(f"md/{doc.path}{label} — нет {key}")
    return list(dict.fromkeys(out))


def cmd_block_done(
    root: Path, block_id: str, commits: str, summary: str, no_code: bool = False
) -> list[str]:
    commits = hashes(commits)
    summary = one_line(summary, "--summary: чем доказан каждый пункт «Готово, когда»")
    state = state_of(root)
    block = next((b for b in state.blocks if b.id == block_id), None)
    if block is None:
        have = ", ".join(b.id for b in state.blocks) or "блоков нет"
        raise Fail(f"блока {block_id} нет в md/TOBE/blocks/: {have}")
    if block.done:
        raise Fail(f"блок {block_id} уже сделан: Сделано: {block.done_text}")
    if not state.approved:
        raise Fail(
            "описание не утверждено: до «да» решающего блок сделан быть не может"
        )
    gaps = [] if no_code else code_gaps(state.model, block)
    if gaps:
        lines = [
            f"у блока {block_id} ссылки «Код:» без цели — {len(gaps)}:",
            *(f"  {gap}" for gap in gaps),
            "поправь „Код:“ по написанному коду или повтори с --no-code",
        ]
        raise Fail("\n".join(lines))
    path = root / "md" / block.doc
    lines, eol = read_lines(path)
    while lines and not lines[-1].strip():
        lines.pop()
    done = f"Сделано: {date.today().isoformat()} · {commits} · {summary}"
    write_lines(path, [*lines, "", done, ""], eol)
    after = state_of(root)
    left = [b.id for b in after.blocks if not b.done]
    now = ", ".join(b.id for b in where.ready_blocks(after.blocks))
    out = [f"md/{block.doc}: {done}"]
    if left:
        out.append(
            f"блоки: сделано {len(after.blocks) - len(left)} из {len(after.blocks)};"
            f" можно делать: {now or 'нечего — поправить «После:»'}"
        )
    else:
        out.append(f"блоки: сделаны все {len(after.blocks)} — шаг «сдача»")
    return out


def cmd_approve(root: Path, commit: str, words: str) -> list[str]:
    commit = commit.strip("` ")
    if not HASH_RE.fullmatch(commit):
        raise Usage(f"хеш коммита «{commit}» — 7–40 знаков 0–9 и a–f")
    words = one_line(words.strip().strip("«»\"'"), "--words: слова решающего")
    state = state_of(root)
    ok, why = where.gate(state, "ready")
    if not ok:
        raise Fail(f"описание не готово к «да»: {why}")
    value = f"{date.today().isoformat()} · `{commit}` · «{words}»"
    if not where.APPROVED_RE.match(value):
        raise Usage(f"строка «{value}» не читается воротами approved: поправить слова")
    path = root / "md" / "TOBE" / "change.md"
    lines, eol = read_lines(path)
    line = f"Описание утверждено: {value}"
    top = state.change.top
    old = top.get("Описание утверждено")
    out = []
    if old:
        out.append(f"прежняя строка заменена: {lines[old.line - 1]}")
        lines[old.line - 1] = line
    else:
        # место по шаблону: после «Ветка:», «Требования:», «Размер:», перед «Ревью:»
        before = [
            f.line for f in top.fields if f.name in ("Ветка", "Требования", "Размер")
        ]
        if not before:
            raise Fail(
                "в change.md нет полей «Ветка:» и «Требования:»: строку поставить некуда"
            )
        lines.insert(max(before), line)
    write_lines(path, lines, eol)
    now = ", ".join(b.id for b in where.ready_blocks(state.blocks))
    out = [f"md/TOBE/change.md: {line}", *out]
    return [*out, f"код можно начинать: блоки {now or '— поправить «После:»'}"]


# ─── land ──────────────────────────────────────────────────────────────────────────────────────────


@dataclass
class Plan:
    """Что сделает перенос. Пути — в мире: «orders/storage/orders.md»."""

    # переезжают в md/ASIS: путь и есть ли там такой файл (тогда перенос его заменит)
    moves: list[tuple[str, bool]] = field(default_factory=list)
    # уходят из md/ASIS — из «Уходят» в change.md; absent — те из них, которых там уже нет
    removes: list[str] = field(default_factory=list)
    absent: list[str] = field(default_factory=list)
    # удаляются из md/TOBE: change.md, блоки, собранное сборщиком
    service: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)  # почему перенос нельзя


def land_plan(state: where.State, use_git: bool) -> Plan:
    model, root = state.model, state.model.root
    plan = Plan()
    tobe = root / "md" / "TOBE"
    for path in sorted(p for p in tobe.rglob("*") if p.is_file()):
        rel = path.relative_to(tobe).as_posix()
        doc = model.docs.get(f"TOBE/{rel}")
        if rel == ".gitkeep":
            continue
        made = doc is not None and bool(doc.type) and mapdoc.TYPE[doc.type].generated
        if rel == "change.md" or rel.startswith("blocks/") or made:
            plan.service.append(rel)
        else:
            plan.moves.append((rel, (root / "md" / "ASIS" / rel).exists()))
    # причины отказа — от главных к частным: ворота, ветка, «Уходят», разбор, ссылки
    for name in ("approved", "blocks-done"):
        ok, why = where.gate(state, name)
        if not ok:
            plan.reasons.append(why)
    if use_git:
        got, branch = where.git(model.repo, "branch", "--show-current")
        if not got:
            plan.reasons.append(
                f"git не ответил: ветку не проверить ({branch[:80]}); без git — --no-git"
            )
        elif branch != state.branch:
            plan.reasons.append(
                f"стою на {branch or 'отдельном коммите'}, а ветка изменения —"
                f" {state.branch}: перенос — последний коммит ветки изменения"
            )
    moving = {rel for rel, _ in plan.moves}
    for link in mapdoc.gone(model):
        rel = link.to_path
        if link.to_world != "ASIS":
            plan.reasons.append(f"в «Уходят» ссылка ведёт не в md/ASIS: {link.raw}")
        elif rel in moving:
            plan.reasons.append(
                f"документ и уходит, и лежит в «как будет»: md/TOBE/{rel} — оставить одно"
            )
        elif (root / "md" / "ASIS" / rel).is_file():
            plan.removes.append(rel)
        else:
            plan.absent.append(rel)
    errors = [e for e in model.errors if e.startswith("md/TOBE/")]
    if errors:
        plan.reasons.append(
            f"в md/TOBE ошибок разбора: {len(errors)}; первая — {errors[0]}"
        )
    broken = where.broken_after(model)
    plan.reasons += [f"после переноса без цели: {text}" for text in broken]
    return plan


def land_apply(root: Path, plan: Plan) -> None:
    """Перенос по плану: файлы md/TOBE — в md/ASIS, уходящие — удалить, md/TOBE — очистить до .gitkeep."""
    tobe, asis = root / "md" / "TOBE", root / "md" / "ASIS"
    for rel, _ in plan.moves:
        (asis / rel).parent.mkdir(parents=True, exist_ok=True)
        os.replace(tobe / rel, asis / rel)
    for rel in plan.removes:
        (asis / rel).unlink()
        folder = (asis / rel).parent
        while folder != asis and not any(folder.iterdir()):  # опустевшая папка типа
            folder.rmdir()
            folder = folder.parent
    for rel in plan.service:
        (tobe / rel).unlink()
    folders = [p for p in tobe.rglob("*") if p.is_dir()]
    for folder in sorted(folders, key=lambda p: -len(p.parts)):
        if not any(folder.iterdir()):
            folder.rmdir()
    (tobe / ".gitkeep").touch()


def run_check(root: Path) -> tuple[int, list[str]] | None:
    """Проверка карты соседним check.py: (код выхода, непустые строки вывода); None — check.py рядом нет."""
    if not CHECK.is_file():
        return None
    try:
        res = subprocess.run(
            [sys.executable, str(CHECK), "--root", str(root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return -1, [f"check.py не отработал: {error}"]
    text = res.stdout if res.stdout.strip() else res.stderr
    return res.returncode, [line for line in text.splitlines() if line.strip()]


def cmd_land(root: Path, yes: bool, use_git: bool) -> tuple[list[str], int]:
    state = state_of(root)
    plan = land_plan(state, use_git)
    new = [rel for rel, old in plan.moves if not old]
    out = [f"перенос «{state.title}» в «как есть»:"]
    out += [
        f"  {'изменит' if old else 'добавит'}: md/ASIS/{rel}" for rel, old in plan.moves
    ]
    out += [f"  удалит из «как есть»: md/ASIS/{rel}" for rel in plan.removes]
    out += [f"  уходящего уже нет в «как есть»: md/ASIS/{rel}" for rel in plan.absent]
    out += [f"  удалит из md/TOBE: {rel}" for rel in plan.service]
    out.append(
        f"итого: в md/ASIS переедет {len(plan.moves)} — изменённых"
        f" {len(plan.moves) - len(new)}, новых {len(new)}; уйдёт из md/ASIS"
        f" {len(plan.removes)}; в md/TOBE останется .gitkeep"
    )
    if plan.reasons:
        shown = plan.reasons[:REASON_LINES]
        if len(plan.reasons) > len(shown):
            shown.append(f"и ещё причин: {len(plan.reasons) - len(shown)}")
        return out + [f"нельзя: {text}" for text in shown], 1
    if not yes:
        return [*out, "ничего не изменено: чтобы перенести — тот же вызов с --yes"], 0
    land_apply(root, plan)
    fresh = mapdoc.load(root)
    left = [doc.path for doc in fresh.docs.values() if doc.world == "TOBE"]
    found = mapdoc.links(fresh, "ASIS")
    broken = [ln for ln in found if ln.problem]
    code = 3 if broken or left else 0
    empty = "md/TOBE пуст" if not left else f"в md/TOBE осталось документов {len(left)}"
    out.append(
        f"перенесено: {empty}, ссылок md в «как есть» {len(found)},"
        f" без цели {len(broken)}; ссылки при переносе не правились"
    )
    out += [f"  осталось в md/TOBE: md/{path}" for path in left]
    out += [
        f"  без цели: md/{ln.doc}:{ln.line} · {ln.raw} — {ln.problem}" for ln in broken
    ]
    result = run_check(root)
    if result is None:
        out.append("check.py рядом нет: проверка после переноса не звалась")
    else:
        status, lines = result
        # итог ошибок у check.py — строка «ошибок: N»; за ней идут предупреждения о словах: здесь они
        # не нужны. Чисто — только итог; ошибки — первые строки и итог
        total = next((n for n, x in enumerate(lines) if x.startswith("ошибок: ")), -1)
        lines = lines[: total + 1] if total >= 0 else lines
        shown = lines[-1:] if status == 0 else lines
        if len(shown) > CHECK_LINES:
            cut = len(shown) - CHECK_LINES
            more = f"… ещё строк {cut}: {TOOL}check.py --root <карта>"
            shown = [*shown[: CHECK_LINES - 1], more, shown[-1]]
        out.append(f"check.py после переноса: код {status}")
        out += [f"  {line}" for line in shown]
        code = code or (0 if status == 0 else 3)
    fix = "" if code == 0 else "поправить названное выше, "
    out.append(
        f"дальше: {fix}сверить перенесённые документы с кодом и принять суммы"
        f" ({TOOL}check.py --accept), собрать страницы и оглавления"
        f" ({TOOL}build.py), закоммитить — это последний коммит ветки; затем PR"
        " и слияние"
    )
    return out, code


# ─── rm ────────────────────────────────────────────────────────────────────────────────────────────


def cmd_rm(root: Path, spec: str) -> list[str]:
    """Удаляет один документ карты и называет ссылки md, которые остались без цели."""
    world, rel, _ = doc_path(spec)
    if not world:
        raise Usage(
            "назови мир документа: md/ASIS/… или md/TOBE/… — удаление не угадывает"
        )
    path = root / "md" / world / rel
    if not rel.endswith(".md") or not path.is_file():
        raise Fail(f"документа нет: md/{world}/{rel}")
    model = mapdoc.load(root)

    def made(doc: mapdoc.Doc) -> bool:
        return bool(doc.type) and mapdoc.TYPE[doc.type].generated

    doc = model.docs.get(f"{world}/{rel}")
    if doc is not None and made(doc):
        raise Fail(
            f"md/{world}/{rel} собирает сборщик: он же его и уберёт — {TOOL}build.py"
        )
    if (world, rel) == ("TOBE", "change.md"):
        left = [
            d.path
            for d in model.docs.values()
            if d.world == "TOBE" and d.rel != "change.md" and not made(d)
        ]
        if left:
            raise Fail(
                f"change.md удаляется последним: в md/TOBE ещё документов {len(left)}"
                f" — сначала их; сделанное изменение переносит {TOOL}change.py land"
            )
    path.unlink()
    base = root / "md" / world
    folder = path.parent
    while folder != base and not any(folder.iterdir()):  # опустевшая папка типа
        folder.rmdir()
        folder = folder.parent
    if world == "TOBE" and not any(base.iterdir()):
        (base / ".gitkeep").touch()
    fresh = mapdoc.load(root)
    broken = [
        link
        for other in fresh.docs.values()
        if not made(other)
        for link in other.links
        if link.problem and link.scope == mapdoc.IN_MAP and link.to_path == rel
    ]
    out = [f"удалён: md/{world}/{rel}"]
    if broken:
        out.append(f"без цели остались ссылки — {len(broken)}: поправить через Edit")
        out += [f"  md/{link.doc}:{link.line} · {link.raw}" for link in broken]
    else:
        out.append("ссылок md без цели не осталось")
    if world == "TOBE" and f"ASIS/{rel}" in fresh.docs:
        out.append(
            f"«как будет» снова читает md/ASIS/{rel}; стоит документ в «Документы:»"
            " блока — убрать его и оттуда"
        )
    out.append(f"страницы и оглавления — {TOOL}build.py")
    return out


# ─── refs ──────────────────────────────────────────────────────────────────────────────────────────


def who(model: mapdoc.Model, link: mapdoc.Link) -> str:
    """Кто ссылается — словами: «шаг «Списывает деньги» · срез «orders · Создание заказа»»."""
    doc, part = mapdoc.source(model, link)
    name = f"{doc.type or 'документ'} «{doc.title}»"
    if part is None:
        return name
    # у постоянного раздела вид совпадает с заголовком: «Уходят» — просто раздел
    kind = "раздел" if part.kind in ("", part.title) else part.kind
    return f"{kind} «{part.title}» · {name}"


def ref_line(model: mapdoc.Model, link: mapdoc.Link, aim: bool = False) -> str:
    """Строка «кто ссылается»: вид связи, кто, место; у указателя — ещё поле или строка таблицы."""
    place = f"md/{link.doc}{'#' + link.anchor if link.anchor else ''}:{link.line}"
    parts = [link.kind, who(model, link), place]
    if link.kind == mapdoc.POINTER:
        parts.append(mapdoc.where(link))
    text = " · ".join(parts)
    return f"  {text} → #{link.to_anchor}" if aim and link.to_anchor else f"  {text}"


def by_kind(found: list[mapdoc.Link]) -> list[mapdoc.Link]:
    return sorted(found, key=lambda ln: KIND_ORDER.index(ln.kind))


def cmd_refs(root: Path, spec: str, tobe: bool) -> list[str]:
    model = mapdoc.load(root)
    named, rel, anchor = doc_path(spec)
    world = "TOBE" if tobe or named == "TOBE" else "ASIS"
    if named == "TOBE" and not tobe:
        doc = model.docs.get(f"TOBE/{rel}")
    else:  # в мире «как будет» уходящий документ тоже находится: видно, кто на него ещё ссылается
        doc = mapdoc.view(model, world).get(rel) or model.docs.get(f"ASIS/{rel}")
    if doc is None:
        raise Fail(f"документа нет в карте: {spec}")
    if anchor and anchor not in doc.anchors():
        raise Fail(f"якоря #{anchor} нет в md/{doc.path}")
    part = doc.section(anchor)
    name = f"{doc.type or 'документ'} «{doc.title}»"
    if part:
        name = f"{part.kind or 'раздел'} «{part.title}» · {name}"
    out = [f"md/{doc.path}{'#' + anchor if anchor else ''} · {name}"]
    touched: set[str] = set()  # документы, которые заденет правка

    direct = by_kind(mapdoc.refs(model, rel, anchor or None, world))
    out.append(f"ссылаются напрямую: {len(direct)}")
    out += [ref_line(model, link, aim=not anchor) for link in direct]
    whole = by_kind(mapdoc.refs(model, rel, "", world)) if anchor else []
    if whole:
        out.append(f"ссылаются на документ целиком: {len(whole)}")
        out += [ref_line(model, link) for link in whole]
    touched |= {link.doc for link in direct + whole}

    calls = [] if anchor else [c for c in mapdoc.callers(model, rel, world) if c.via]
    if calls:
        out.append(f"зовут через связь: {len(calls)}")
    for call in calls:
        via = mapdoc.view(model, world)[call.via]
        out.append(
            f"{ref_line(model, call.link)} · через md/{via.path}#{call.via_anchor}"
        )
        touched |= {call.link.doc, via.path}

    taking = mapdoc.doc_processes(model, rel, anchor or None, world)
    out.append(f"проходят процессы: {len(taking)}")
    for one in taking:
        proc = mapdoc.process(model, one.process, world)
        numbers = ", ".join(f"{a.number} {a.id}" for a in one.arrows) or "нет"
        out.append(f"  «{one.title}» · md/{proc.doc} · стрелки: {numbers}")
        touched.add(proc.doc)
        # шаги процесса, которые проходят через документ: (документ шага, якорь) → чем связаны
        steps: dict[tuple[str, str], list[str]] = {}
        for link in one.steps:
            steps.setdefault((link.doc, link.anchor), []).append(link.kind)
        inside = {(ln.to_path, ln.to_anchor) for a in proc.arrows for ln in a.inside}
        for call in calls:
            src = model.docs[call.link.doc]
            in_slice = src.type == "срез" and src.name == proc.key
            if in_slice or (src.rel, call.link.anchor) in inside:
                key = (call.link.doc, call.link.anchor)
                steps.setdefault(key, []).append("зовёт через связь")
        for arrow in one.arrows:
            for link in arrow.inside:
                aim = mapdoc.target(model, link, world)
                if aim is not None:
                    key = (aim.path, link.to_anchor)
                    steps.setdefault(key, []).append(f"стрелка {arrow.number}")
        for (path, at), how in steps.items():
            src = model.docs[path]
            sec = src.section(at)
            what = f"{sec.kind or 'раздел'} «{sec.title}»" if sec else f"«{src.title}»"
            owner = f" · {src.service}" if src.service else ""
            links = ", ".join(dict.fromkeys(how))
            out.append(
                f"    {what}{owner} · md/{path}{'#' + at if at else ''} · {links}"
            )
            touched.add(path)

    touched.discard(doc.path)
    out.append(f"правка заденет: документов {len(touched)}, процессов {len(taking)}")
    if doc.world == "ASIS" and f"TOBE/{rel}" in model.docs:
        out.append(f"в идущем изменении документ меняется: md/TOBE/{rel}")
    elif doc.world == "ASIS" and rel in {ln.to_path for ln in mapdoc.gone(model)}:
        out.append("в идущем изменении документ уходит: «Уходят» в md/TOBE/change.md")
    elif doc.world == "TOBE" and mapdoc.tobe_kind(model, doc) == "новый":
        out.append("документ новый: в «как есть» его ещё нет")
    return out


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="change.py",
        description="Команды изменения. Подробности и примеры — в шапке файла.",
    )
    root_help = "корень карты: папка с project/ и md/; без флага — карта репо"
    parser.add_argument("--root", help=root_help)
    # --root можно писать и после команды: у команды он не затирает написанное до неё
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS, help=root_help)
    no_git = argparse.ArgumentParser(add_help=False)
    no_git.add_argument("--no-git", action="store_true", help="не звать git вовсе")
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="команда")

    one = sub.add_parser("start", parents=[common, no_git], help="начать изменение")
    one.add_argument("name", help="имя ветки латиницей: change/<имя>")
    one.add_argument("title", help="название изменения словами решающего")
    one.add_argument("theme", help="тема задачи бэклога: _backlog/<тема>/README.md")
    one.add_argument("--small", action="store_true", help="«Размер: маленькое»")

    one = sub.add_parser("tobe", parents=[common], help="копия документа в md/TOBE")
    one.add_argument("doc", help="документ «как есть»: md/ASIS/…")

    one = sub.add_parser("new", parents=[common], help="заготовка нового документа")
    one.add_argument(
        "type", help="тип: метод, связь, «фоновая работа»… или имя шаблона"
    )
    one.add_argument("parts", nargs="+", help="части пути: обычно <сервис> <имя>")

    one = sub.add_parser("block", parents=[common], help="заготовка блока работ")
    one.add_argument("number", help="номер блока: 3 или b3")
    one.add_argument("title", help="название: «<сервис>: <что делает блок>»")

    one = sub.add_parser("block-done", parents=[common], help="блок сделан")
    one.add_argument("block", help="блок: b2")
    one.add_argument("--commits", required=True, help="хеши коммитов блока")
    one.add_argument("--summary", required=True, help="чем доказано «Готово, когда»")
    one.add_argument(
        "--no-code",
        action="store_true",
        help="не сверять ссылки «Код:» документов блока с кодом",
    )

    one = sub.add_parser("approve", parents=[common], help="«да» решающего на описание")
    one.add_argument("--commit", required=True, help="коммит показанного описания")
    one.add_argument("--words", required=True, help="слова решающего дословно")

    one = sub.add_parser("land", parents=[common, no_git], help="перенос в «как есть»")
    one.add_argument("--yes", action="store_true", help="перенести, а не показать")

    one = sub.add_parser("rm", parents=[common], help="удалить документ карты")
    one.add_argument("doc", help="документ: md/ASIS/… или md/TOBE/…")

    one = sub.add_parser("refs", parents=[common], help="кто ссылается, кого заденет")
    one.add_argument("doc", help="документ или раздел: md/ASIS/…[#якорь]")
    one.add_argument("--tobe", action="store_true", help="смотреть в мире «как будет»")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = arguments().parse_args(argv)
    root = Path(args.root or mapdoc.default_root()).resolve()
    code = 0
    try:
        if args.cmd == "start":
            use_git = not args.no_git
            out = cmd_start(
                root, args.name, args.title, args.theme, args.small, use_git
            )
        elif args.cmd == "tobe":
            out = cmd_tobe(root, args.doc)
        elif args.cmd == "new":
            out = cmd_new(root, args.type, args.parts)
        elif args.cmd == "block":
            out = cmd_block(root, args.number, args.title)
        elif args.cmd == "block-done":
            out = cmd_block_done(
                root, args.block, args.commits, args.summary, args.no_code
            )
        elif args.cmd == "rm":
            out = cmd_rm(root, args.doc)
        elif args.cmd == "approve":
            out = cmd_approve(root, args.commit, args.words)
        elif args.cmd == "land":
            out, code = cmd_land(root, args.yes, not args.no_git)
        else:
            out = cmd_refs(root, args.doc, args.tobe)
    except Fail as error:
        print(f"нельзя: {error}")
        return 1
    except (Usage, mapdoc.MapError, where.StateError, OSError) as error:
        print(f"change: {error}", file=sys.stderr)
        return 2
    print("\n".join(out))
    return code


if __name__ == "__main__":
    sys.exit(main())
