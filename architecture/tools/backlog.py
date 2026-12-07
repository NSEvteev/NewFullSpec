"""Бэклог: единая папка задач и требований — список, новая задача, сколько осталось решить, проверка, готовность
к /dev, в работу, удалить, разовый перенос старого вида.

Зачем. Задача — папка <тема>/ в папке бэклога: README.md — сама задача, objects/<ресурс>.md — её объекты, mockups/ —
макеты; ещё раздел в списке CLAUDE.md. Руками одно из мест забывается, а «сколько осталось решить» и «готова ли
задача к /dev» по тексту глазами не посчитать. Скрипт держит места вместе и считает остаток и готовность по самим
README.md и объектам, поэтому отдельного поля статуса, которое разойдётся с текстом, нет.

Кто зовёт. Скилл /backlog; /dev — ready перед /dev-start; change.py start и where.py --gate start — ту же проверку
готовности как библиотеку (ready, ready_reasons), change.py start ещё ставит задаче «в работе: ветка …» (take);
/dev-deliver — после переноса «как будет» в «как есть» удаляет задачу (drop). Из корня репо:

  python architecture/tools/backlog.py
      нумерованный список задач с остатком
  python architecture/tools/backlog.py new <тема> "<название>" [--later <тема родителя>]
      папка <тема>/, её README.md из шаблона, раздел списка; --later — короткая задача «потом»: README.md
      с «Вид: короткая» и разделами «Откуда», «Что надо будет сделать»
  python architecture/tools/backlog.py status <номер|тема>
      шаги с отметками, что будет на следующих, вопросы к решающему; пройдены все шаги, кроме последнего, —
      ещё что держит готовность к /dev
  python architecture/tools/backlog.py check [<номер|тема>]
      места сходятся: раздел списка и папка с README.md, старых promt-*.md и разделов старого вида нет;
      незаполненное, битые ссылки, объекты задачи не по формату; новые строки без цитаты и пометки (кроме
      objects/ — там пометки, а не цитаты — и CHECK.md)
  python architecture/tools/backlog.py ready <номер|тема>
      готова ли задача к /dev: код 0 — готова; 1 — нет, по строке на причину (что проверяется — ниже)
  python architecture/tools/backlog.py take <номер|тема> <ветка>
      в списке — «в работе: ветка …»
  python architecture/tools/backlog.py drop <тема> [--force] [--ignore-links]
      удалить задачу: раздел списка и папку; только по теме: номер сдвигается. Незакоммиченные правки —
      только с --force. Ссылки md на папку задачи из других задач бэклога и из документов карты
      <корень карты>/md/ASIS и md/TOBE — называет файлом и строкой и не удаляет; удалить всё равно, оставив их
      битыми, — --ignore-links. Пока идёт изменение, на задачу ссылается md/TOBE/change.md: задача удаляется
      после переноса
  python architecture/tools/backlog.py migrate
      разовый перенос старого вида: promt-<тема>.md и папка <тема>/ → <тема>/README.md (разделы промта как
      есть, «# Задача: X» → «# X», папка с материалами остаётся); promt-tobe-<тема>.md и tobe-<тема>/ →
      <тема>/README.md, приставка tobe- уходит, а промт без «## Что хотим» (не дополненный до полного)
      получает «Вид: короткая»; ссылки md во всех md папки бэклога, CLAUDE.md тоже, — на новые пути, разделы
      списка — на <тема>/README.md. Печатает, что перенесла; не коммитит
  python architecture/tools/backlog.py --selftest
      самопроверка во временной папке
  … --root <корень карты>   другая карта: папка с project/ и md/; корень репо — папка над ней; без флага —
                            карта репо

Что читает. Папку бэклога (ключ backlog в project/settings.yaml карты; нет ключа — _backlog от корня репо), её
CLAUDE.md, README.md и все md папок задач, git diff HEAD — какие строки новые; drop — ещё документы карты через
mapdoc.py. Ссылка для drop — ссылка md [текст](путь), путь которой ведёт в папку задачи; имя файла словами
или в кавычках — не ссылка: так пишут «задача сделана». Вопросы к решающему — пометки (открыто)
и (не согласовано) в README.md и всех md папки задачи: набор файлов и пометки читает mapdoc.py
(requirement_files, requirement_marks) — так же, как where.py, check.py и сборщик страниц. Шаблоны новой
задачи — .claude/skills/backlog/templates/ репо, в котором лежит этот инструмент: task.md, task-later.md,
list-head.md, list-item.md (object.md — объект задачи, его кладёт /backlog).

Что пишет. new, take, drop, migrate — файлы бэклога, drop ещё и индекс git; остальные команды ничего не пишут.
Не коммитит.

Задача. README.md полной задачи: заголовок «# <Название>», слова решающего, разделы «Что хотим», «Кто и что
должен уметь», «Объекты», «Критерии приёмки», «Что потянет за собой», «Не будет», «Макет», «Что есть в системе»,
«Откуда начинать». «Объекты» — пункт на файл objects/<ресурс>.md со ссылкой на него или строка «нет — <почему>».
«Что потянет за собой» — пункты «**TODO:** <что> — [<тема>](../<тема>/README.md)» или слово «ничего». Короткая
задача — строка «Вид: короткая» под заголовком и разделы «Откуда», «Что надо будет сделать».

Объект задачи — objects/<ресурс>.md: «# <ресурс>» (имя файла), первый абзац, поля «Сервис:», «Карта:» (ссылка
на документ объекта «как есть» — файл должен быть — или «новый»), «Хранилище:»; разделы «## Свойства» — пункт
«`<имя>` — <что это>. Задаёт: … Значения: …», перечень — значения в «…»; «## Переходы» — «нет» или пункты
«`<свойство>`: «<из>» → «<в>» — <действие> — <кто может>» по свойству с перечнем и его значениям; «## Действия» —
первыми и по порядку создать, список, один, изменить, удалить, потом вложенные, строка «<глагол> —
`<МЕТОД> /<путь>` — <кто может> — <решение>», решение — «сейчас», «**TODO:** <что> — [<тема>](../../<тема>/README.md)»
или «не будет — <почему>»; «## Где видно» — ссылки на экраны или «нет». Пометки (открыто), (не согласовано)
перед пунктом разбору не мешают. Места вида <…> с русским словом внутри — не заполнено.

Готовность к /dev (ready). Не готова, если: README.md нет; задача короткая; нет раздела или он пуст;
есть «<заполнить: …>»; в «Что потянет за собой» пункт без **TODO:**; в README.md или любом md папки задачи
стоит (открыто) или (не согласовано); «Объекты» не совпадает с файлами objects/; объект не по формату выше;
**TODO:** в любом md папки задачи без ссылки на существующую задачу бэклога (<папка бэклога>/<тема>/README.md);
ссылка на макет (путь через mockups/) ведёт в никуда. Ссылки, **TODO:** и «<заполнить: …>» в `коде` и в оградах
``` — слова о них, а не они: не смотрятся.

Шаги задачи (status; раздел заполнен, в нём нет вопросов — шаг пройден; заполнить — значит убрать
«<заполнить: …>»):
  1 Записать — «Что хотим» (у короткой — «Что надо будет сделать»); 2 Кто и что — «Кто и что должен уметь»,
  «Критерии приёмки»; 3 Объекты — раздел «Объекты», а файлы objects/ в порядке: совпадают с ним, по формату,
  без вопросов; 4 Что потянет за собой — раздел с тем же именем; 5 Макет — раздел «Макет»; 6 Готово к /dev —
  шаги 1–5 пройдены и ready не называет причин. Запись вопросы не держат: «Что хотим» с пометкой всё равно
  записано. Текущий — первый непройденный.

Коды выхода: 0 — готово (предупреждения check код не меняют; ready — задача готова); 1 — ошибка задачи,
расхождение мест, задача не готова к /dev; 2 — ошибка вызова.

Чего не делает. Не решает за решающего: остаток считает, пометки не снимает, решений у действий не ставит.
Строки «без цитаты и пометки» — подсказка для глаз, а не приговор: факт из кода в требованиях тоже попадёт
в этот список. Смысл объекта — верны ли свойства и решения — не проверяет: только вид и полноту.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapdoc  # noqa: E402

# Шаблоны новой задачи лежат в скилле /backlog того репо, где лежит инструмент.
TEMPLATES = (
    mapdoc.default_root().parent / ".claude" / "skills" / "backlog" / "templates"
)
DEFAULT_DIR = "_backlog"
LIST_FILE = "CLAUDE.md"
README = "README.md"  # задача: <тема>/README.md
OBJECTS = "objects"  # объекты задачи: <тема>/objects/<ресурс>.md
CHECK_FILE = (
    "CHECK.md"  # проверка, которой надо ждать: команды и числа, а не требования
)
THEME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
# Раздел задачи в списке: «### <название> → [`<тема>/README.md`](<тема>/README.md)».
HEAD_RE = re.compile(r"^### (.+?) → \[[^\]]*\]\(([a-z0-9][a-z0-9-]*)/README\.md\)")
# Он же старого вида: «### <название> → [`promt-<тема>.md`](promt-<тема>.md), материалы — [`<тема>/`](<тема>/)».
OLD_HEAD_RE = re.compile(
    r"^### (.+?) → \[`promt-([a-z0-9-]+)\.md`\]\(promt-[a-z0-9-]+\.md\)"
    r"(?:, материалы — \[[^\]]*\]\([^)]*\))?"
)
OLD_PROMT = "promt-"  # старый вид задачи: promt-<тема>.md рядом с папкой <тема>/
OLD_LATER = (
    "tobe-"  # старый вид короткой задачи: promt-tobe-<тема>.md и папка tobe-<тема>/
)
BLANK = "<заполнить"
SHORT_RE = re.compile(r"^Вид:\s*короткая\.?\s*$")
TITLE_LIMIT = 90  # сколько знаков пункта показывать в списке вопросов
TODO = "**TODO:**"
# Разделы README.md полной задачи — все обязательны для готовности к /dev.
SECTIONS = (
    "Что хотим",
    "Кто и что должен уметь",
    "Объекты",
    "Критерии приёмки",
    "Что потянет за собой",
    "Не будет",
    "Макет",
    "Что есть в системе",
    "Откуда начинать",
)
OBJECTS_STEP = "Объекты"
# Шаги: название, разделы README.md (любой набор из списка заполнен — шаг пройден), что будет на шаге.
STEPS = (
    (
        "Записать",
        (("Что хотим",), ("Что надо будет сделать",)),
        "слова решающего дословно: папка, README.md, строка в списке",
    ),
    (
        "Кто и что",
        (("Кто и что должен уметь", "Критерии приёмки"),),
        "кто пользователь, что он должен уметь, как поймём, что готово; не знаешь, что хочешь,"
        " — предложу решение целиком",
    ),
    (
        OBJECTS_STEP,
        ((OBJECTS_STEP,),),
        "объекты задачи из карты и новые: свойства, значения, переходы, пять действий — у каждого"
        " решение: сейчас, **TODO:** на задачу бэклога или не будет",
    ),
    (
        "Что потянет за собой",
        (("Что потянет за собой",),),
        "что понадобится следом: сейчас — в требования, потом — **TODO:** на короткую задачу",
    ),
    (
        "Макет",
        (("Макет",),),
        "есть экран — макет до кода, по экрану за раз; нет экрана — пропускаем",
    ),
    (
        "Готово к /dev",
        (),
        "все разделы заполнены, вопросов нет, объекты и **TODO:** в порядке — можно брать в работу",
    ),
)
# Разделы, где нет требований: факты и как начать. Строки из них страховка не показывает.
# «Объекты» — оглавление файлов objects/, а не требование: пометки стоят в самих объектах.
NOT_REQUIREMENTS = (
    "Что есть в системе",
    "Откуда начинать",
    "Что делали",
    "Откуда",
    "Объекты",
)
# Ответ «шаг не нужен» и служебная разметка — не требование.
SERVICE_LINES = ("<!--", "|", "не нуж", "ничего")
# Прежние написания пометок: без пометки значит согласовано, вместо (предложено) — (не согласовано).
OLD_MARK_RE = re.compile(r"(?<![«*`])(\((?:решено|предложено)\)|✅)")
# Решила сессия сама, человеку не видно: пометка есть, вопросом она не считается.
RECOMMENDED_RE = re.compile(r"(?<![«*`])\(по рекомендации\)")
# Цитата решающего: с датой, «выбрал «…»», «кто: «…»» или фраза от трёх слов. Короткие кавычки — это надпись
# на экране.
QUOTE_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}[^«]*«|выбрал[аи]? «|:\s*«|«[^»]*\s[^»]*\s[^»]*»"
)
LINK_RE = re.compile(r"\]\(([^)#\s]+)")
# Ссылка md целиком: текст, путь с якорем — для переноса старого вида.
FULL_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
CODE_RE = re.compile(r"`[^`]*`")
LIST_MARK_RE = re.compile(r"^(?:[-*+]|\d+\.)\s+")
ITEM_RE = re.compile(r"^[-*+]\s+")
NESTED_RE = re.compile(r"^\s+(?:[-*+]|\d+\.)\s")
# Пометки перед пунктом: разбору вида пункта они не мешают.
LEADING_MARK_RE = re.compile(r"^(?:\((?:открыто|не согласовано|по рекомендации)\)\s*)+")
# Объект задачи.
OBJECT_FIELDS = ("Сервис", "Карта", "Хранилище")
OBJECT_SECTIONS = ("Свойства", "Переходы", "Действия", "Где видно")
ACTIONS = ("создать", "список", "один", "изменить", "удалить")
FIELD_RE = re.compile(r"^([А-ЯЁ][а-яё]*):\s*(.*)$")
PROPERTY_RE = re.compile(r"^`([^`]+)`\s+—\s+(.+)$")
TRANSITION_RE = re.compile(
    r"^`([^`]+)`:\s*«([^«»]+)»\s*→\s*«([^«»]+)»\s+—\s+(.+?)\s+—\s+(.+)$"
)
REQUEST_RE = re.compile(r"`(?:GET|POST|PUT|PATCH|DELETE) /[^`]*`")
ENUM_RE = re.compile(r"«([^«»]+)»")
PLACEHOLDER_RE = re.compile(r"<[а-яёА-ЯЁ][^<>]*>")
NEW_IN_MAP = "новый"  # «Карта:» объекта, которого в карте ещё нет
DECISION = (
    "решение — «сейчас», «**TODO:** <что> — [<тема>](../../<тема>/README.md)» или"
    " «не будет — <почему>»"
)


class Fail(Exception):
    """Ошибка, которую должен увидеть человек; код выхода 1."""


def backlog_dir(root: Path) -> Path:
    """Папка бэклога: ключ backlog настроек карты с корнем root — путь от корня репо; нет ключа — _backlog."""
    settings = root / "project" / "settings.yaml"
    if settings.is_file():
        data = yaml.safe_load(settings.read_text(encoding="utf-8-sig")) or {}
        if isinstance(data, dict) and data.get("backlog"):
            return root.parent / str(data["backlog"])
    return root.parent / DEFAULT_DIR


def template(name: str, values: dict[str, str]) -> str:
    """Шаблон без его комментария-подсказки, с подставленными значениями."""
    path = TEMPLATES / name
    if not path.is_file():
        raise Fail(f"шаблона {path} нет")
    text = re.sub(r"\A<!--.*?-->\s*", "", path.read_text(encoding="utf-8"), flags=re.S)
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def show(path: Path, repo: Path) -> str:
    """Путь для человека: от корня репо, а вне репо — как есть."""
    try:
        return path.relative_to(repo).as_posix()
    except ValueError:
        return path.as_posix()


def read_md(path: Path) -> list[str]:
    """Строки md бэклога: без BOM, переводы строк — \\n; ограды ``` вырезаны в пустые строки (номера строк
    сохраняются)."""
    raw = path.read_bytes().decode("utf-8-sig", errors="replace")
    out, fence = [], False
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
            out.append("")
            continue
        out.append("" if fence else line)
    return out


def no_code(line: str) -> str:
    """Та же строка той же длины, где `код` закрыт пробелами: ссылки и **TODO:** в коде — слова, а не дело."""
    return CODE_RE.sub(lambda m: " " * len(m.group(0)), line)


def read_list(folder: Path) -> tuple[list[str], list[dict]]:
    """Строки CLAUDE.md и задачи в порядке файла: тема, название, границы раздела. Порядок значит только
    порядок показа."""
    path = folder / LIST_FILE
    lines = []
    if path.is_file():
        lines = path.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    heads = [(i, HEAD_RE.match(line)) for i, line in enumerate(lines)]
    heads = [(i, found) for i, found in heads if found]
    items = []
    for k, (i, found) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        items.append(
            {
                "theme": found.group(2),
                "title": found.group(1),
                "start": i,
                "end": end,
                "body": lines[i + 1 : end],
            }
        )
    return lines, items


def field(body: list[str], name: str) -> str:
    """Значение пункта «- **Имя.** …» раздела списка."""
    prefix = f"- **{name}.**"
    return next(
        (line[len(prefix) :].strip() for line in body if line.startswith(prefix)), ""
    )


def theme_of(ref: str) -> str:
    """Тема из того, как её назвали: «тема», «тема/», «тема/README.md»."""
    return re.sub(r"/(?:README\.md)?$", "", ref.replace("\\", "/").strip())


def resolve(folder: Path, ref: str) -> dict:
    """Задача по номеру из показанного списка или по теме."""
    _, items = read_list(folder)
    if ref.isdigit():
        if not 1 <= int(ref) <= len(items):
            raise Fail(f"задачи с номером {ref} нет: в списке {len(items)}")
        return items[int(ref) - 1]
    theme = theme_of(ref)
    found = next((x for x in items if x["theme"] == theme), None)
    if not found:
        raise Fail(f"задачи «{ref}» нет в списке {LIST_FILE}")
    return found


def task_files(folder: Path, theme: str) -> list[Path]:
    """Документы задачи: README.md и все md её папки — тот же набор, что у требований изменения."""
    return mapdoc.requirement_files(folder / theme / README)


def object_files(task: Path) -> list[Path]:
    """Файлы объектов задачи: objects/*.md, по имени."""
    folder = task / OBJECTS
    return sorted(folder.glob("*.md")) if folder.is_dir() else []


def split_doc(lines: list[str]) -> tuple[tuple[int, str] | None, list, dict]:
    """Документ по частям: (номер строки и текст заголовка «# …», строки до первого «## », разделы «## …» —
    имя → (номер строки заголовка, строки раздела)). Строка — (номер с единицы, текст). Повтор раздела
    дописывается в первый."""
    title, top, secs = None, [], {}
    current = None
    for no, line in enumerate(lines, 1):
        if line.startswith("## "):
            current = secs.setdefault(line[3:].strip(), (no, []))[1]
            continue
        if line.startswith("# ") and title is None and current is None:
            title = (no, line[2:].strip())
            continue
        (top if current is None else current).append((no, line))
    return title, top, secs


def sections(path: Path) -> dict[str, str]:
    """Разделы README.md: заголовок «## …» → текст."""
    _, _, secs = split_doc(read_md(path))
    return {
        name: "\n".join(line for _, line in body) + "\n"
        for name, (_, body) in secs.items()
    }


def plain(body: list[tuple[int, str]]) -> str:
    """Текст раздела одной строкой."""
    return " ".join(line.strip() for _, line in body if line.strip())


def list_items(body: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Пункты верхнего уровня: (номер строки, текст без маркера и пометок перед ним); продолжение пункта
    с отступом дописывается к нему, вложенные пункты — варианты и пояснения — не пункты."""
    out: list[list] = []
    for no, line in body:
        if ITEM_RE.match(line):
            out.append([no, ITEM_RE.sub("", line).strip()])
        elif (
            line.strip()
            and line[:1] in (" ", "\t")
            and out
            and not NESTED_RE.match(line)
        ):
            out[-1][1] += " " + line.strip()
    return [(no, LEADING_MARK_RE.sub("", text)) for no, text in out]


def is_short(readme: Path) -> bool:
    """Короткая задача «потом»: строка «Вид: короткая» до первого раздела."""
    if not readme.is_file():
        return False
    _, top, _ = split_doc(read_md(readme))
    return any(SHORT_RE.match(line.strip()) for _, line in top)


def filled(text: str | None) -> bool:
    return bool(text and text.strip()) and BLANK not in text


def target_path(path: Path, target: str, repo: Path) -> Path | None:
    """Куда ведёт путь ссылки из файла path: от корня репо для «/…», иначе от папки файла; адрес в сети — None."""
    if target.startswith(("http:", "https:", "mailto:")):
        return None
    if target.startswith("/"):
        return Path(os.path.normpath(repo / target.lstrip("/")))
    return Path(os.path.normpath(path.parent / target))


# ─── готовность к /dev ─────────────────────────────────────────────────────────────────────────────


def todo_problems(path: Path, folder: Path, repo: Path) -> list[str]:
    """Пункты **TODO:** файла без ссылки на существующую задачу бэклога: отложенное должно куда-то вести."""
    rel, out = show(path, repo), []
    for no, line in enumerate(read_md(path), 1):
        masked = no_code(line)
        if TODO not in masked:
            continue
        targets = LINK_RE.findall(masked)
        if not targets:
            out.append(
                f"{rel}:{no} — **TODO:** без ссылки на задачу бэклога:"
                f" {line.strip()[:70]}"
            )
            continue
        verdicts = [todo_target(path, target, folder, repo) for target in targets]
        if "" not in verdicts:
            out.append(f"{rel}:{no} — **TODO:** {verdicts[0]}")
    return out


def todo_target(path: Path, target: str, folder: Path, repo: Path) -> str:
    """Ведёт ли ссылка на задачу бэклога, которая есть: "" — да; иначе — что не так."""
    dest = target_path(path, target, repo)
    if dest is not None and dest.is_dir():
        dest = dest / README
    if (
        dest is None
        or dest.name != README
        or dest.resolve().parent.parent != folder.resolve()
    ):
        return f"ведёт не на задачу бэклога (<тема>/README.md): {target}"
    if not dest.is_file():
        return f"ведёт на задачу, которой нет: {target}"
    return ""


def mockup_problems(path: Path, repo: Path) -> list[str]:
    """Ссылки на макеты — путь через mockups/ — которые ведут в никуда."""
    rel, out = show(path, repo), []
    for no, line in enumerate(read_md(path), 1):
        for target in LINK_RE.findall(no_code(line)):
            dest = target_path(path, target, repo)
            if (
                dest is not None
                and "mockups" in Path(target).parts
                and not dest.exists()
            ):
                out.append(f"{rel}:{no} — макета нет: {target}")
    return out


def decision_problem(text: str) -> str:
    """Что не так с решением у действия объекта задачи; "" — решение есть. Ссылку **TODO:** проверяет
    todo_problems."""
    said = text.strip().rstrip(".")
    if said == "сейчас" or said.startswith("сейчас —"):
        return ""
    if said.startswith("не будет"):
        why = said[len("не будет") :].strip(" —-:")
        return "" if why else "«не будет» — и почему: «не будет — <почему>»"
    if said.startswith(TODO):
        return ""
    return DECISION


def object_problems(path: Path, folder: Path, repo: Path) -> list[str]:
    """Объект задачи не по формату: чего нет, что не так. Строка — «файл[:строка] — что»."""
    rel, out = show(path, repo), []

    def bad(no: int, what: str) -> None:
        out.append(f"{rel}:{no} — {what}" if no else f"{rel} — {what}")

    lines = read_md(path)
    title, top, secs = split_doc(lines)
    if title is None:
        bad(0, "нет заголовка «# <ресурс>»")
    elif title[1] != path.stem:
        bad(
            title[0],
            f"заголовок «# {title[1]}» — не имя файла {path.stem}: ресурс один, латиницей",
        )
    fields: dict[str, tuple[int, str]] = {}
    paragraph = False
    for no, line in top:
        found = FIELD_RE.match(line.strip())
        if found and found.group(1) in OBJECT_FIELDS:
            fields.setdefault(found.group(1), (no, found.group(2).strip()))
        elif line.strip() and not fields:
            paragraph = True
    if not paragraph:
        bad(
            title[0] if title else 0,
            "нет первого абзаца до полей: что это — одна-две фразы",
        )
    for name in OBJECT_FIELDS:
        if name not in fields:
            bad(0, f"нет поля «{name}:»")
        elif not fields[name][1]:
            bad(fields[name][0], f"«{name}:» пусто")
    if fields.get("Карта", (0, ""))[1] not in ("", NEW_IN_MAP):
        no, value = fields["Карта"]
        targets = LINK_RE.findall(value)
        if not targets:
            bad(
                no,
                f"«Карта:» — ссылка на документ объекта «как есть» или «{NEW_IN_MAP}»",
            )
        for target in targets:
            dest = target_path(path, target, repo)
            if dest is not None and not dest.is_file():
                bad(no, f"«Карта:» ведёт в никуда: {target}")
    for name in OBJECT_SECTIONS:
        if name not in secs:
            bad(0, f"нет раздела «## {name}»")
    props: dict[str, list[str]] = {}
    if "Свойства" in secs:
        head, body = secs["Свойства"]
        items = list_items(body)
        if not items:
            bad(head, "«Свойства» пусты: пункт на свойство")
        for no, text in items:
            found = PROPERTY_RE.match(text)
            if not found:
                bad(no, "свойство — «`<имя>` — <что это>. Задаёт: … Значения: …»")
                continue
            name, rest = found.groups()
            if not re.search(r"Задаёт:\s*\S", rest):
                bad(
                    no,
                    f"у свойства `{name}` нет «Задаёт:» — человек, система или провайдер",
                )
            values = re.search(r"Значения:\s*(\S.*)$", rest)
            props[name] = ENUM_RE.findall(values.group(1)) if values else []
            if not values:
                bad(no, f"у свойства `{name}` нет значений: «Значения: …»")
    if "Переходы" in secs:
        head, body = secs["Переходы"]
        if LIST_MARK_RE.sub("", plain(body)).rstrip(".") != "нет":
            items = list_items(body)
            if not items:
                bad(head, "«Переходы» пусты: переходов нет — словом «нет»")
            for no, text in items:
                found = TRANSITION_RE.match(text)
                if not found:
                    bad(
                        no,
                        "переход — «`<свойство>`: «<из>» → «<в>» — <действие> — <кто может>»",
                    )
                    continue
                name, src, dst = found.group(1, 2, 3)
                if name not in props:
                    bad(no, f"переход по свойству `{name}`, которого нет в «Свойствах»")
                elif not props[name]:
                    bad(
                        no,
                        f"переход по свойству `{name}` без перечня «…»: переходы — только"
                        " у свойства с перечнем",
                    )
                else:
                    for value in (src, dst):
                        if value not in props[name]:
                            bad(
                                no,
                                f"переход `{name}`: «{value}» нет среди его значений",
                            )
    if "Действия" in secs:
        head, body = secs["Действия"]
        verbs = []
        for no, text in list_items(body):
            parts = [part.strip() for part in text.split(" — ", 3)]
            verbs.append(parts[0])
            if len(parts) < 4:
                bad(
                    no,
                    f"действие «{parts[0]}» — «<глагол> — `<запрос>` — <кто может> —"
                    " <решение>»",
                )
                continue
            _, request, who, decision = parts
            if not REQUEST_RE.fullmatch(request):
                bad(
                    no,
                    f"действие «{parts[0]}»: запрос — в обратных кавычках, «`POST /<путь>`»",
                )
            if not who:
                bad(no, f"действие «{parts[0]}»: кто может — пусто")
            problem = decision_problem(decision)
            if problem:
                bad(no, f"действие «{parts[0]}»: {problem}")
        missing = [verb for verb in ACTIONS if verb not in verbs]
        for verb in missing:
            bad(head, f"нет действия «{verb}»: пять стандартных — всегда")
        if not missing and tuple(verbs[: len(ACTIONS)]) != ACTIONS:
            bad(
                head,
                f"пять стандартных действий — первыми и по порядку: {', '.join(ACTIONS)}",
            )
    if "Где видно" in secs:
        head, body = secs["Где видно"]
        if not plain(body):
            bad(head, "«Где видно» пуст: экраны ссылками или «нет»")
    for no, line in enumerate(lines, 1):
        if PLACEHOLDER_RE.search(no_code(line)):
            bad(no, f"не заполнено: {line.strip()[:70]}")
    return out + todo_problems(path, folder, repo)


def objects_problems(task: Path, folder: Path, repo: Path) -> list[str]:
    """Раздел «Объекты» README.md против файлов objects/ и каждый объект по формату."""
    readme, files = task / README, object_files(task)
    rel, out = show(readme, repo), []
    secs = split_doc(read_md(readme))[2] if readme.is_file() else {}
    if OBJECTS_STEP in secs and filled(plain(secs[OBJECTS_STEP][1])):
        head, body = secs[OBJECTS_STEP]
        text = LIST_MARK_RE.sub("", plain(body))
        named: dict[str, int] = {}
        for no, item in list_items(body):
            targets = [
                t.removeprefix("./")
                for t in LINK_RE.findall(no_code(item))
                if t.removeprefix("./").startswith(OBJECTS + "/") and t.endswith(".md")
            ]
            if not targets and not item.startswith("нет"):
                out.append(
                    f"{rel}:{no} — «Объекты»: пункт без ссылки на objects/<ресурс>.md"
                )
            for target in targets:
                named.setdefault(target[len(OBJECTS) + 1 :], no)
        if not named and text.startswith("нет"):
            if not re.match(r"нет\s+—\s+\S", text):
                out.append(f"{rel}:{head} — «Объекты»: «нет — <почему>»")
            if files:
                names = ", ".join(p.name for p in files)
                out.append(
                    f"{rel}:{head} — «Объекты»: сказано «нет», а в objects/ есть {names}"
                )
        elif not named and not list_items(body):
            out.append(
                f"{rel}:{head} — «Объекты»: пункт на объект со ссылкой на objects/<ресурс>.md"
                " или «нет — <почему>»"
            )
        for name, no in named.items():
            if not (task / OBJECTS / name).is_file():
                out.append(f"{rel}:{no} — «Объекты»: файла objects/{name} нет")
        for path in files:
            if path.name not in named:
                out.append(f"{rel}:{head} — objects/{path.name} не назван в «Объекты»")
    for path in files:
        out += object_problems(path, folder, repo)
    return out


def ready_reasons(task: Path, folder: Path, repo: Path) -> list[str]:
    """Почему задача task (папка) не готова к /dev — по строке на причину; пусто — готова. folder — папка
    бэклога: **TODO:** ведёт на задачу в ней."""
    task, folder, repo = task.resolve(), folder.resolve(), repo.resolve()
    readme = task / README
    rel = show(readme, repo)
    if not readme.is_file():
        return [f"{rel} нет — задачу сначала записать: /backlog"]
    if is_short(readme):
        return [
            f"{rel} — короткая задача («Вид: короткая»): дополнить до полной — /backlog"
        ]
    lines = read_md(readme)
    _, _, secs = split_doc(lines)
    out = []
    for name in SECTIONS:
        if name not in secs:
            out.append(f"{rel} — нет раздела «## {name}»")
        elif not plain(secs[name][1]):
            out.append(f"{rel}:{secs[name][0]} — раздел «## {name}» пуст")
    out += [
        f"{rel}:{no} — не заполнено: {line.strip()[:70]}"
        for no, line in enumerate(lines, 1)
        if BLANK in no_code(line)
    ]
    later = secs.get("Что потянет за собой", (0, []))
    if filled(plain(later[1])) and plain(later[1]).rstrip(".") != "ничего":
        items = list_items(later[1])
        if not items:
            out.append(
                f"{rel}:{later[0]} — «Что потянет за собой»: пункты **TODO:** или «ничего»"
            )
        out += [
            f"{rel}:{no} — «Что потянет за собой»: пункт без **TODO:** — отложенное"
            " пунктом **TODO:** со ссылкой на задачу, сделанное сейчас — в требования"
            for no, item in items
            if not item.startswith(TODO)
        ]
    files = mapdoc.requirement_files(readme)
    out += [
        f"{mark.file}:{mark.line} — ({mark.mark}) {question_title(mark)}"
        for mark in mapdoc.requirement_marks(files, repo)
    ]
    out += objects_problems(task, folder, repo)
    for path in files:
        if path.parent != task / OBJECTS:
            out += todo_problems(path, folder, repo)
        out += mockup_problems(path, repo)
    return out


def ready(root: Path, ref: str) -> list[str]:
    """Почему задача бэклога карты root не готова к /dev; пусто — готова. ref — тема или номер в списке."""
    folder = backlog_dir(root)
    theme = resolve(folder, ref)["theme"] if ref.isdigit() else theme_of(ref)
    if not THEME_RE.fullmatch(theme):
        return [f"«{ref}» — не тема задачи: латиницей через дефис"]
    return ready_reasons(folder / theme, folder, root.parent)


def show_ready(root: Path, ref: str) -> tuple[bool, list[str]]:
    reasons = ready(root, ref)
    theme = (
        theme_of(ref) if not ref.isdigit() else resolve(backlog_dir(root), ref)["theme"]
    )
    if not reasons:
        return True, [f"{theme}: готова к /dev"]
    head = f"{theme}: не готова к /dev — причин {len(reasons)}; довести: /backlog"
    return False, [head, *(f"  {line}" for line in reasons)]


# ─── остаток и список ──────────────────────────────────────────────────────────────────────────────


def questions(root: Path, theme: str) -> list[mapdoc.Mark]:
    """Строки задачи с пометкой (не согласовано) или (открыто): читает mapdoc — тем же правилом, что where.py."""
    files = task_files(backlog_dir(root), theme)
    return mapdoc.requirement_marks(files, root.parent)


def question_title(mark: mapdoc.Mark) -> str:
    """Название пункта с пометкой: жирное начало, а без него — начало строки без пометки."""
    plain_text = LIST_MARK_RE.sub("", mark.plain)
    bold = re.search(r"\*\*(.+?)\*\*", plain_text)
    return bold.group(1) if bold else plain_text[:TITLE_LIMIT]


def progress(root: Path, theme: str) -> dict:
    """Какие шаги пройдены, какой текущий, сколько вопросов."""
    repo, folder = root.parent, backlog_dir(root)
    task = folder / theme
    readme = task / README
    secs = sections(readme) if readme.is_file() else {}
    asked = questions(root, theme)
    own = {show(path, repo) for path in object_files(task)}
    done: list[bool] = []
    for i, (title, sets, _what) in enumerate(STEPS):
        if not sets:
            done.append(all(done) and not ready_reasons(task, folder, repo))
            continue
        names = [
            name
            for group in sets
            if all(filled(secs.get(each)) for each in group)
            for name in group
        ]
        answered = i == 0 or not any(
            mapdoc.text_marks(secs.get(name, "")) for name in names
        )
        if title == OBJECTS_STEP and names:
            answered = (
                answered
                and not any(q.file in own for q in asked)
                and not objects_problems(task, folder, repo)
            )
        done.append(bool(names) and answered)
    current = next((i for i, ok in enumerate(done) if not ok), None)
    return {
        "done": done,
        "current": current,
        "short": is_short(readme),
        "unagreed": sum(q.mark == mapdoc.UNAGREED for q in asked),
        "open": sum(q.mark == mapdoc.OPEN for q in asked),
        "questions": asked,
    }


def counts(p: dict) -> str:
    return f"не согласовано: {p['unagreed']} · открыто: {p['open']}"


def show_list(root: Path) -> list[str]:
    """Нумерованный список: номер нужен только чтобы выбрать из показанного, порядка в бэклоге нет."""
    _, items = read_list(backlog_dir(root))
    if not items:
        return ["Бэклог пуст."]
    out = [
        f"Бэклог: задач {len(items)}. Номер — только чтобы выбрать из этого списка,"
        " порядка здесь нет."
    ]
    for n, it in enumerate(items, 1):
        p = progress(root, it["theme"])
        if p["current"] is None:
            step = "готово к /dev"
        else:
            step = f"шаг {p['current'] + 1} из {len(STEPS)}"
        if p["short"]:
            step = f"короткая, {step}"
        if n > 1:
            out.append("")
        out.append(f"{n}. {it['title']} [{it['theme']}] — {step} · {counts(p)}")
        got, start = field(it["body"], "Получим"), field(it["body"], "С чего начать")
        if got and BLANK not in got:
            out.append(f"   Получим: {got}")
        if start.startswith("в работе"):
            out.append(f"   {start}")
    return out


def show_status(root: Path, it: dict) -> list[str]:
    """Отметки шагов, что будет дальше и все вопросы: чтобы было видно объём и можно было бросить."""
    p = progress(root, it["theme"])
    now = p["current"]
    title = f"«{it['title']}»" + (" — короткая задача" if p["short"] else "")
    if now is None:
        out = [f"{title} — готово к /dev"]
    else:
        out = [f"{title} — шаг {now + 1} из {len(STEPS)}: {STEPS[now][0]}"]
    for i, (name, _sets, what) in enumerate(STEPS):
        mark = "✅" if p["done"][i] else "▶" if i == now else "⬜"
        out.append(f"{mark} {i + 1}. {name}" + ("" if p["done"][i] else f" — {what}"))
    out.append(counts(p))
    out += [
        f"  {q.file}:{q.line} — ({q.mark}) {question_title(q)}" for q in p["questions"]
    ]
    if now == len(STEPS) - 1:
        held = ready(root, it["theme"])
        out.append(f"Готовность к /dev держат ({len(held)}):")
        out += [f"  {line}" for line in held]
    out.append("Можно остановиться на любом шаге: /dev доуточнит сам.")
    return out


# ─── новая, в работу, удалить ──────────────────────────────────────────────────────────────────────


def new(root: Path, theme: str, title: str, parent: str | None = None) -> list[str]:
    """Папка задачи, её README.md, раздел списка. Короткая задача «потом» — с parent: README.md другого вида."""
    repo, folder = root.parent, backlog_dir(root)
    if not THEME_RE.fullmatch(theme):
        raise Fail("тема — латиницей через дефис")
    task = folder / theme
    if (task / README).exists():
        raise Fail(f"{theme}/{README} уже есть")
    if parent and not (folder / parent / README).is_file():
        raise Fail(f"задачи-родителя {parent}/{README} нет")
    task.mkdir(parents=True, exist_ok=True)
    values = {"название": title, "тема": theme, "родитель": parent or ""}
    write(task / README, template("task-later.md" if parent else "task.md", values))
    keep = task / ".gitkeep"  # папка была пустой: теперь её держит README.md
    if keep.is_file():
        keep.unlink()
    index = folder / LIST_FILE
    if index.is_file():
        head = index.read_text(encoding="utf-8").replace("\r\n", "\n")
    else:
        head = template("list-head.md", {})
    item = template("list-item.md", values).rstrip("\n")
    write(index, head.rstrip("\n") + "\n\n" + item + "\n")
    rel = folder.relative_to(repo).as_posix()
    out = [f"{rel}/{theme}/{README}"]
    if parent:
        out.append(
            f"в задаче-родителе {parent}: пункт «{TODO} <что> — [{theme}](../{theme}/{README})»"
        )
    out.append(f"раздел в {rel}/{LIST_FILE}: заполнить через Edit")
    return out


def take(root: Path, ref: str, branch: str) -> list[str]:
    """Пометить в списке, что задача в работе."""
    folder = backlog_dir(root)
    it = resolve(folder, ref)
    lines, _ = read_list(folder)
    for i in range(it["start"], it["end"]):
        if lines[i].startswith("- **С чего начать.**"):
            lines[i] = f"- **С чего начать.** в работе: ветка `{branch}`"
            write(folder / LIST_FILE, "\n".join(lines))
            return [f"{it['theme']}: в работе, ветка {branch}"]
    raise Fail(f"у задачи {it['theme']} в списке нет пункта «С чего начать»")


def links_to(root: Path, it: dict) -> list[str]:
    """Ссылки md на папку задачи и её файлы из остального бэклога и из документов карты — «как есть» и «как
    будет»: после drop они ведут в никуда. Свои файлы задачи и её раздел списка не в счёт — они уходят вместе
    с ней."""
    repo, folder = root.parent, backlog_dir(root)
    sub = (folder / it["theme"]).resolve()
    # раздел задачи в списке, номера строк с 1
    own_lines = range(it["start"] + 1, it["end"] + 1)

    def hit(dest: Path) -> bool:
        return dest == sub or sub in dest.parents

    out = []
    for path in sorted(folder.rglob("*.md")):
        if sub in path.resolve().parents:
            continue
        for no, line in enumerate(read_md(path), 1):
            if path == folder / LIST_FILE and no in own_lines:
                continue
            hits = []
            for target in LINK_RE.findall(line):
                if target.startswith(("http:", "https:", "mailto:")):
                    continue
                if target.startswith("/"):
                    dest = (repo / target.lstrip("/")).resolve()
                else:
                    dest = (path.parent / target).resolve()
                if hit(dest):
                    hits.append(target)
            if hits:
                where = f"{path.relative_to(repo).as_posix()}:{no}"
                out.append(f"{where} — ссылка на {', '.join(dict.fromkeys(hits))}")
    try:
        model = mapdoc.load(root)
    except mapdoc.MapError:
        return out  # документов карты нет: ссылаться некому
    found: dict[tuple[str, int], list[str]] = {}
    for doc in model.docs.values():
        for link in doc.links:
            if link.scope != mapdoc.IN_REPO:
                continue
            if hit((repo / link.to_path.lstrip("/")).resolve()):
                found.setdefault((doc.path, link.line), []).append(link.raw)
    for (doc, no), raws in found.items():
        where = f"{root.name}/md/{doc}:{no}"
        out.append(f"{where} — ссылка на {', '.join(dict.fromkeys(raws))}")
    return out


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def drop(
    root: Path, ref: str, force: bool = False, ignore_links: bool = False
) -> list[str]:
    """Удалить задачу целиком: раздел списка и папку; всё сразу в индексе git, одним коммитом. Ссылки на неё
    из других задач и карты — сначала назвать: удаляет при них только ignore_links, и они остаются в выводе."""
    if ref.isdigit():
        raise Fail(
            "удалять только по теме: номер — строка показанного списка, он сдвигается"
        )
    repo, folder = root.parent, backlog_dir(root)
    it = resolve(folder, ref)
    sub = folder / it["theme"]
    dirty = git(repo, "status", "--porcelain", "--", str(sub)).stdout.strip()
    links = links_to(root, it)
    stop = []
    if dirty and not force:
        stop.append(
            f"у задачи незакоммиченные правки: закоммитить или --force\n{dirty}"
        )
    if links and not ignore_links:
        stop.append(
            f"на файлы задачи ссылаются ({len(links)}) — поправить ссылки или удалить"
            " всё равно: --ignore-links\n" + "\n".join(links)
        )
    if stop:
        raise Fail("\n".join(stop))
    lines, _ = read_list(folder)
    kept = lines[: it["start"]] + lines[it["end"] :]
    write(folder / LIST_FILE, "\n".join(kept).rstrip("\n") + "\n")
    git(repo, "rm", "-r", "-q", "-f", "--ignore-unmatch", str(sub))
    git(repo, "add", "--", str(folder / LIST_FILE))
    if sub.exists():
        shutil.rmtree(sub)
    left = [f"остались битые ссылки ({len(links)}):", *links] if links else []
    return [f"удалено: {it['theme']}/, раздел списка", *left]


# ─── check ─────────────────────────────────────────────────────────────────────────────────────────


def added_lines(path: Path, repo: Path) -> set[int] | None:
    """Номера новых строк файла против HEAD; файла в HEAD нет или git нет — None: новый файл целиком."""
    rel = path.relative_to(repo).as_posix()
    if git(repo, "cat-file", "-e", f"HEAD:{rel}").returncode != 0:
        return None
    res = git(repo, "diff", "-U0", "HEAD", "--", rel)
    out: set[int] = set()
    for found in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", res.stdout, re.M):
        start, count = int(found.group(1)), int(found.group(2) or 1)
        out.update(range(start, start + count))
    return out


def unmarked(path: Path, repo: Path) -> list[str]:
    """Страховка: новые строки требований без цитаты и пометки. Пункт без пометки считается согласованным,
    поэтому забытая пометка делает выдумку сессии решением: такие строки надо увидеть глазами."""
    fresh = added_lines(path, repo)
    rel = path.relative_to(repo).as_posix()
    lines = read_md(path)
    pending = {mark.line for mark in mapdoc.text_marks("\n".join(lines))}
    out, head, parent_marked = [], None, False
    for no, line in enumerate(lines, 1):
        if line.startswith("#"):
            if line.startswith("## "):
                head = line.lstrip("# ").strip()
            parent_marked = False
            continue
        text = line.strip()
        nested = line.startswith((" ", "\t"))
        old = bool(OLD_MARK_RE.search(text))
        marked = no in pending or old or bool(RECOMMENDED_RE.search(text))
        if not nested:
            parent_marked = marked
        if old and (fresh is None or no in fresh):
            out.append(
                f"{rel}:{no} — прежняя пометка: без пометки значит согласовано, вместо"
                f" (предложено) — (не согласовано): {text[:70]}"
            )
            continue
        if fresh is not None and no not in fresh:
            continue
        if (
            not text
            or head is None
            or head.startswith(NOT_REQUIREMENTS)
            or text.lower().startswith(SERVICE_LINES)
            or text.endswith(":")
            or BLANK in text
            or marked
            or QUOTE_RE.search(text)
            or (nested and parent_marked)
        ):
            continue
        out.append(f"{rel}:{no} — без цитаты и пометки: {text[:90]}")
    return out


def loose_ends(path: Path, repo: Path) -> list[str]:
    """Незаполненные места шаблона и ссылки на файлы, которых нет: удалённая задача, ненарисованный макет."""
    rel = path.relative_to(repo).as_posix()
    out = []
    for no, line in enumerate(read_md(path), 1):
        if BLANK in no_code(line):
            out.append(f"{rel}:{no} — не заполнено: {line.strip()[:70]}")
        for target in LINK_RE.findall(no_code(line)):
            outside = target.startswith(("http:", "https:", "mailto:", "/"))
            if not outside and not (path.parent / target).exists():
                out.append(f"{rel}:{no} — ссылка ведёт в никуда: {target}")
    return out


def check(root: Path, ref: str | None) -> tuple[list[str], list[str]]:
    """Ошибки — разошлись папка задачи и список или остался старый вид; предупреждения — незаполненное, битые
    ссылки, объекты не по формату, страховка пометок."""
    repo, folder = root.parent, backlog_dir(root)
    lines, items = read_list(folder)
    errors, warnings = [], []
    themes = [x["theme"] for x in items]
    if ref:
        themes = [resolve(folder, ref)["theme"]]
    else:
        listed = set(themes)
        for promt in sorted(folder.glob(f"{OLD_PROMT}*.md")):
            errors.append(
                f"{promt.name}: старый вид задачи — перенести: backlog.py migrate"
            )
        for no, line in enumerate(lines, 1):
            if OLD_HEAD_RE.match(line):
                errors.append(
                    f"{LIST_FILE}:{no} — раздел старого вида (promt-…): backlog.py migrate"
                )
        subs = folder.iterdir() if folder.is_dir() else []
        for sub in sorted(x for x in subs if x.is_dir()):
            if sub.name.startswith((".", "_")):
                continue
            if not (sub / README).is_file():
                errors.append(f"{sub.name}/: папка без {README}")
            elif sub.name not in listed:
                errors.append(f"{sub.name}/{README}: нет в списке {LIST_FILE}")
    for theme in themes:
        task = folder / theme
        if not (task / README).is_file():
            errors.append(f"{theme}: в списке есть, а {theme}/{README} нет")
            continue
        for it in items:
            if it["theme"] == theme and any(BLANK in x for x in it["body"]):
                warnings.append(f"{LIST_FILE}, раздел {theme}: не заполнен")
        for path in task_files(folder, theme):
            warnings += loose_ends(path, repo)
            # объект — пометки, а не цитаты; файл проверки — команды и числа, а не требования
            if path.name != CHECK_FILE and path.parent != task / OBJECTS:
                warnings += unmarked(path, repo)
        warnings += objects_problems(task, folder, repo)
    return errors, warnings


# ─── перенос старого вида ──────────────────────────────────────────────────────────────────────────


def rewrite_links(
    text: str, old: Path, new_path: Path, moved, repo: Path
) -> tuple[str, int]:
    """Ссылки md текста файла, который лежал в old, а будет лежать в new_path: путь каждой — к тому, куда
    переехала её цель (moved), от нового места файла. Ссылки в `коде` и в оградах ``` не трогаются. Текст
    ссылки, равный её пути, меняется вместе с ним. Возвращает текст и сколько ссылок переписано."""
    out, fence, count = [], False, 0
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
            out.append(line)
            continue
        if fence:
            out.append(line)
            continue
        code = [m.span() for m in CODE_RE.finditer(line)]

        def swap(m: re.Match) -> str:
            nonlocal count
            if any(a <= m.start() < b for a, b in code):
                return m.group(0)
            label, target = m.group(1), m.group(2)
            if target.startswith(("http:", "https:", "mailto:", "#")):
                return m.group(0)
            path, sep, anchor = target.partition("#")
            if path.startswith("/"):
                dest = Path(os.path.normpath(repo / path.lstrip("/")))
            else:
                dest = Path(os.path.normpath(old.parent / path))
            there = moved(dest)
            if there == dest and new_path == old:
                return m.group(0)
            if path.startswith("/"):
                fresh = "/" + os.path.relpath(there, repo).replace(os.sep, "/")
            else:
                fresh = os.path.relpath(there, new_path.parent).replace(os.sep, "/")
            if path.endswith("/"):
                fresh = "./" if fresh == "." else fresh.rstrip("/") + "/"
            if fresh == path:
                return m.group(0)
            count += 1
            if label.strip("`") == path:
                label = label.replace(path, fresh)
            return f"[{label}]({fresh}{sep}{anchor})"

        out.append(FULL_LINK_RE.sub(swap, line))
    return "\n".join(out), count


def migrate(root: Path) -> list[str]:
    """Разовый перенос задач старого вида в папки с README.md; ссылки md папки бэклога — на новые пути."""
    repo, folder = root.parent.resolve(), backlog_dir(root).resolve()
    promts = sorted(folder.glob(f"{OLD_PROMT}*.md")) if folder.is_dir() else []
    if not promts:
        return ["переносить нечего: promt-*.md в папке бэклога нет"]
    files: dict[Path, Path] = {}  # промт → README.md
    dirs: dict[Path, Path] = {}  # папка tobe-<тема>/ → <тема>/
    renamed: dict[str, str] = {}  # старая тема → новая
    for promt in promts:
        old = promt.stem[len(OLD_PROMT) :]
        theme = old.removeprefix(OLD_LATER)
        if not THEME_RE.fullmatch(theme):
            raise Fail(f"{promt.name}: тема «{theme}» — не латиницей через дефис")
        task = folder / theme
        if (task / README).exists():
            raise Fail(f"{theme}/{README} уже есть: {promt.name} перенести некуда")
        if theme in renamed.values():
            raise Fail(f"две задачи станут одной папкой {theme}/: {promt.name}")
        if old != theme and task.exists():
            raise Fail(f"папка {theme}/ уже есть: {old}/ в неё не переименовать")
        renamed[old] = theme
        files[promt] = task / README
        if old != theme and (folder / old).is_dir():
            dirs[folder / old] = task

    def moved(path: Path) -> Path:
        if path in files:
            return files[path]
        for was, now in dirs.items():
            if path == was:
                return now
            if was in path.parents:
                return now / path.relative_to(was)
        return path

    texts: dict[Path, tuple[str, str]] = {}  # новое место → (текст, перевод строки)
    short: set[Path] = set()  # промты, ставшие короткими задачами
    report: list[str] = []
    for path in sorted(folder.rglob("*.md")):
        raw = path.read_bytes().decode("utf-8-sig")
        eol = "\r\n" if "\r\n" in raw else "\n"
        text = raw.replace("\r\n", "\n")
        target = moved(path)
        if path in files:
            text = re.sub(r"\A# Задача: ", "# ", text)
            old = path.stem[len(OLD_PROMT) :]
            if old.startswith(OLD_LATER) and "\n## Что хотим" not in text:
                head, _, rest = text.partition("\n")
                text = f"{head}\n\nВид: короткая\n{rest}"
                short.add(path)
        if path == folder / LIST_FILE:
            heads = 0

            def head_of(m: re.Match) -> str:
                nonlocal heads
                theme = renamed.get(m.group(2))
                if theme is None:
                    return m.group(0)
                heads += 1
                return f"### {m.group(1)} → [`{theme}/{README}`]({theme}/{README})"

            text = "\n".join(
                OLD_HEAD_RE.sub(head_of, line) for line in text.split("\n")
            )
            if heads:
                report.append(
                    f"{LIST_FILE}: разделов списка — на <тема>/{README}: {heads}"
                )
        text, count = rewrite_links(text, path, target, moved, repo)
        if count:
            report.append(f"ссылки переписаны: {show(target, repo)} — {count}")
        if target != path or text != raw.replace("\r\n", "\n"):
            texts[target] = (text, eol)
    out = []
    for promt, readme in files.items():
        old = promt.stem[len(OLD_PROMT) :]
        theme = readme.parent.name
        what = f"перенесено: {promt.name} → {theme}/{README}"
        if folder / old in dirs:
            what += f" · папка {old}/ → {theme}/"
        if promt in short:
            what += " · короткая"
        out.append(what)
    for was, now in dirs.items():
        was.rename(now)
    for readme in files.values():
        readme.parent.mkdir(exist_ok=True)
    for path, (text, eol) in texts.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.replace("\n", eol).encode("utf-8"))
    for promt, readme in files.items():
        promt.unlink()
        keep = readme.parent / ".gitkeep"
        if keep.is_file():
            keep.unlink()
    return [
        *out,
        *report,
        "дальше: backlog.py check — места сходятся; git diff — глазами",
    ]


# ─── самопроверка ──────────────────────────────────────────────────────────────────────────────────


def fill(path: Path, parts: dict[str, str]) -> None:
    """Самопроверка: раздел «## <имя>» README.md — текстом вместо места «<заполнить: …>» под ним."""
    text = path.read_text(encoding="utf-8")
    for name, body in parts.items():
        text = re.sub(
            rf"(## {name}\n\n)<заполнить[^\n]*", lambda m, b=body: m.group(1) + b, text
        )
    write(path, text)


SELF_OBJECT = """# days

Дни доставки рядом с корзиной.

Сервис: web
Карта: новый
Хранилище: нет

## Свойства

- `day` — день доставки. Задаёт: человек. Значения: «будни» / «выходные».

## Переходы

- `day`: «будни» → «выходные» — изменить — покупатель

## Действия

- создать — `POST /days` — покупатель — сейчас
- список — `GET /days` — покупатель — сейчас
- один — `GET /days/{id}` — покупатель — не будет — дня по отдельности не смотрят
- изменить — `PATCH /days/{id}` — покупатель — сейчас
- удалить — `DELETE /days/{id}` — покупатель — **TODO:** удалить день — [later](../../later/README.md)

## Где видно

нет
"""


def selftest() -> int:
    """Весь путь задачи во временном репо: новая, остаток, объект, готовность, страховка, в работу, удалить,
    расхождения мест, перенос старого вида."""
    bad: list[str] = []

    def want(cond: bool, what: str) -> None:
        if not cond:
            bad.append(what)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        repo = Path(tmp).resolve()
        git(repo, "init", "-q")
        root = repo / "architecture"
        folder = repo / DEFAULT_DIR
        new(root, "demo", "Показ дней")
        readme = folder / "demo" / README
        want(readme.is_file(), "new: нет README.md")
        listed = show_list(root)
        want(
            "Показ дней" in listed[1] and listed[1].startswith("1. "),
            f"список: {listed}",
        )
        fresh = progress(root, "demo")
        want(
            fresh["current"] == 0 and not fresh["done"][-1],
            f"свежая задача: шаг {fresh['current']}, готова {fresh['done'][-1]}",
        )
        want(
            resolve(folder, "1")["theme"] == resolve(folder, "demo/README.md")["theme"],
            "номер и тема дали разное",
        )
        want(ready(root, "demo") != [], "свежая задача готова к /dev")

        write(
            readme,
            readme.read_text(encoding="utf-8").replace(
                "<заполнить: слова решающего дословно, с датой>",
                "Анна, 2026-10-01: «хочу видеть дни рядом»",
            ),
        )
        fill(
            readme,
            {
                "Что хотим": "Видеть дни рядом.",
                "Кто и что должен уметь": "- (не согласовано) Как покупатель вижу дни.\n"
                "- (открыто) **Сколько дней**\n  - 30. Цена: мало.",
                "Критерии приёмки": "- Дни видны, Анна: «вот так».",
            },
        )
        p = progress(root, "demo")
        want(
            p["current"] == 1 and p["unagreed"] == 1 and p["open"] == 1,
            f"остаток при вопросах: {p['current']} {counts(p)}",
        )
        status = "\n".join(show_status(root, resolve(folder, "demo")))
        want(
            "шаг 2 из 6" in status
            and "⬜ 6." in status
            and "Можно остановиться" in status
            and "— (открыто) Сколько дней" in status
            and "— (не согласовано) Как покупатель вижу дни." in status,
            f"status: {status}",
        )
        text = readme.read_text(encoding="utf-8")
        answered = text.replace(
            "(не согласовано) Как покупатель", "Как покупатель, Анна: «вижу дни», "
        ).replace(
            "- (открыто) **Сколько дней**\n  - 30. Цена: мало.",
            "- 30 дней, выбрал «30»",
        )
        write(readme, answered)
        p = progress(root, "demo")
        want(
            p["current"] == 2 and p["unagreed"] == 0 and p["open"] == 0,
            f"остаток после ответов: {p['current']} {counts(p)}",
        )

        new(root, "later", "Удалить день", parent="demo")
        later = folder / "later" / README
        want(
            later.is_file()
            and is_short(later)
            and "Что надо будет сделать" in later.read_text(encoding="utf-8"),
            "new --later: не короткая задача",
        )
        want(progress(root, "later")["current"] == 0, "короткая задача — не на шаге 1")
        want(
            "короткая" in " ".join(ready(root, "later")),
            f"короткая готова к /dev: {ready(root, 'later')}",
        )

        obj = folder / "demo" / OBJECTS / "days.md"
        obj.parent.mkdir()
        write(obj, SELF_OBJECT)
        fill(
            readme,
            {"Объекты": "- [days](objects/days.md) — дни доставки; сервис — web"},
        )
        p = progress(root, "demo")
        want(p["current"] == 3, f"объект в порядке, а шаг {p['current']}")
        write(
            obj,
            SELF_OBJECT.replace("(открыто) ", "").replace(
                "- создать", "- (открыто) создать"
            ),
        )
        p = progress(root, "demo")
        want(
            p["current"] == 2 and p["open"] == 1, f"вопрос в объекте не держит шаг: {p}"
        )
        write(
            obj,
            SELF_OBJECT.replace(
                "- удалить — `DELETE /days/{id}` — покупатель — **TODO:** удалить день — [later](../../later/README.md)\n",
                "",
            ),
        )
        problems = objects_problems(folder / "demo", folder, repo)
        want(
            any("нет действия «удалить»" in x for x in problems),
            f"пропавшее действие не названо: {problems}",
        )
        write(obj, SELF_OBJECT.replace("../../later/", "../../gone/"))
        want(
            any(
                "задачу, которой нет" in x
                for x in objects_problems(folder / "demo", folder, repo)
            ),
            "**TODO:** на задачу, которой нет, не пойман",
        )
        write(obj, SELF_OBJECT)

        fill(
            readme,
            {
                "Что потянет за собой": f"- {TODO} удалить день — [later](../later/{README})",
                "Не будет": "ничего",
                "Макет": "не нужен: экрана нет.",
                "Что есть в системе": "ничего",
            },
        )
        want(
            ready(root, "demo") == [], f"полная задача не готова: {ready(root, 'demo')}"
        )
        want(
            progress(root, "demo")["current"] is None,
            "готовая задача — не «готово к /dev»",
        )
        write(
            readme,
            readme.read_text(encoding="utf-8") + "\nСм. [экран](mockups/x.html).\n",
        )
        want(
            any("макета нет" in x for x in ready(root, "demo")),
            f"битый макет не пойман: {ready(root, 'demo')}",
        )
        status = "\n".join(show_status(root, resolve(folder, "demo")))
        want("Готовность к /dev держат (1):" in status, f"status без причин: {status}")
        write(
            readme,
            readme.read_text(encoding="utf-8").replace(
                "\nСм. [экран](mockups/x.html).\n", ""
            ),
        )

        lines = (
            readme.read_text(encoding="utf-8").rstrip("\n")
            + "\n\n## Лишнее\n\n- Выдумка сессии без пометки\n- (предложено) По-старому\n"
            "- Его слова: «да»\n- Кнопка «Скачать» справа\nничего\nне нужен\n"
            "- [старое](gone/README.md)\n"
        )
        write(readme, lines)
        warn = check(root, "demo")[1]
        want(any("Выдумка" in x for x in warn), f"страховка не поймала выдумку: {warn}")
        want(
            any("прежняя пометка" in x and "По-старому" in x for x in warn),
            f"страховка не поймала старую пометку: {warn}",
        )
        want(
            not any(
                word in x
                for x in warn
                for word in ("Его слова", "ничего", "не нужен", "objects/days.md:")
            ),
            f"лишнее в страховке: {warn}",
        )
        want(
            any("Кнопка" in x for x in warn),
            f"короткие кавычки приняты за цитату: {warn}",
        )
        want(
            any("в никуда: gone/README.md" in x for x in warn),
            f"битая ссылка не поймана: {warn}",
        )
        git(repo, "add", "-A")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x")
        want(
            not any("Выдумка" in x for x in check(root, "demo")[1]),
            "страховка показала строку из коммита",
        )

        take(root, "demo", "change/demo")
        want(
            any(
                "в работе: ветка `change/demo`" in x
                for x in resolve(folder, "demo")["body"]
            ),
            "take не записал",
        )
        want(
            any("в работе" in x for x in show_list(root)),
            "список не показал «в работе»",
        )

        (folder / "orphan").mkdir()
        write(folder / "promt-lost.md", "# Задача: потеряна\n")
        errs = check(root, None)[0]
        want(
            any("orphan/" in x for x in errs) and any("promt-lost" in x for x in errs),
            f"расхождения не пойманы: {errs}",
        )
        (folder / "orphan").rmdir()
        (folder / "promt-lost.md").unlink()

        try:
            drop(root, "1")
            bad.append("drop по номеру: нет ошибки")
        except Fail:
            pass
        asis = root / "md" / "ASIS" / "svc"
        asis.mkdir(parents=True)
        write(
            asis / "service.md",
            "# svc\n\nСервис. [Задача](../../../../_backlog/later/).\n",
        )
        refs = links_to(root, resolve(folder, "later"))
        want(
            len(refs) == 3
            and any(x.startswith("_backlog/demo/objects/days.md:") for x in refs)
            and f"{root.name}/md/ASIS/svc/service.md:3 — ссылка на ../../../../_backlog/later/"
            in refs,
            f"ссылки на задачу: {refs}",
        )
        try:
            drop(root, "later", force=True)
            bad.append("drop удалил задачу, на которую ссылаются")
        except Fail as error:
            want("--ignore-links" in str(error), f"drop при ссылках: {error}")
        write(later, later.read_text(encoding="utf-8") + "\nправка\n")
        try:
            drop(root, "later", ignore_links=True)
            bad.append("drop потерял незакоммиченную правку")
        except Fail as error:
            want("--force" in str(error), f"drop: {error}")
        gone = drop(root, "later", force=True, ignore_links=True)
        want("остались битые ссылки (3):" in gone, f"drop --ignore-links: {gone}")
        want(not (folder / "later").exists(), "drop оставил папку")
        want(
            "later" not in [x["theme"] for x in read_list(folder)[1]],
            "drop оставил раздел",
        )
        want(
            not check(root, None)[0], f"после drop расхождения: {check(root, None)[0]}"
        )

        write(
            folder / "promt-tobe-old.md",
            "# Задача: Старое\n\nВыросла из задачи `demo`.\n\nСм. [x](tobe-old/x.md).\n",
        )
        (folder / "tobe-old").mkdir()
        write(folder / "tobe-old" / "x.md", "# X\n\n[назад](../promt-tobe-old.md)\n")
        moved_out = migrate(root)
        old_readme = folder / "old" / README
        want(
            old_readme.is_file()
            and is_short(old_readme)
            and "[x](x.md)" in old_readme.read_text(encoding="utf-8")
            and "[назад](README.md)"
            in (folder / "old" / "x.md").read_text(encoding="utf-8")
            and not (folder / "tobe-old").exists(),
            f"migrate: {moved_out}",
        )
        for call, args in (
            (new, (root, "Плохая Тема", "x")),
            (resolve, (folder, "99")),
        ):
            try:
                call(*args)
                bad.append(f"{call.__name__}: нет ошибки на {args[-1]}")
            except Fail:
                pass
    for line in bad:
        print(f"ошибка самопроверки: {line}")
    if bad:
        return 1
    print("Самопроверка: всё сходится.")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="backlog.py",
        description="Бэклог: список, новая задача, остаток, проверка, готовность к /dev."
        " Подробности — в шапке файла.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=("new", "status", "check", "ready", "take", "drop", "migrate"),
    )
    parser.add_argument("args", nargs="*")
    parser.add_argument("--later", metavar="РОДИТЕЛЬ", help="тема задачи-родителя")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--ignore-links", action="store_true")
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    parser.add_argument("--selftest", action="store_true")
    a = parser.parse_args(argv)
    if a.selftest:
        return selftest()
    root = Path(a.root).resolve() if a.root else mapdoc.default_root()
    folder = backlog_dir(root)
    need = {"new": 2, "status": 1, "ready": 1, "take": 2, "drop": 1, "migrate": 0}
    if a.command in need and len(a.args) != need[a.command]:
        print(f"{a.command}: нужно аргументов — {need[a.command]}", file=sys.stderr)
        return 2
    try:
        if a.command is None:
            print("\n".join(show_list(root)))
        elif a.command == "new":
            print("\n".join(new(root, a.args[0], a.args[1], a.later)))
        elif a.command == "status":
            print("\n".join(show_status(root, resolve(folder, a.args[0]))))
        elif a.command == "ready":
            ok, lines = show_ready(root, a.args[0])
            print("\n".join(lines))
            return 0 if ok else 1
        elif a.command == "take":
            print("\n".join(take(root, a.args[0], a.args[1])))
        elif a.command == "drop":
            print("\n".join(drop(root, a.args[0], a.force, a.ignore_links)))
        elif a.command == "migrate":
            print("\n".join(migrate(root)))
        else:
            errors, warnings = check(root, a.args[0] if a.args else None)
            for line in errors:
                print(f"ошибка: {line}")
            for line in warnings:
                print(f"предупреждение: {line}")
            if not errors and not warnings:
                print(
                    "Сходится: папки задач, README.md, список; новых строк без цитаты"
                    " и пометки нет."
                )
            return 1 if errors else 0
    except Fail as error:
        print(f"ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
