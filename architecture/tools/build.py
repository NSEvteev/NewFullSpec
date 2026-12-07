"""Сборщик страниц карты: из документов md/ собирает страницы html/ и оглавления md.

Зачем. Документы карты пишутся по одному объекту на файл — так их читает сессия. Человеку нужны страницы: система,
сервис, процесс, изменение. Сборщик рисует главный документ страницы и блоками — документы, которые к нему относятся;
у каждого типа документа своя вёрстка блока. То, чего в документах нарочно нет («кто зовёт», «как работает», «пишут и
читают», «в процессах», «где видна»), он собирает по связям модели mapdoc и ставит в блоке серой полосой; у объекта
«в процессах» — по методам его действий, а список объектов стоит на странице системы и в оглавлениях. Ссылка md
на md становится ссылкой на страницу, где документ нарисован. Вид страниц — pages/page.css и pages/page.js.

Кто зовёт. Основная сессия после правки md и проверка при коммите — из корня репо:

  python architecture/tools/build.py --root <корень карты>
      собрать всё: страницы, общие файлы и оглавления md; лишние файлы в html/ убрать
  python architecture/tools/build.py --root <корень карты> --check
      ничего не писать; код 1, если собранное на диске отличается от свежего
  Без --root берётся карта репо: ближайшая папка над этим файлом, в которой есть project/settings.yaml.
  Страницы открываются с диска и с любого сервера: ссылки между ними относительные. Адрес страницы принимает
  ?mode=brief (процесс — сразу «кратко»), ?path=<ключ процесса> (система — путь процесса на доске без наведения),
  ?cols=all (сервис — длинные таблицы сразу целиком): для снимков.

Лишнее в html/ убирается, только если папку собирал сам сборщик (в ней есть его _shared/keys.js): чужую папку
html/ он не чистит. Пишется файл, только если его содержимое изменилось; концы строк — LF.

Что читает. Модель карты (mapdoc.load): project/services.yaml, project/settings.yaml, все md под md/ASIS и md/TOBE;
факты кода md/ASIS/<сервис>/.facts.json, если файл есть (обработчик и поля метода, типы колонок, значения настроек);
требования изменения: пункт решения — по ссылке раздела «Решения» в md/TOBE/change.md, пометки (открыто)
и (не согласовано) — по всему набору требований (mapdoc.change_requirements); pages/page.css и pages/page.js.

Что пишет — только внутри корня карты:
  html/ASIS/index.html                     система — главный документ md/ASIS/index.md
  html/ASIS/<сервис>/service.html          сервис или пакет — md/ASIS/<сервис>/service.md и документы его папки
  html/ASIS/_processes/<процесс>.html      процесс — md/ASIS/_processes/<процесс>.md, шаги срезов, справочник
  html/TOBE/change.html                    изменение — md/TOBE/change.md, блоки работ, документы изменения
  html/_shared/page.css, page.js, keys.js  стили и скрипт (копии из pages/), список для поиска в шапке
  md/ASIS/index.md, md/ASIS/<сервис>/index.md   оглавления системы и сервисов по шаблону templates/system.md;
                                           первая строка — пометка «собрано, руками не править»

Дом документа. Документ папки сервиса стоит блоком на странице сервиса; процесс — на своей странице; документ
«как будет» и уходящий документ — на странице изменения. Ссылка ведёт на блок этой же страницы, если документ на ней
нарисован, иначе — на страницу-дом с якорем блока; ссылка на раздел — с якорем раздела внутри блока.

Ошибки сборки (код 1, ничего не пишется): ссылка на документ, которого нет или у которого нет дома; якорь, которого
нет в цели; документ, который не встал ни на одну страницу; ссылка собранной страницы, которая никуда не ведёт.

Коды выхода: 0 — собрано, у --check — собранное свежо; 1 — ошибки сборки, у --check — ещё и отличия от свежего;
2 — в корне карты нет папки md/ или неверные аргументы.
"""

from __future__ import annotations

import argparse
import difflib
import html
import json
import posixpath
import re
import sys
import textwrap
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import mapdoc
from mapdoc import Arrow, Doc, Link, Model, Process, Section

PAGES = Path(__file__).resolve().parent / "pages"
MARK = "<!-- собрано build.py из документов карты, руками не править -->"
CHANGE = "TOBE/change.html"
SYSTEM = "ASIS/index.html"
FONTS = (
    "https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wdth,wght@85..100,400..700"
    "&family=IBM+Plex+Mono:wght@400;500;600&display=swap"
)

# Значки: имя → содержимое <symbol> 16×16.
ICONS = {
    "map": '<rect x="2" y="2.5" width="4.5" height="4" rx="1"/><rect x="9.5" y="9.5" width="4.5" height="4" rx="1"/>'
    '<path d="M6.5 4.5h3a2 2 0 0 1 2 2v3"/>',
    "person": '<circle cx="8" cy="5" r="2.5"/><path d="M3 13.5c.6-2.6 2.6-4 5-4s4.4 1.4 5 4"/>',
    "app": '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M2 6h12"/>',
    "service": '<path d="M8 1.8 13.5 5v6L8 14.2 2.5 11V5z"/><path d="M2.7 5 8 8l5.3-3M8 8v6"/>',
    "external": '<path d="M4.5 12.5a3 3 0 0 1-.4-6 4 4 0 0 1 7.7-.6 3.3 3.3 0 0 1-.3 6.6z"/>',
    "db": '<ellipse cx="8" cy="4" rx="5" ry="2"/>'
    '<path d="M3 4v8c0 1.1 2.2 2 5 2s5-.9 5-2V4M3 8c0 1.1 2.2 2 5 2s5-.9 5-2"/>',
    "method": '<path d="M2 5.5h11M10.5 3 13 5.5 10.5 8M14 10.5H3M5.5 8 3 10.5 5.5 13"/>',
    "screen": '<rect x="2" y="2.5" width="12" height="8.5" rx="1.5"/><path d="M6 14h4M8 11v3"/>',
    "setting": '<path d="M2 4.5h7M12.5 4.5H14M2 11.5h1.5M7 11.5h7"/><circle cx="10.8" cy="4.5" r="1.7"/>'
    '<circle cx="5.2" cy="11.5" r="1.7"/>',
    "problem": '<path d="M8 2.2 14.3 13H1.7z"/><path d="M8 6.5v3.2M8 11.4v.1"/>',
    "link": '<circle cx="3.5" cy="8" r="1.8"/><circle cx="12.5" cy="8" r="1.8"/><path d="M5.3 8h5.4"/>',
    "process": '<path d="M3 2.5v11M13 2.5v11M3 5.5h9M10 3.5l2 2-2 2M13 10.5H4M6 8.5l-2 2 2 2"/>',
    "copy": '<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/>'
    '<path d="M3.5 10.5h-.5a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1h6.5a1 1 0 0 1 1 1v.5"/>',
    "check": '<path d="m3 8.5 3.2 3.2L13 4.8"/>',
    "search": '<circle cx="7" cy="7" r="4.5"/><path d="m10.5 10.5 3.5 3.5"/>',
    "pkg": '<rect x="2.5" y="4.5" width="11" height="9" rx="1"/><path d="M2.5 7.5h11M6.5 4.5v-2h3v2"/>',
    "change": '<path d="M3 5.5h8.5M9 3l2.5 2.5L9 8M13 10.5H4.5M7 8l-2.5 2.5L7 13"/>',
    "job": '<circle cx="8" cy="8" r="5.8"/><path d="M8 4.8V8l2.2 1.5"/>',
    "slice": '<path d="M6 4h7.5M6 8h7.5M6 12h7.5M2.5 4h1M2.5 8h1M2.5 12h1"/>',
    "block": '<rect x="3" y="2.5" width="10" height="11.5" rx="1.5"/><path d="M6 2.5v1.5h4V2.5M5.8 9.2l1.6 1.6 3-3.3"/>',
    "box": '<rect x="3" y="3" width="10" height="10" rx="2"/>',
    "object": '<rect x="2.5" y="2.5" width="11" height="11" rx="2"/><path d="M5.5 6h5M5.5 8.5h5M5.5 11h3"/>',
    "boxed": '<rect x="3" y="3" width="10" height="10" rx="2"/><path d="m5.6 8.2 1.8 1.8 3.1-3.6"/>',
}

# Вид стрелки процесса → имя для data-kind: цвет и штрих линии задают стили.
KINDS = {
    "человек": "human",
    "запрос": "request",
    "переход браузера": "browser",
    "внешний провайдер": "external",
    "Redis": "redis",
    "файл": "file",
    "база": "db",
    "память браузера": "memory",
    "внутри сервиса": "inner",
}
# Куда идёт стрелка «сервис → сам себе» — словами.
SELF = {
    "база": "своя база",
    "файл": "свой файл",
    "Redis": "свой Redis",
    "память браузера": "память браузера",
    "внутри сервиса": "сам себе",
}
WORKS = {
    "да": ("works", "работает"),
    "частично": ("partly", "частично"),
    "нет": ("broken", "не работает"),
}
SEVERITY = {"высокая": "high", "средняя": "mid", "низкая": "low"}
CHG = {"new": "новое", "changes": "меняется", "gone": "уходит"}
# Папка документа внутри сервиса → (тип, заголовок раздела страницы сервиса, пояснение, раздел оглавления md).
FOLDERS = (
    (
        "объект",
        "objects",
        "Объекты",
        "данные {svc}: свойства, переходы и действия над ними",
        "Объекты",
    ),
    (
        "связь",
        "links",
        "Связи",
        "кого зовёт {svc} и что делает, если ему не ответили",
        "Связи",
    ),
    (
        "метод",
        "methods",
        "Методы",
        "договор для того, кто зовёт: что делает, ошибки, доступ",
        "Методы",
    ),
    (
        "функция пакета",
        "exports",
        "Функции",
        "что пакет даёт наружу: договор для того, кто подключает",
        "Функции",
    ),
    ("экран", "pages", "Экраны", "что человек видит и может", "Экраны"),
    (
        "хранилище",
        "storage",
        "Хранилища",
        "что хранится и как это понимать",
        "Хранилища",
    ),
    (
        "фоновая работа",
        "jobs",
        "Фоновая работа",
        "что {svc} делает сам",
        "Фоновая работа",
    ),
    (
        "настройки",
        "settings",
        "Настройки",
        "один документ на все настройки",
        "Настройки",
    ),
    ("проблема", "problems", "Проблемы", "что не так и насколько важно", "Проблемы"),
    (
        "срез",
        "processes",
        "В процессах",
        "шаги {svc} в каждом процессе, по порядку стрелок",
        "Срезы",
    ),
)
# Типы документов, которые встают блоками в справочник процесса.
REF_TYPES = (
    "метод",
    "функция пакета",
    "экран",
    "хранилище",
    "связь",
    "настройки",
    "проблема",
    "фоновая работа",
)
# Ссылка на документ такого типа рисуется ключом — моноширинной плашкой.
KEY_TYPES = ("метод", "экран", "хранилище", "функция пакета", "объект")
TYPE_ICON = {
    "сервис": "service",
    "объект": "object",
    "связь": "link",
    "метод": "method",
    "функция пакета": "method",
    "экран": "screen",
    "хранилище": "db",
    "фоновая работа": "job",
    "настройки": "setting",
    "проблема": "problem",
    "процесс": "process",
    "срез": "slice",
    "изменение": "change",
    "блок работ": "block",
}
WORDS = {
    "документ": ("документ", "документа", "документов"),
    "этап": ("этап", "этапа", "этапов"),
    "стрелка": ("стрелка", "стрелки", "стрелок"),
    "шаг": ("шаг", "шага", "шагов"),
    "метод": ("метод", "метода", "методов"),
    "экран": ("экран", "экрана", "экранов"),
    "хранилище": ("хранилище", "хранилища", "хранилищ"),
    "функция": ("функция", "функции", "функций"),
    "процесс": ("процесс", "процесса", "процессов"),
    "сервис": ("сервис", "сервиса", "сервисов"),
    "объект": ("объект", "объекта", "объектов"),
    "пакет": ("пакет", "пакета", "пакетов"),
    "проблема": ("проблема", "проблемы", "проблем"),
    "блок": ("блок", "блока", "блоков"),
    "волна": ("волна", "волны", "волн"),
    "вопрос": ("вопрос", "вопроса", "вопросов"),
    "колонка": ("колонка", "колонки", "колонок"),
    "правка": ("правка", "правки", "правок"),
    "группа": ("группа", "группы", "групп"),
    "срез": ("срез", "среза", "срезов"),
    "новый": ("новый", "новых", "новых"),
    "меняется": ("меняется", "меняются", "меняются"),
    "уходит": ("уходит", "уходят", "уходят"),
}
# Поля связей шага: их изменение — изменение шага.
STEP_FIELDS = ("Обрабатывает", "Читает", "Пишет", "Зовёт", "Проблемы")
# Пункт «Ответы:» и «Ошибки:» метода: «422 `TOO_MANY_ITEMS` — когда».
ANSWER_RE = re.compile(r"^(\d{3})\s*(?:`([^`]+)`)?\s*—\s*(.*)$")


# ─── мелкие помощники ──────────────────────────────────────────────────────────────────────────────


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def plural(n: int, forms: tuple[str, str, str]) -> str:
    """Форма слова при числе: 1 стрелка, 2 стрелки, 5 стрелок."""
    tens, ones = abs(n) % 100, abs(n) % 10
    if ones == 1 and tens != 11:
        return forms[0]
    if 2 <= ones <= 4 and not 12 <= tens <= 14:
        return forms[1]
    return forms[2]


def count(n: int, word: str) -> str:
    return f"{n} {plural(n, WORDS[word])}"


def ic(name: str, cls: str = "ic", style: str = "") -> str:
    style = f' style="{style}"' if style else ""
    return f'<svg class="{cls}"{style}><use href="#i-{name}"/></svg>'


def block_id(rel: str) -> str:
    """id блока документа на странице: из пути в мире — «d-orders-storage-orders»."""
    return "d-" + re.sub(r"[^A-Za-z0-9_-]+", "-", rel.removesuffix(".md"))


def spot_id(base: str, anchor: str) -> str:
    """id раздела внутри блока: «<id блока>--<якорь>»."""
    return f"{base}--{anchor}" if base and anchor else base or anchor


def step_id(doc: Doc, anchor: str) -> str:
    """id шага, нарисованного под стрелкой на странице процесса."""
    return "s-" + spot_id(block_id(doc.rel)[2:], anchor)


def masked(text: str) -> str:
    """Текст той же длины с закрытым содержимым `кода`: ссылки в коде не ищутся (как в mapdoc)."""
    return mapdoc.CODE_SPAN_RE.sub(
        lambda m: "`" + mapdoc.FILL * (len(m.group(0)) - 2) + "`", text
    )


PLAIN_RE = re.compile(r"(`[^`]*`)|\*\*([^*]+)\*\*")


def plain(text: str) -> str:
    """Текст md без ссылок в html: `код` и **жирное**."""
    out, pos = [], 0
    for found in PLAIN_RE.finditer(text):
        out.append(esc(text[pos : found.start()]))
        pos = found.end()
        if found.group(1):
            out.append(f"<code>{esc(found.group(1)[1:-1])}</code>")
        else:
            out.append(f"<b>{esc(found.group(2))}</b>")
    out.append(esc(text[pos:]))
    return "".join(out)


def bare(text: str) -> str:
    """Текст md без разметки — для оглавлений, подсказок и поиска: ссылка — её текстом, код — без кавычек."""
    text = mapdoc.LINK_RE.sub(lambda m: m.group(1), text)
    return text.replace("`", "").replace("**", "")


def row2(label: str, content: str) -> str:
    return (
        f'<div class="row2"><span class="lbl">{esc(label)}</span>{content}</div>'
        if content
        else ""
    )


def auto(*rows: str) -> str:
    """Серая полоса блока: вынутое из кода или собранное по ссылкам."""
    rows = tuple(row for row in rows if row)
    return f'<div class="auto">{"".join(rows)}</div>' if rows else ""


def chg(state: str, word: str = "") -> str:
    """Отметка изменения: знак, слово и фон."""
    return (
        f'<span class="chg" data-state="{state}">{esc(word or CHG[state])}</span>'
        if state
        else ""
    )


def code_spans(part: Section, cls: str = "mono") -> str:
    """Ссылки «Код:» раздела: коротко — файл и функция, полный путь — в подсказке."""
    out = []
    for ref in part.code:
        tail = f"::{ref.name}" if ref.name else ""
        short = posixpath.basename(ref.path) + tail
        out.append(
            f'<span class="{cls}" title="{esc(ref.path + tail)}">{esc(short)}</span>'
        )
    out += [f'<span class="{cls}">{esc(live)}</span>' for live in part.live]
    return "".join(out)


def legend_kinds(kinds: list[str]) -> str:
    """Обозначения видов связи: линия своим цветом и штрихом и слово."""
    items = [
        f'<span class="k" data-kind="{KINDS[k]}"><i></i>{esc(k)}</span>'
        for k in kinds
        if k in KINDS
    ]
    return (
        f'<div class="g"><span class="lbl">Вид связи</span>{"".join(items)}</div>'
        if items
        else ""
    )


LEGEND_PROCESS = (
    '<div class="g"><span class="lbl">Процесс</span><span class="st" data-state="works">работает</span>'
    '<span class="st" data-state="partly">частично</span><span class="st" data-state="broken">не работает</span></div>'
)
LEGEND_PROBLEM = (
    '<div class="g"><span class="lbl">Проблема</span><span class="sev" data-state="high">высокая</span>'
    '<span class="sev" data-state="mid">средняя</span><span class="sev" data-state="low">низкая</span></div>'
)
LEGEND_AUTO = (
    '<div class="g"><span class="lbl">Серая полоса в блоке</span>'
    "<span>вынуто из кода или собрано по ссылкам, руками не пишется</span></div>"
)


# ─── сравнение «как будет» с «как есть» ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Mark:
    """Отметка у места документа «как будет»."""

    state: str = ""  # "" — как было | new | changes | gone
    was: str = ""  # у changes — прежний текст md


SAME = Mark()
NEW = Mark("new")
GONE = Mark("gone")


def item_key(text: str) -> str:
    """По чему узнаётся строка списка: то, что стоит до « — »."""
    return text.split(" — ", 1)[0].strip()


def pair(
    new: list[str], old: list[str], keyed: bool, least: float
) -> list[tuple[str, Mark]]:
    """Сравнение двух списков строк: что осталось, что новое, что изменилось (со строкой «было») и что ушло.
    Строки узнаются по ключу до « — » (keyed) или по похожести не ниже least. Ушедшие — в конце."""
    rest = list(old)
    out: list[tuple[str, Mark] | None] = []
    for text in new:
        if text in rest:
            rest.remove(text)
            out.append((text, SAME))
        else:
            out.append(None)
    for i, text in enumerate(new):
        if out[i] is not None:
            continue
        twin = next((t for t in rest if keyed and item_key(t) == item_key(text)), None)
        if twin is None:
            twin = next(
                (t for t in rest if t.startswith(text) or text.startswith(t)), None
            )
        if twin is None and rest:
            best = max(
                rest, key=lambda t: difflib.SequenceMatcher(None, t, text).ratio()
            )
            alone = len(rest) == 1 and out.count(None) == 1 and not keyed
            if alone or difflib.SequenceMatcher(None, best, text).ratio() >= least:
                twin = best
        if twin is None:
            out[i] = (text, NEW)
            continue
        rest.remove(twin)
        same_key = keyed and " — " in twin and item_key(twin) == item_key(text)
        out[i] = (text, Mark("changes", twin.split(" — ", 1)[1] if same_key else twin))
    return [x for x in out if x is not None] + [(text, GONE) for text in rest]


class Cmp:
    """Сравнение документа «как будет» с тем же документом «как есть»: по разделам, полям, строкам списков и текста.
    Без прежнего документа (страницы «как есть», новый документ) отметок нет."""

    def __init__(self, old: Doc | None = None):
        self.old = old

    def part(self, sec: Section) -> Section | None:
        """Тот же раздел в прежнем документе: по якорю, без якоря — по заголовку; None — раздела не было."""
        if self.old is None:
            return None
        if sec.level == 1:
            return self.old.top
        for cand in self.old.sections:
            if sec.anchor and cand.anchor == sec.anchor:
                return cand
            if (
                not sec.anchor
                and not cand.anchor
                and (cand.level, cand.title) == (sec.level, sec.title)
            ):
                return cand
        return None

    def section(self, sec: Section) -> Mark:
        if self.old is None:
            return SAME
        was = self.part(sec)
        if was is None:
            return NEW
        return SAME if was.title == sec.title else Mark("changes", was.title)

    def gone_sections(self, doc: Doc, kind: str) -> list[Section]:
        """Разделы этого вида, которые были в прежнем документе, а в новом их нет."""
        if self.old is None:
            return []
        now = Cmp(doc)
        return [
            sec
            for sec in self.old.sections
            if sec.kind == kind and now.part(sec) is None
        ]

    def value(self, sec: Section, name: str) -> Mark:
        """Отметка поля раздела: новое, изменилось (было — прежнее значение) или как было."""
        was = self.part(sec)
        now = sec.get(name)
        if was is None or now is None:
            return SAME
        before = was.get(name)
        if before is None:
            return NEW
        if (before.value, before.items) == (now.value, now.items):
            return SAME
        return Mark("changes", before.value or "; ".join(before.items))

    def gone_fields(self, sec: Section, names: tuple[str, ...]) -> list[mapdoc.Field]:
        was = self.part(sec)
        if was is None:
            return []
        return [f for f in was.fields if f.name in names and sec.get(f.name) is None]

    def items(self, sec: Section, name: str) -> list[tuple[str, Mark]]:
        """Пункты поля-списка с отметками; ушедшие — в конце."""
        now = sec.get(name)
        items = now.items if now else []
        was = self.part(sec)
        if was is None:
            return [(text, SAME) for text in items]
        before = was.get(name)
        return pair(items, before.items if before else [], keyed=True, least=0.6)

    def lines(self, sec: Section) -> list[tuple[str, Mark]]:
        """Строки текста раздела с отметками; ушедшие — в конце."""
        was = self.part(sec)
        if was is None:
            return [(text, SAME) for text in sec.text]
        return pair(sec.text, was.text, keyed=False, least=0.35)


NOCMP = Cmp()


# ─── место сборки ──────────────────────────────────────────────────────────────────────────────────


@dataclass
class Ctx:
    """Где сейчас рисуем: страница, её мир и что на ней уже стоит."""

    world: str  # мир страницы: ASIS | TOBE
    page: str  # путь страницы от html/: «ASIS/orders/service.html»
    # документы, нарисованные на этой странице: путь от md/ → id блока; "" — главный документ страницы
    here: dict[str, str] = field(default_factory=dict)
    # разделы, нарисованные вне блока своего документа (шаги под стрелками): (путь от md/, якорь) → id
    spots: dict[tuple[str, str], str] = field(default_factory=dict)
    svc: str = ""  # сервис, чей текст рисуем: ключ чужого сервиса получает приставку с его именем
    callee: bool = True  # ставить ли у ключа связи приставку «кого зовут»
    cmp: Cmp = NOCMP  # сравнение с «как есть» — у блоков страницы изменения


class BuildError(Exception):
    """Сборка невозможна: текст — что не так."""


@dataclass
class Frame:
    """Рамка блока документа: что стоит вокруг содержимого, одинаково у всех типов."""

    state: str = ""  # документ в изменении: new | changes | gone
    why: str = ""  # у уходящего — почему уходит (html)
    owner: bool = True  # писать ли в шапке блока имя сервиса: на странице самого сервиса оно лишнее
    wide: bool = False  # блок во всю ширину раздела
    cut: bool = (
        False  # срез — строками «стрелка, шаг, что делает», как на странице сервиса
    )
    only: set[str] | None = (
        None  # настройки: показать только эти якоря (справочник процесса); None — все
    )


def field_links(*fields: mapdoc.Field | None) -> list[tuple[str, str]]:
    """Ссылки md в значениях полей: (текст, цель как написана)."""
    out = []
    for one in fields:
        for source in [one.value, *one.items] if one else []:
            for found in mapdoc.LINK_RE.finditer(masked(source)):
                out.append(
                    (
                        source[found.start(1) : found.end(1)],
                        source[found.start(2) : found.end(2)],
                    )
                )
    return out


class Site:
    """Сборка одной карты: модель, общие расчёты, вёрстка блоков и страниц, ошибки."""

    def __init__(self, model: Model):
        self.model = model
        self.errors: list[str] = []
        # документ (путь от md/) → страницы, на которых он стоит
        self.placed: dict[str, set[str]] = {}
        self.change = model.docs.get("TOBE/change.md")
        # уходящие документы «как есть»: путь в мире → ссылка раздела «Уходят»
        self.gone = {
            ln.to_path: ln
            for ln in mapdoc.gone(model)
            if f"ASIS/{ln.to_path}" in model.docs
        }
        self._facts: dict[str, dict] = {}
        self._texts: dict[str, str] = {}
        registry = list(model.services)
        found = [
            doc.service
            for doc in model.docs.values()
            if doc.world == "ASIS" and doc.type == "сервис"
        ]
        self.services = sorted(
            found,
            key=lambda name: (
                registry.index(name) if name in registry else len(registry),
                name,
            ),
        )

    # ── реестр и общие расчёты ──

    def error(self, text: str) -> None:
        if text not in self.errors:
            self.errors.append(text)

    def kind(self, service: str) -> str:
        """Вид сервиса из реестра: service | frontend | package."""
        return str((self.model.services.get(service) or {}).get("kind") or "service")

    def kind_word(self, service: str) -> str:
        return {"frontend": "интерфейс", "package": "пакет"}.get(
            self.kind(service), "сервис"
        )

    def svc_icon(self, service: str) -> str:
        return {"frontend": "app", "package": "pkg"}.get(self.kind(service), "service")

    def docs_of(self, service: str, world: str = "ASIS") -> dict[str, list[Doc]]:
        """Документы папки сервиса по типам, без самого сервиса и собранного оглавления."""
        found = mapdoc.service_docs(self.model, service, world)
        return {
            name: docs
            for name, docs in found.items()
            if name not in ("сервис", "оглавление", "система")
        }

    def proc_groups(self) -> list[tuple[str, list[Process]]]:
        """Процессы «как есть» по группам: группы — в порядке настроек проекта, остальные — по алфавиту."""
        order = [str(g) for g in self.model.settings.get("process_groups") or []]
        groups: dict[str, list[Process]] = {}
        for proc in mapdoc.processes(self.model, "ASIS"):
            groups.setdefault(self.model.docs[proc.doc].top.value("Группа"), []).append(
                proc
            )
        keys = sorted(
            groups, key=lambda g: (order.index(g) if g in order else len(order), g)
        )
        return [(key, groups[key]) for key in keys]

    def works(self, proc: Process) -> tuple[str, str, str]:
        """«Работает ли сейчас» процесса: (имя состояния, слово, остальной текст поля)."""
        value = self.model.docs[proc.doc].top.value("Работает ли сейчас")
        word, _, rest = value.partition(";")
        state, label = WORKS.get(word.strip().lower(), ("", word.strip()))
        return state, label, rest.strip()

    def callee(self, doc: Doc) -> tuple[str, str]:
        """Кого зовёт связь: (имя, вид линии) — сервис системы («request») или внешний провайдер («external»)."""
        value = doc.top.value("Кого")
        found = mapdoc.LINK_RE.search(masked(value))
        if found:
            return value[found.start(1) : found.end(1)], "request"
        return value.partition(":")[2].strip() or value, "external"

    def facts(self, service: str) -> dict[str, dict]:
        """Факты кода сервиса из md/ASIS/<сервис>/.facts.json: методы по ключу «МЕТОД путь», таблицы и настройки
        по имени. Файла нет — пустые словари: в полосе «из кода» остаются только ссылки «Код:»."""
        if service not in self._facts:
            out: dict[str, dict] = {"methods": {}, "tables": {}, "settings": {}}
            path = self.model.root / "md" / "ASIS" / service / ".facts.json"
            data: object = {}
            if path.is_file():
                try:
                    data = json.loads(path.read_text(encoding="utf-8-sig"))
                except (OSError, ValueError) as error:
                    self.error(f"md/ASIS/{service}/.facts.json · не читается: {error}")
            for part in data.values() if isinstance(data, dict) else ():
                if not isinstance(part, dict):
                    continue
                for one in part.get("methods") or []:
                    out["methods"][
                        f"{one.get('method', '')} {one.get('path', '')}".strip()
                    ] = one
                for one in part.get("tables") or []:
                    out["tables"][str(one.get("name", ""))] = one
                for one in part.get("settings") or []:
                    out["settings"][str(one.get("name", ""))] = one
            self._facts[service] = out
        return self._facts[service]

    # ── ссылки ──

    def find(self, world: str, src: Doc, to_world: str, to_path: str) -> Doc | None:
        """Документ, на который ведёт ссылка из src, если смотреть из мира world: мир назван в пути — только он;
        иначе «как будет» ищет сначала в TOBE, потом в ASIS, а «как есть» — только в ASIS (как mapdoc.target)."""
        if to_world:
            order: tuple[str, ...] = (to_world,)
        elif "TOBE" in (world, src.world):
            order = ("TOBE", "ASIS")
        else:
            order = ("ASIS",)
        for where in order:
            doc = self.model.docs.get(f"{where}/{to_path}")
            if doc is not None:
                return doc
        return None

    def home(self, doc: Doc, world: str = "ASIS") -> tuple[str, str] | None:
        """Страница-дом документа и id его блока на ней ("" — главный документ страницы); None — дома нет."""
        if not doc.type:
            return None
        if doc.world == "TOBE" or (world == "TOBE" and doc.rel in self.gone):
            if doc.type == "изменение":
                return CHANGE, ""
            return CHANGE, doc.name if doc.type == "блок работ" else block_id(doc.rel)
        if doc.type == "система":
            return SYSTEM, ""
        if doc.type == "процесс":
            return f"ASIS/_processes/{doc.name}.html", ""
        if doc.service not in self.services:
            return None
        page = f"ASIS/{doc.service}/service.html"
        return page, "" if doc.type in ("сервис", "оглавление") else block_id(doc.rel)

    def rel_url(self, ctx: Ctx, page: str, frag: str = "") -> str:
        """Адрес страницы page (путь от html/) со страницы ctx.page."""
        if page == ctx.page:
            return f"#{frag}" if frag else posixpath.basename(page)
        url = posixpath.relpath(page, posixpath.dirname(ctx.page))
        return f"{url}#{frag}" if frag else url

    def url(self, ctx: Ctx, doc: Doc, anchor: str = "") -> tuple[str, str]:
        """Куда ведёт ссылка на документ или его раздел: (адрес, id блока этой страницы или ""). Документ нарисован
        на этой странице — ссылка на его блок здесь; иначе — на страницу-дом. Дома нет — ошибка сборки."""
        if (doc.path, anchor) in ctx.spots:
            spot = ctx.spots[(doc.path, anchor)]
            return f"#{spot}", spot
        if doc.path in ctx.here:
            base = ctx.here[doc.path]
            if not base:
                return (f"#{anchor}" if anchor else posixpath.basename(ctx.page)), ""
            return f"#{spot_id(base, anchor)}", base
        found = self.home(doc, ctx.world)
        if found is None:
            self.error(
                f"md/{doc.path} · у документа нет дома: он не стоит ни на одной странице, а на него ссылаются"
            )
            return "", ""
        page, base = found
        return self.rel_url(ctx, page, spot_id(base, anchor)), ""

    def a_tag(
        self, ctx: Ctx, doc: Doc, anchor: str, label: str, keys: bool = True
    ) -> str:
        """Ссылка на документ карты: ключом — у объектов с именем из кода, обычной ссылкой — у остальных."""
        href, ref = self.url(ctx, doc, anchor)
        if not href:
            return label
        data = f' data-ref="{esc(ref)}"' if ref else ""
        is_key = doc.type in KEY_TYPES or (
            doc.type in ("связь", "настройки") and bool(anchor)
        )
        if not (keys and is_key):
            return f'<a href="{esc(href)}"{data}>{label}</a>'
        owner = ""
        if doc.type == "связь":
            owner = self.callee(doc)[0] if ctx.callee else ""
        elif doc.service != ctx.svc:
            owner = doc.service
        owner = f'<span class="v">{esc(owner)}</span>' if owner else ""
        return f'<a class="key" href="{esc(href)}"{data}>{owner}{label}</a>'

    def target(self, ctx: Ctx, src: Doc, raw: str) -> tuple[Doc | None, str, str]:
        """Цель ссылки md, как она написана в документе src: (документ карты, якорь, где цель). Документа нет
        или в нём нет якоря — ошибка сборки."""
        scope, to_world, to_path, anchor = mapdoc.link_target(
            src.world, src.rel, raw, self.model.root.name
        )
        if scope != mapdoc.IN_MAP:
            return None, anchor, scope
        doc = self.find(ctx.world, src, to_world, to_path)
        if doc is None:
            self.error(f"md/{src.path} · ссылка «{raw}»: такого документа в карте нет")
        elif anchor and anchor not in doc.anchors():
            self.error(
                f"md/{src.path} · ссылка «{raw}»: в md/{doc.path} нет якоря #{anchor}"
            )
            return None, anchor, scope
        return doc, anchor, scope

    def link(self, ctx: Ctx, src: Doc, text: str, raw: str, keys: bool = True) -> str:
        """Ссылка md → html: на документ карты — ссылкой на его блок или страницу, на файл репо — его именем."""
        label = plain(text)
        doc, anchor, scope = self.target(ctx, src, raw)
        if scope == mapdoc.OUTSIDE:
            return f'<a href="{esc(raw)}" rel="noopener">{label}</a>'
        if scope == mapdoc.IN_REPO:
            return f'<span class="mono" title="файл репо, не документ карты">{label}</span>'
        return self.a_tag(ctx, doc, anchor, label, keys) if doc else label

    def inline(self, ctx: Ctx, src: Doc | None, text: str, keys: bool = True) -> str:
        """Строка md → html: ссылки, `код`, **жирное**. src — документ, в котором строка написана."""
        if src is None:
            return plain(text)
        out, pos = [], 0
        for found in mapdoc.LINK_RE.finditer(masked(text)):
            out.append(plain(text[pos : found.start()]))
            pos = found.end()
            out.append(
                self.link(
                    ctx,
                    src,
                    text[found.start(1) : found.end(1)],
                    text[found.start(2) : found.end(2)],
                    keys,
                )
            )
        out.append(plain(text[pos:]))
        return "".join(out)

    def doc_link(self, ctx: Ctx, link: Link, keys: bool = True) -> str:
        """Ссылка модели (стрелка процесса, поле) → html."""
        return self.link(ctx, self.model.docs[link.doc], link.text, link.raw, keys)

    # ── собранное по ссылкам ──

    def who(self, ctx: Ctx, links: list[Link], cols: bool = False) -> str:
        """Кто ссылается — словами со ссылками: «orders — «Записывает заказ», «Списывает деньги»». cols — дописать,
        на какие колонки или настройки ведёт ссылка."""
        seen: dict[tuple[str, str], list[str]] = {}
        for ln in links:
            notes = seen.setdefault((ln.doc, ln.anchor), [])
            if cols and ln.to_anchor and ln.to_anchor not in notes:
                notes.append(ln.to_anchor)
        groups: dict[str, list[str]] = {}
        for (path, anchor), notes in seen.items():
            doc = self.model.docs[path]
            part = doc.section(anchor)
            name = f"«{plain(part.title)}»" if part else f"«{plain(doc.title)}»"
            if doc.type == "срез" and part:
                text = self.a_tag(ctx, doc, anchor, name, keys=False)
            elif doc.type == "фоновая работа":
                text = "фоновая работа " + self.a_tag(
                    ctx, doc, "", f"«{plain(doc.title)}»", keys=False
                )
            elif doc.type in KEY_TYPES:
                text = self.a_tag(
                    replace(ctx, svc=doc.service), doc, "", plain(doc.title)
                )
            elif doc.type == "связь":
                text = "связь " + self.a_tag(
                    ctx, doc, anchor if part else "", plain(doc.title), keys=False
                )
            else:
                text = self.a_tag(ctx, doc, anchor if part else "", name, keys=False)
            if notes:
                text += f' <span class="mono">{esc(", ".join(notes))}</span>'
            owner = doc.service if doc.service != ctx.svc else ""
            groups.setdefault(owner, []).append(text)
        parts = [
            (f"{esc(owner)} — " if owner else "") + ", ".join(items)
            for owner, items in groups.items()
        ]
        return f"<span>{'; '.join(parts)}</span>" if parts else ""

    def arrow_link(self, ctx: Ctx, pdoc: Doc, arrow: Arrow) -> str:
        """Номер стрелки ссылкой на её строку: на странице процесса или в блоке процесса на странице изменения."""
        if pdoc.path in ctx.here:
            href = "#" + spot_id(ctx.here[pdoc.path], f"a-{arrow.id}")
        else:
            page, base = self.home(pdoc, ctx.world) or ("", "")
            href = (
                self.rel_url(ctx, page, spot_id(base, f"a-{arrow.id}")) if page else ""
            )
        return (
            f'<a href="{esc(href)}">{esc(arrow.number)}</a>'
            if href
            else esc(arrow.number)
        )

    def in_procs(
        self, ctx: Ctx, doc: Doc, anchor: str | None = None, label: str = "в процессах"
    ) -> str:
        """Строка «в процессах»: процессы, чьи стрелки или шаги ссылаются на документ, с номерами стрелок."""
        parts = []
        for one in mapdoc.doc_processes(self.model, doc.rel, anchor, ctx.world):
            proc = mapdoc.process(self.model, one.process, ctx.world)
            if proc is None:
                continue
            pdoc = self.model.docs[proc.doc]
            text = self.a_tag(ctx, pdoc, "", esc(one.title), keys=False)
            if one.arrows:
                numbers = ", ".join(
                    self.arrow_link(ctx, pdoc, arrow) for arrow in one.arrows
                )
                text += f" — {plural(len(one.arrows), ('стрелка', 'стрелки', 'стрелки'))} {numbers}"
            parts.append(text)
        return row2(label, f"<span>{'; '.join(parts)}</span>") if parts else ""

    # ── части блока ──

    def was(self, ctx: Ctx, mark: Mark) -> str:
        """Строка «было» под изменённым местом."""
        if mark.state != "changes" or not mark.was:
            return ""
        return f'<span class="was"><span class="lbl">было:</span>{self.inline(ctx, ctx.cmp.old, mark.was)}</span>'

    def marked(
        self, ctx: Ctx, doc: Doc, text: str, mark: Mark, tag: str, quiet: bool = False
    ) -> str:
        """Строка текста или пункт списка с отметкой изменения и строкой «было». quiet — у изменённой строки
        слова «меняется» нет: оно уже стоит у заголовка шага."""
        if mark.state == "gone":
            body = self.inline(ctx, ctx.cmp.old, text)
            return f'<{tag} data-state="gone">{chg("gone")}<span class="gone-t">{body}</span></{tag}>'
        state = f' data-state="{mark.state}"' if mark.state else ""
        word = "" if quiet and mark.state == "changes" else chg(mark.state)
        return f"<{tag}{state}>{word}{self.inline(ctx, doc, text)}{self.was(ctx, mark)}</{tag}>"

    def paras(self, ctx: Ctx, doc: Doc, sec: Section, quiet: bool = False) -> str:
        """Текст раздела: абзацы и списки, с отметками изменений."""
        out: list[str] = []
        items: list[str] = []
        for text, mark in ctx.cmp.lines(sec):
            if text.strip().startswith("```"):
                continue
            item = mapdoc.ITEM_RE.match(text)
            if item:
                items.append(self.marked(ctx, doc, item.group(1), mark, "li", quiet))
                continue
            if items:
                out.append(f'<ul class="ul">{"".join(items)}</ul>')
                items = []
            out.append(self.marked(ctx, doc, text, mark, "p", quiet))
        if items:
            out.append(f'<ul class="ul">{"".join(items)}</ul>')
        return "".join(out)

    def text_line(self, ctx: Ctx, doc: Doc, sec: Section) -> tuple[str, bool]:
        """Текст раздела одной ячейкой таблицы: (html, есть ли в нём изменения)."""
        parts, changed = [], False
        for text, mark in ctx.cmp.lines(sec):
            changed = changed or bool(mark.state)
            if mark.state == "gone":
                parts.append(
                    f'<span class="gone-t">{self.inline(ctx, ctx.cmp.old, text)}</span>'
                )
            else:
                parts.append(self.inline(ctx, doc, text) + self.was(ctx, mark))
        return " ".join(parts), changed

    def ul(self, ctx: Ctx, doc: Doc, sec: Section, name: str, cls: str = "ul") -> str:
        items = [
            self.marked(ctx, doc, text, mark, "li")
            for text, mark in ctx.cmp.items(sec, name)
        ]
        return f'<ul class="{cls}">{"".join(items)}</ul>' if items else ""

    def dl(
        self,
        ctx: Ctx,
        doc: Doc,
        sec: Section,
        names: tuple[str, ...],
        own: dict[str, str] | None = None,
        lead: str = "",
        tail: str = "",
    ) -> str:
        """Поля раздела парами «имя — значение», с отметками изменений; поля-списки — списком. own — готовая
        вёрстка значения поля; lead и tail — готовые пары до и после полей."""
        rows = [lead] if lead else []
        for name in names:
            now = sec.get(name)
            if now is None:
                continue
            mark = ctx.cmp.value(sec, name)
            if own and name in own:
                state = mark.state if mark.state == "new" else ""
                rows.append(
                    f'<dt class="lbl">{esc(name)}{chg(state)}</dt><dd>{own[name]}</dd>'
                )
            elif now.items and not now.value:
                state = mark.state if mark.state == "new" else ""
                rows.append(
                    f'<dt class="lbl">{esc(name)}{chg(state)}</dt><dd>{self.ul(ctx, doc, sec, name)}</dd>'
                )
            else:
                value = self.inline(ctx, doc, now.value) + self.was(ctx, mark)
                rows.append(
                    f'<dt class="lbl">{esc(name)}{chg(mark.state)}</dt><dd>{value}</dd>'
                )
        for old in ctx.cmp.gone_fields(sec, names):
            value = self.inline(ctx, ctx.cmp.old, old.value or "; ".join(old.items))
            rows.append(
                f'<dt class="lbl">{esc(old.name)}{chg("gone")}</dt><dd class="gone-t">{value}</dd>'
            )
        if tail:
            rows.append(tail)
        return f'<dl class="dl">{"".join(rows)}</dl>' if rows else ""

    def rel(self, ctx: Ctx, doc: Doc, sec: Section, code: bool = True) -> str:
        """Строка связей шага, метода или работы: что обрабатывает, читает, пишет, зовёт — ключами; в конце — код."""
        names = ("Обрабатывает", "Читает", "Пишет", "Зовёт")
        out = []
        for name in names:
            now = sec.get(name)
            if now is None:
                continue
            out.append(
                f'<span class="lbl">{name.lower()}</span>{chg(ctx.cmp.value(sec, name).state)}'
            )
            out += [
                self.inline(ctx, doc, part)
                for part in [*mapdoc.split_dots(now.value), *now.items]
            ]
        for old in ctx.cmp.gone_fields(sec, names):
            out.append(
                f'{chg("gone")}<span class="lbl gone-t">{old.name.lower()}</span>'
            )
            out.append(
                f'<span class="gone-t">{esc(bare(old.value or "; ".join(old.items)))}</span>'
            )
        if code:
            out.append(code_spans(sec, "code"))
        out = [piece for piece in out if piece]
        return f'<div class="rel">{"".join(out)}</div>' if out else ""

    def flags(self, ctx: Ctx, doc: Doc, sec: Section) -> str:
        """Проблемы раздела: важность и ссылка на документ проблемы; ушедшая — зачёркнута."""
        now, was = sec.get("Проблемы"), ctx.cmp.part(sec)
        before = was.get("Проблемы") if was else None
        had = {raw for _, raw in field_links(before)}
        out = []
        for text, raw in field_links(now):
            target = self.target(ctx, doc, raw)[0]
            level = target.top.value("Важность") if target else ""
            badge = (
                f'<span class="sev" data-state="{SEVERITY[level]}">{esc(level)}</span>'
                if level in SEVERITY
                else ""
            )
            mark = chg("new") if was is not None and raw not in had else ""
            out.append(
                f'<div class="flag">{mark}{badge}{self.link(ctx, doc, text, raw, keys=False)}</div>'
            )
        have = {raw for _, raw in field_links(now)}
        for text, raw in field_links(before):
            if raw not in have:
                gone = f'<span class="gone-t">проблема «{plain(text)}»</span>'
                out.append(
                    f'<div class="flag" data-state="gone">{chg("gone")}{gone}</div>'
                )
        return "".join(out)

    def frame(
        self,
        ctx: Ctx,
        doc: Doc,
        fr: Frame,
        *,
        kind: str,
        icon: str,
        title: str,
        meta: list[str],
        body: str,
        autos: str = "",
        mono: bool = False,
        attrs: str = "",
        head: bool = True,
    ) -> str:
        """Блок документа: шапка (значок, заголовок, тип и сервис, отметка изменения), содержимое, серые полосы,
        внизу — адрес md и кнопка «скопировать»."""
        base = ctx.here.get(doc.path) or block_id(doc.rel)
        self.placed.setdefault(doc.path, set()).add(ctx.page)
        if fr.owner and doc.service:
            found = self.home(doc, "ASIS") if doc.world == "ASIS" else None
            if found and found[0] != ctx.page and not fr.state:
                href = self.rel_url(ctx, found[0], found[1])
                meta = [
                    *meta,
                    f'<a href="{esc(href)}" title="блок на странице сервиса">{esc(doc.service)}</a>',
                ]
            else:
                meta = [*meta, esc(doc.service)]
        word = {"new": "новый", "changes": "меняется", "gone": "уходит"}.get(
            fr.state, ""
        )
        header = ""
        if head:
            cls = ' class="mono"' if mono else ""
            header = (
                f'<header>{icon}<h3{cls}>{title}</h3><span class="meta">{" · ".join(meta)}</span>'
                f"{chg(fr.state, word)}</header>"
            )
        if fr.why:
            body = (
                f'<dl class="dl"><dt class="lbl">Почему уходит</dt><dd>{fr.why}</dd></dl>'
                + body
            )
        state = f' data-state="{fr.state}"' if fr.state else ""
        path = f"md/{doc.path}"
        copy = f"{self.model.root.name}/{path}"
        footer = (
            f'<footer><span class="mono">{esc(path)}</span><button class="copy" type="button" data-copy="{esc(copy)}"'
            f' aria-label="Скопировать адрес документа">{ic("copy")}</button></footer>'
        )
        cls = "blk wide" if fr.wide else "blk"
        inner = f'<div class="bd">{body}</div>' if body else ""
        return (
            f'<article class="{cls}" id="{esc(base)}" data-type="{kind}"{state}{attrs}>'
            f"{header}{inner}{autos}{footer}</article>"
        )

    # ── блоки документов: у каждого типа своя вёрстка ──

    def block(self, ctx: Ctx, doc: Doc, fr: Frame | None = None) -> str:
        """Блок документа в вёрстке его типа. Внутри блока «свой» сервис — сервис документа."""
        render = {
            "объект": self.b_object,
            "метод": self.b_method,
            "функция пакета": self.b_export,
            "экран": self.b_screen,
            "хранилище": self.b_storage,
            "связь": self.b_link,
            "фоновая работа": self.b_job,
            "настройки": self.b_settings,
            "проблема": self.b_problem,
            "срез": self.b_slice,
            "процесс": self.b_process,
        }.get(doc.type, self.b_generic)
        return render(replace(ctx, svc=doc.service or ctx.svc), doc, fr or Frame())

    def base(self, ctx: Ctx, doc: Doc) -> str:
        return ctx.here.get(doc.path) or block_id(doc.rel)

    def sec_state(
        self, ctx: Ctx, sec: Section, names: tuple[str, ...] = STEP_FIELDS
    ) -> str:
        """Отметка раздела целиком: новый, изменился (заголовок, текст или поля) или как был."""
        mark = ctx.cmp.section(sec)
        if mark.state or ctx.cmp.part(sec) is None:
            return mark.state
        changed = any(m.state for _, m in ctx.cmp.lines(sec)) or any(
            ctx.cmp.value(sec, n).state for n in names
        )
        return "changes" if changed or ctx.cmp.gone_fields(sec, names) else ""

    def answer_row(self, ctx: Ctx, doc: Doc, text: str, mark: Mark, diff: bool) -> str:
        """Строка таблицы ответов и ошибок метода: «код `ИМЯ` — когда»."""
        src = ctx.cmp.old if mark.state == "gone" else doc
        found = ANSWER_RE.match(text)
        state = f' data-state="{mark.state}"' if mark.state else ""
        first = f'<td class="m">{chg(mark.state)}</td>' if diff else ""
        cls = ' class="gone-t"' if mark.state == "gone" else ""
        if not found:
            return f'<tr{state}>{first}<td colspan="3"{cls}>{self.inline(ctx, src, text)}{self.was(ctx, mark)}</td></tr>'
        when = self.inline(ctx, src, found.group(3)) + self.was(ctx, mark)
        name = esc(found.group(2) or "—")
        return f'<tr{state}>{first}<td class="c">{found.group(1)}</td><td class="c">{name}</td><td{cls}>{when}</td></tr>'

    def choices(self, ctx: Ctx, src: Doc, values: str) -> str:
        """Значения свойства: перечень «A» / «B» — плашками, остальное — текстом."""
        if re.fullmatch(r"«[^«»]*»(?: / «[^«»]*»)*", values.strip()):
            return " ".join(
                f'<span class="chip">{esc(one)}</span>'
                for one in mapdoc.CHOICE_RE.findall(values)
            )
        return self.inline(ctx, src, values)

    def obj_part(
        self,
        ctx: Ctx,
        doc: Doc,
        sec: Section,
        head: tuple[str, ...],
        cells: Callable[[Doc, str], list[tuple[str, str]] | None] | None,
    ) -> str:
        """Раздел объекта таблицей: пункт — строка, ячейки даёт cells(документ строки, текст пункта) — None,
        если пункт не разобран (тогда строка — текстом во всю ширину). У документа «как будет» — отметки и
        строка «было». Раздел из одного слова «нет» — это слово; без колонок (head пуст) — списком."""
        lines = ctx.cmp.lines(sec)
        if all(text == mapdoc.NOTHING and not m.state for text, m in lines):
            return f'<p class="none">{mapdoc.NOTHING}</p>'
        if not head:
            return self.paras(ctx, doc, sec)
        diff = ctx.cmp.old is not None
        rows = []
        for text, mark in lines:
            src = ctx.cmp.old if mark.state == "gone" else doc
            found = mapdoc.ITEM_RE.match(text)
            tds = cells(src, found.group(1)) if found and cells else None
            state = f' data-state="{mark.state}"' if mark.state else ""
            gone = " gone-t" if mark.state == "gone" else ""
            first = f'<td class="m">{chg(mark.state)}</td>' if diff else ""
            if tds is None:
                tds = [("", self.inline(ctx, src, text))]
            before = mapdoc.ITEM_RE.match(mark.was)
            if before:  # «было» — пункт целиком, без «- »
                mark = replace(mark, was=before.group(1))
            tds[-1] = (tds[-1][0], tds[-1][1] + self.was(ctx, mark))
            span = f' colspan="{len(head)}"' if len(tds) < len(head) else ""
            body = "".join(
                f'<td class="{(cls + gone).strip()}"{span}>{inner}</td>'
                if cls or gone
                else f"<td{span}>{inner}</td>"
                for cls, inner in tds
            )
            rows.append(f"<tr{state}>{first}{body}</tr>")
        top = (
            '<th class="m"><span class="sr">Что изменилось</span></th>' if diff else ""
        )
        top += "".join(f"<th>{esc(name)}</th>" for name in head)
        return f"<table><thead><tr>{top}</tr></thead><tbody>{''.join(rows)}</tbody></table>"

    def b_object(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        """Объект: хранилище, свойства, переходы, действия со ссылками на методы, где видно; серой полосой —
        в каких процессах участвует: по методам его действий."""
        top = doc.top

        def prop(src: Doc, text: str) -> list[tuple[str, str]] | None:
            one = mapdoc.parse_prop(text)
            if one is None:
                return None
            return [
                ("c", esc(one.name)),
                ("", self.inline(ctx, src, one.about)),
                ("", self.inline(ctx, src, one.sets)),
                ("", self.choices(ctx, src, one.values)),
            ]

        def move(src: Doc, text: str) -> list[tuple[str, str]] | None:
            one = mapdoc.parse_move(text)
            if one is None:
                return None
            pair = f'<span class="chip">{esc(one.src)}</span> → <span class="chip">{esc(one.dst)}</span>'
            return [
                ("c", esc(one.prop)),
                ("", pair),
                ("", self.inline(ctx, src, one.action)),
                ("", self.inline(ctx, src, one.who)),
            ]

        def action(src: Doc, text: str) -> list[tuple[str, str]] | None:
            one = mapdoc.parse_action(text)
            if one is None:
                return None
            request = f'<span class="verb">{esc(one.method)}</span><span class="mono">{esc(one.path)}</span>'
            result = (
                f'<span class="lbl">{mapdoc.NOTHING}</span>'
                if one.result == mapdoc.NOTHING
                else self.inline(ctx, src, one.result)
            )
            return [
                ("", plain(one.verb)),
                ("req", request),
                ("", self.inline(ctx, src, one.who)),
                ("", result),
            ]

        parts = {sec.kind: sec for sec in doc.sections}
        tables = {
            "Свойства": (("Свойство", "Что это", "Задаёт", "Значения"), prop),
            "Переходы": (("Свойство", "Из → в", "Действие", "Кто может"), move),
            "Действия": (("Действие", "Запрос", "Кто может", "Итог"), action),
            "Где видно": ((), None),
        }
        body = self.paras(ctx, doc, top)
        storage = top.get("Хранилище")
        if storage:
            mark = ctx.cmp.value(top, "Хранилище")
            value = self.inline(ctx, doc, storage.value) + self.was(ctx, mark)
            body += f'<dl class="dl"><dt class="lbl">Хранилище{chg(mark.state)}</dt><dd>{value}</dd></dl>'
        for title in mapdoc.OBJECT_PARTS:
            sec = parts.get(title)
            if sec is None:
                continue
            head, cells = tables[title]
            inner = self.obj_part(ctx, doc, sec, head, cells)
            body += f"<h4>{chg(self.sec_state(ctx, sec, ()))}{esc(title)}</h4>{inner}"
        autos = auto(self.in_procs(ctx, doc))
        return self.frame(
            ctx,
            doc,
            replace(fr, wide=True),
            kind="object",
            icon=ic("object"),
            title=esc(doc.title),
            meta=["объект"],
            body=body,
            autos=autos,
            mono=True,
        )

    def b_method(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        top, diff = doc.top, ctx.cmp.old is not None
        verb, _, path = doc.title.partition(" ")
        title = (
            f'<span class="verb">{esc(verb)}</span>{esc(path)}'
            if path
            else esc(doc.title)
        )
        rows = [
            self.answer_row(ctx, doc, text, mark, diff)
            for name in ("Ответы", "Ошибки")
            for text, mark in ctx.cmp.items(top, name)
        ]
        table = ""
        if rows:
            first = (
                '<th class="m"><span class="sr">Что изменилось</span></th>'
                if diff
                else ""
            )
            word = "Ответ" if top.get("Ответы") else "Ошибка"
            table = (
                f"<table><thead><tr>{first}<th>{word}</th><th>Имя</th><th>Когда</th></tr></thead>"
                f"<tbody>{''.join(rows)}</tbody></table>"
            )
        body = (
            self.paras(ctx, doc, top)
            + table
            + self.dl(ctx, doc, top, ("Вид", "Доступ", "Вручную", "События", "Поля"))
            + self.rel(ctx, doc, top, code=False)
            + self.flags(ctx, doc, top)
        )
        fact = self.facts(doc.service)["methods"].get(doc.title, {})
        io = ""
        for label, key in (("запрос", "request"), ("ответ", "response")):
            names = [str(one.get("name", "")) for one in fact.get(key) or []]
            if names:
                io += f'<span class="lbl">{label}</span>' + "".join(
                    f'<span class="mono">{esc(n)}</span>' for n in names
                )
        calls = [call.link for call in mapdoc.callers(self.model, doc.rel, ctx.world)]
        autos = auto(
            row2("из кода", code_spans(top)),
            f'<div class="row2">{io}</div>' if io else "",
        ) + auto(
            row2("кто зовёт", self.who(ctx, calls)),
            row2(
                "как работает",
                self.who(ctx, mapdoc.handlers(self.model, doc.rel, ctx.world)),
            ),
            self.in_procs(ctx, doc),
        )
        group = top.value("Группа")
        meta = ["метод", *([esc(group)] if group else [])]
        return self.frame(
            ctx,
            doc,
            fr,
            kind="method",
            icon=ic("method"),
            title=title,
            meta=meta,
            body=body,
            autos=autos,
            mono=True,
        )

    def b_export(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        top = doc.top
        body = (
            self.paras(ctx, doc, top)
            + self.dl(ctx, doc, top, ("Аргументы", "Ошибки"))
            + self.rel(ctx, doc, top, code=False)
            + self.flags(ctx, doc, top)
        )
        calls = [call.link for call in mapdoc.callers(self.model, doc.rel, ctx.world)]
        autos = auto(row2("из кода", code_spans(top))) + auto(
            row2("кто зовёт", self.who(ctx, calls)), self.in_procs(ctx, doc)
        )
        return self.frame(
            ctx,
            doc,
            fr,
            kind="export",
            icon=ic("method"),
            title=esc(doc.title),
            meta=["функция пакета"],
            body=body,
            autos=autos,
            mono=True,
        )

    def b_screen(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        top = doc.top
        states = []
        for text, mark in ctx.cmp.items(top, "Состояния"):
            src = ctx.cmp.old if mark.state == "gone" else doc
            name, _, rest = text.partition(" — ")
            state = f' data-state="{mark.state}"' if mark.state else ""
            cls = ' class="gone-t"' if mark.state == "gone" else ""
            states.append(
                f'<li{state}><span class="chip">{chg(mark.state)}{self.inline(ctx, src, name)}</span>'
                f"<span{cls}>{self.inline(ctx, src, rest)}{self.was(ctx, mark)}</span></li>"
            )
        own = (
            {"Состояния": f'<ul class="states-l">{"".join(states)}</ul>'}
            if states
            else {}
        )
        body = (
            self.paras(ctx, doc, top)
            + self.dl(
                ctx, doc, top, ("Кому виден", "Видит", "Может", "Состояния"), own=own
            )
            + self.rel(ctx, doc, top, code=False)
            + self.flags(ctx, doc, top)
        )
        autos = auto(row2("из кода", code_spans(top))) + auto(
            row2(
                "как работает",
                self.who(ctx, mapdoc.handlers(self.model, doc.rel, ctx.world)),
            ),
            self.in_procs(ctx, doc),
        )
        return self.frame(
            ctx,
            doc,
            fr,
            kind="screen",
            icon=ic("screen"),
            title=esc(doc.title),
            meta=["экран"],
            body=body,
            autos=autos,
            mono=True,
        )

    def b_storage(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        """Хранилище: таблица колонок. Колонки — из фактов кода, из «Единицы:» и из разделов колонок; длиннее
        двенадцати — блок во всю ширину: колонки в несколько столбцов, первые двенадцать, поиск и «показать все»."""
        top, base, diff = doc.top, self.base(ctx, doc), ctx.cmp.old is not None
        fact = self.facts(doc.service)["tables"].get(doc.title, {})
        cols: dict[str, dict] = {}
        for one in fact.get("columns") or []:
            cols[str(one.get("name", ""))] = {
                "type": str(one.get("type", "")),
                "note": str(one.get("comment") or ""),
            }
        for text, mark in ctx.cmp.items(top, "Единицы"):
            name, _, unit = text.partition(" — ")
            cols.setdefault(name.strip().strip("`"), {})["unit"] = (unit, mark)
        for sec in doc.sections:
            if sec.kind == "колонка":
                cols.setdefault(sec.title, {})["sec"] = sec
        for sec in ctx.cmp.gone_sections(doc, "колонка"):
            cols.setdefault(sec.title, {})["gone"] = sec
        rows = []
        for name, col in cols.items():
            sec, state, parts, spot = col.get("sec"), "", [], ""
            if sec is not None:
                state = self.sec_state(ctx, sec, ("Хранится", "Означает", "Пример"))
                spot = spot_id(base, sec.anchor)
                text, _ = self.text_line(ctx, doc, sec)
                parts.append(text)
                for label in ("Хранится", "Означает", "Пример"):
                    one = sec.get(label)
                    if one:
                        was = self.was(ctx, ctx.cmp.value(sec, label))
                        parts.append(
                            f'<span class="lbl">{label.lower()}</span> {self.inline(ctx, doc, one.value)}{was}'
                        )
            elif "gone" in col:
                state = "gone"
                parts.append(
                    f'<span class="gone-t">{self.inline(ctx, ctx.cmp.old, " ".join(col["gone"].text))}</span>'
                )
            elif col.get("note"):
                parts.append(esc(col["note"]))
            if "unit" in col:
                unit, mark = col["unit"]
                cls = ' class="gone-t"' if mark.state == "gone" else ""
                parts.append(
                    f'<span class="lbl">единица</span> <span{cls}>{plain(unit)}</span>{self.was(ctx, mark)}'
                )
                state = state or mark.state
            rows.append(
                (
                    spot,
                    state,
                    name,
                    col.get("type", ""),
                    "<br>".join(p for p in parts if p),
                )
            )
        typed, wide = bool(fact), len(rows) > 12
        table = ""
        if rows and not wide:
            head = (
                '<th class="m"><span class="sr">Что изменилось</span></th>'
                if diff
                else ""
            )
            head += (
                "<th>Колонка</th>"
                + ("<th>Тип — из кода</th>" if typed else "")
                + "<th>Что значит</th>"
            )
            lines = []
            for spot, state, name, kind, text in rows:
                attrs = (f' id="{esc(spot)}"' if spot else "") + (
                    f' data-state="{state}"' if state else ""
                )
                mark = f'<td class="m">{chg(state)}</td>' if diff else ""
                kind = f'<td class="t">{esc(kind)}</td>' if typed else ""
                lines.append(
                    f'<tr{attrs}>{mark}<td class="c">{esc(name)}</td>{kind}<td>{text}</td></tr>'
                )
            table = f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(lines)}</tbody></table>"
        elif rows:
            lines = []
            for i, (spot, state, name, kind, text) in enumerate(rows):
                attrs = (f' id="{esc(spot)}"' if spot else "") + (
                    " hidden" if i >= 12 else ""
                )
                lines.append(
                    f'<div class="cr"{attrs}><span class="c">{chg(state)}{esc(name)}</span>'
                    f'<span class="t">{esc(kind)}</span><span>{text}</span></div>'
                )
            label = f"Колонки {esc(doc.title)}: колонка, тип из кода, что значит"
            table = (
                '<div class="colbar"><label class="colfind"><span class="sr">Найти колонку</span>'
                '<input type="search" placeholder="Найти колонку по имени или смыслу"></label>'
                f'<span class="lbl colcount">показано 12 из {len(rows)}</span>'
                f'<button type="button" class="col-more" aria-expanded="false">показать все {len(rows)}</button></div>'
                f'<div class="collist" aria-label="{label}">{"".join(lines)}</div>'
            )
        body = (
            self.paras(ctx, doc, top)
            + self.dl(
                ctx,
                doc,
                top,
                ("Формат", "Сколько", "Путь у сервиса", "Тип", "Живёт", "Где"),
            )
            + table
        )
        users = mapdoc.users(self.model, doc.rel, "", ctx.world)
        autos = auto(row2("из кода", code_spans(top))) + auto(
            row2("пишут", self.who(ctx, users["пишет"], cols=True)),
            row2("читают", self.who(ctx, users["читает"], cols=True)),
            self.in_procs(ctx, doc),
        )
        meta = ["хранилище", *([esc(top.value("Вид"))] if top.value("Вид") else [])]
        if wide:
            meta.append(count(len(rows), "колонка"))
        return self.frame(
            ctx,
            doc,
            replace(fr, wide=fr.wide or wide),
            kind="storage",
            icon=ic("db"),
            title=esc(doc.title),
            meta=meta,
            body=body,
            autos=autos,
            mono=True,
        )

    def b_link(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        top, base = doc.top, self.base(ctx, doc)
        name, kind = self.callee(doc)
        names = ("Подпись", "Адрес", "Вход", "Ожидание", "При отказе", "Не доходит")
        calls = []
        for sec in doc.sections:
            if sec.kind != "метод":
                continue
            method = sec.get("Метод")
            head = f'<span class="mono">{plain(sec.title)}</span>'
            if method:
                head = self.inline(replace(ctx, callee=False), doc, method.value)
            more = (
                self.paras(ctx, doc, sec)
                + self.dl(ctx, doc, sec, names)
                + self.flags(ctx, doc, sec)
            )
            state = self.sec_state(ctx, sec, names)
            calls.append(
                f'<dt class="lbl">Вызов{chg(state)}</dt><dd class="call" id="{esc(spot_id(base, sec.anchor))}">{head}{more}</dd>'
            )
        for sec in ctx.cmp.gone_sections(doc, "метод"):
            gone = f'<span class="mono gone-t">{plain(sec.title)}</span>'
            calls.append(f'<dt class="lbl">Вызов{chg("gone")}</dt><dd>{gone}</dd>')
        body = (
            self.paras(ctx, doc, top)
            + self.dl(ctx, doc, top, names, lead="".join(calls))
            + self.flags(ctx, doc, top)
        )
        used = [
            ln
            for ln in mapdoc.refs(self.model, doc.rel, None, ctx.world)
            if ln.kind == "зовёт"
        ]
        autos = auto(row2("из кода", code_spans(top))) + auto(
            row2("где зовёт", self.who(ctx, used)), self.in_procs(ctx, doc)
        )
        title = f'<span class="pair">{esc(doc.service)}<i></i>{esc(name)}</span>'
        meta = ["связь", "внешний провайдер" if kind == "external" else "запрос"]
        return self.frame(
            ctx,
            doc,
            replace(fr, owner=False),
            kind="link",
            icon=ic("link"),
            title=title,
            meta=meta,
            body=body,
            autos=autos,
            attrs=f' data-kind="{kind}"',
        )

    def step_arrows(self, proc: Process | None, doc: Doc, sec: Section) -> list[Arrow]:
        """Стрелки процесса, во «внутри» которых стоит шаг."""
        if proc is None:
            return []
        hit = (doc.rel, sec.anchor)
        return [
            a
            for a in proc.arrows
            if any((ln.to_path, ln.to_anchor) == hit for ln in a.inside)
        ]

    def steps_list(self, ctx: Ctx, doc: Doc, proc: Process | None = None) -> str:
        """Шаги среза или фоновой работы списком: заголовок, текст, связи, проблемы."""
        base, items = self.base(ctx, doc), []
        pdoc = self.model.docs[proc.doc] if proc else None
        for sec in doc.sections:
            if sec.kind != "шаг":
                continue
            state = self.sec_state(ctx, sec)
            numbers = ", ".join(
                self.arrow_link(ctx, pdoc, a) for a in self.step_arrows(proc, doc, sec)
            )
            numbers = f'<span class="lbl">стрелки {numbers}</span>' if numbers else ""
            attrs = f' id="{esc(spot_id(base, sec.anchor))}"' + (
                f' data-state="{state}"' if state else ""
            )
            items.append(
                f'<li class="step"{attrs}><div class="step-h">{chg(state)}<h4>{plain(sec.title)}</h4>{numbers}</div>'
                f"{self.paras(ctx, doc, sec, quiet=True)}{self.rel(ctx, doc, sec)}{self.flags(ctx, doc, sec)}</li>"
            )
        for sec in ctx.cmp.gone_sections(doc, "шаг"):
            head = f'<div class="step-h">{chg("gone")}<h4 class="gone-t">{plain(sec.title)}</h4></div>'
            items.append(f'<li class="step" data-state="gone">{head}</li>')
        return f'<ol class="sl">{"".join(items)}</ol>' if items else ""

    def b_job(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        top = doc.top
        when, mark = top.get("Когда"), ctx.cmp.value(top, "Когда")
        at = (self.inline(ctx, doc, when.value) if when else "") + self.was(ctx, mark)
        body = (
            f'<dl class="job"><div><dt class="lbl">Когда{chg(mark.state)}</dt><dd class="at">{at}</dd></div>'
            f'<div><dt class="lbl">Что делает</dt><dd>{self.paras(ctx, doc, top)}</dd></div></dl>'
            + self.rel(ctx, doc, top, code=False)
            + self.flags(ctx, doc, top)
            + self.steps_list(ctx, doc)
        )
        autos = auto(row2("из кода", code_spans(top))) + auto(self.in_procs(ctx, doc))
        return self.frame(
            ctx,
            doc,
            fr,
            kind="job",
            icon=ic("job"),
            title=plain(doc.title),
            meta=["фоновая работа"],
            body=body,
            autos=autos,
        )

    def b_settings(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        """Настройки сервиса одной таблицей: имя, что значит, и серой колонкой — значение, код и кто читает."""
        base, diff = self.base(ctx, doc), ctx.cmp.old is not None
        facts = self.facts(doc.service)["settings"]
        width = 4 if diff else 3
        limits = ("Где действует", "Где хранится", "При превышении")
        rows, group, shown, total = [], None, 0, 0
        entries = [(sec, False) for sec in doc.sections]
        for kind in ("настройка", "другая настройка", "число из кода", "ограничитель"):
            entries += [(sec, True) for sec in ctx.cmp.gone_sections(doc, kind)]
        for sec, gone in entries:
            if sec.level == 2:
                group = sec
                continue
            if sec.level != 3:
                continue
            total += 1
            if fr.only is not None and "" not in fr.only and sec.anchor not in fr.only:
                continue
            shown += 1
            if group is not None:
                name = "Из окружения" if group.kind == "Настройки" else group.title
                rows.append(
                    f'<tr class="stg"><th colspan="{width}" scope="rowgroup">{plain(name)}</th></tr>'
                )
                group = None
            src = ctx.cmp.old if gone else doc
            state = (
                "gone"
                if gone
                else self.sec_state(ctx, sec, ("Значение", "Сколько", *limits))
            )
            notes = (
                [" ".join(self.inline(ctx, src, t) for t in sec.text)]
                if gone
                else [self.text_line(ctx, doc, sec)[0]]
            )
            for label in limits:
                one = sec.get(label)
                if one:
                    was = "" if gone else self.was(ctx, ctx.cmp.value(sec, label))
                    notes.append(
                        f'<span class="lbl">{label.lower()}</span> {self.inline(ctx, src, one.value)}{was}'
                    )
            value, parts = sec.get("Значение") or sec.get("Сколько"), []
            fact = facts.get(sec.title)
            if value:
                was = "" if gone else self.was(ctx, ctx.cmp.value(sec, value.name))
                parts.append(f'<span class="mono">{plain(value.value)}</span>{was}')
            elif fact is None:
                parts.append("задаётся окружением")
            elif fact.get("secret"):
                parts.append("секрет, значение не показывается")
            elif fact.get("default") not in (None, ""):
                parts.append(
                    f'<span class="mono">{esc(fact["default"])}</span> <span class="lbl">по умолчанию</span>'
                )
            else:
                parts.append("задаётся окружением")
            parts.append(code_spans(sec, "code"))
            readers = (
                []
                if gone
                else mapdoc.users(self.model, doc.rel, sec.anchor, ctx.world)["читает"]
            )
            readers = [ln for ln in readers if ln.to_anchor == sec.anchor]
            if readers:
                parts.append(
                    f'<span class="used"><span class="lbl">читают</span>{self.who(ctx, readers)}</span>'
                )
            attrs = ("" if gone else f' id="{esc(spot_id(base, sec.anchor))}"') + (
                f' data-state="{state}"' if state else ""
            )
            mark = f'<td class="m">{chg(state)}</td>' if diff else ""
            cls = ' class="gone-t"' if gone else ""
            rows.append(
                f'<tr{attrs}>{mark}<td class="c">{esc(sec.title)}</td><td{cls}>{"<br>".join(n for n in notes if n)}</td>'
                f'<td class="sv">{"".join(parts)}</td></tr>'
            )
        head = (
            '<th class="m"><span class="sr">Что изменилось</span></th>' if diff else ""
        )
        head += '<th>Имя</th><th>Что значит</th><th class="sv">Значение — из кода · кто читает</th>'
        body = f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
        if shown < total:
            full = self.home(doc, ctx.world)
            href = self.rel_url(ctx, full[0], full[1]) if full else ""
            more = (
                f' Все — <a href="{esc(href)}">на странице сервиса</a>.' if href else ""
            )
            body += f'<p class="tnote">Показаны {shown} из {total}: те, на которые ссылается процесс.{more}</p>'
        return self.frame(
            ctx,
            doc,
            fr,
            kind="settings",
            icon=ic("setting"),
            title=plain(doc.title),
            meta=["настройки"],
            body=body,
            head=fr.owner,
        )

    def seen_at(self, ctx: Ctx, links: list[Link]) -> str:
        """Где видна проблема: шаги, связи и работы, которые на неё ссылаются; у шага — процесс и номера стрелок."""
        parts = []
        for ln in links:
            src, part = mapdoc.source(self.model, ln)
            text = self.who(ctx, [ln]).removeprefix("<span>").removesuffix("</span>")
            if src.type == "срез" and part:
                text = (
                    f"шаг {text}"
                    if " — " not in text
                    else text.replace(" — ", " — шаг ", 1)
                )
                for one in mapdoc.doc_processes(
                    self.model, src.rel, part.anchor, ctx.world
                ):
                    proc = mapdoc.process(self.model, one.process, ctx.world)
                    if proc is None or proc.key != src.name or not one.arrows:
                        continue
                    pdoc = self.model.docs[proc.doc]
                    numbers = ", ".join(
                        self.arrow_link(ctx, pdoc, arrow) for arrow in one.arrows
                    )
                    name = self.a_tag(ctx, pdoc, "", f"«{esc(one.title)}»", keys=False)
                    text += f", процесс {name}, {plural(len(one.arrows), ('стрелка', 'стрелки', 'стрелки'))} {numbers}"
            if text and text not in parts:
                parts.append(text)
        return f"<span>{'; '.join(parts)}</span>" if parts else ""

    def b_problem(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        top = doc.top
        level = top.value("Важность")
        badge = esc(level)
        if level in SEVERITY:
            badge = (
                f'<span class="sev" data-state="{SEVERITY[level]}">{esc(level)}</span>'
            )
        badge += self.was(ctx, ctx.cmp.value(top, "Важность"))
        body = self.dl(
            ctx, doc, top, ("Важность", "Проверено", "Смотри"), own={"Важность": badge}
        ) + self.paras(ctx, doc, top)
        seen = [
            ln
            for ln in mapdoc.refs(self.model, doc.rel, None, ctx.world)
            if ln.kind == "проблемы"
        ]
        autos = auto(row2("из кода", code_spans(top))) + auto(
            row2("где видна", self.seen_at(ctx, seen))
        )
        return self.frame(
            ctx,
            doc,
            fr,
            kind="problem",
            icon=ic("problem", style="color: var(--bad)"),
            title=plain(doc.title),
            meta=["проблема"],
            body=body,
            autos=autos,
        )

    def arrow_href(self, ctx: Ctx, pdoc: Doc, arrow: Arrow) -> str:
        """Адрес строки стрелки: на странице процесса или в блоке процесса на странице изменения."""
        if pdoc.path in ctx.here:
            return "#" + spot_id(ctx.here[pdoc.path], f"a-{arrow.id}")
        found = self.home(pdoc, ctx.world)
        return (
            self.rel_url(ctx, found[0], spot_id(found[1], f"a-{arrow.id}"))
            if found
            else ""
        )

    def b_slice(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        """Срез: шаги сервиса в процессе. На странице сервиса — строками «стрелка, шаг, что делает» по порядку
        стрелок; на странице изменения — списком шагов."""
        proc = mapdoc.process(self.model, doc.name, ctx.world)
        pdoc = self.model.docs[proc.doc] if proc else None
        steps = [sec for sec in doc.sections if sec.kind == "шаг"]
        title = (
            self.a_tag(ctx, pdoc, "", esc(proc.title), keys=False)
            if proc and pdoc
            else plain(doc.title)
        )
        body, autos, base = self.paras(ctx, doc, doc.top), "", self.base(ctx, doc)
        if not fr.cut:
            body += self.steps_list(ctx, doc, proc)
            autos = auto(self.in_procs(ctx, doc))
        else:
            rows = []
            for sec in steps:
                numbers = "".join(
                    f'<a class="num" data-kind="{KINDS.get(a.kind, "")}" href="{esc(self.arrow_href(ctx, pdoc, a))}">'
                    f"<i></i>{esc(a.number)}</a>"
                    for a in self.step_arrows(proc, doc, sec)
                    if pdoc
                )
                text = (
                    self.paras(ctx, doc, sec)
                    + self.rel(ctx, doc, sec)
                    + self.flags(ctx, doc, sec)
                )
                rows.append(
                    f'<li id="{esc(spot_id(base, sec.anchor))}"><span class="nums">{numbers}</span>'
                    f"<h4>{plain(sec.title)}</h4><div>{text}</div></li>"
                )
            body += (
                '<div class="cut-h"><span class="lbl">Стрелка</span><span class="lbl">Шаг сервиса</span>'
                f'<span class="lbl">Что делает</span></div><ol class="cut">{"".join(rows)}</ol>'
            )
        return self.frame(
            ctx,
            doc,
            fr,
            kind="cut" if fr.cut else "slice",
            icon=ic("process" if fr.cut else "slice"),
            title=title,
            meta=["срез", count(len(steps), "шаг")],
            body=body,
            autos=autos,
        )

    def dir_text(self, arrow: Arrow) -> str:
        """Кто кому — словами; стрелка «сам себе» — куда она ведёт на самом деле: «orders → своя база»."""
        if arrow.sender == arrow.receiver and arrow.kind in SELF:
            return f"{arrow.sender} → {SELF[arrow.kind]}"
        return f"{arrow.sender} → {arrow.receiver}"

    def how(self, ctx: Ctx, pdoc: Doc, arrow: Arrow) -> str:
        """Ячейка «как» стрелки: ссылки — ключами, остальной текст — рядом."""
        text, out, pos = arrow.how, [], 0
        for found in [*mapdoc.LINK_RE.finditer(masked(text)), None]:
            gap = text[pos : found.start() if found else len(text)].strip(" ·,")
            if gap:
                out.append(f"<span>{plain(gap)}</span>")
            if found:
                out.append(
                    self.link(
                        ctx,
                        pdoc,
                        text[found.start(1) : found.end(1)],
                        text[found.start(2) : found.end(2)],
                    )
                )
                pos = found.end()
        return "".join(out)

    def arrow_ctx(self, ctx: Ctx, proc: Process, arrow: Arrow) -> Ctx:
        """Место для ключей строки «как»: «свой» сервис — отправитель стрелки."""
        sender = proc.participants[arrow.src] if arrow.src >= 0 else None
        return replace(
            ctx,
            svc=sender.name if sender and sender.kind == "сервис" else "",
            callee=False,
        )

    def b_process(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        """Процесс блоком — на странице изменения: паспорт и стрелки таблицей по этапам."""
        proc, base, old = (
            self.model.processes[doc.path],
            self.base(ctx, doc),
            ctx.cmp.old,
        )
        before = self.model.processes.get(old.path) if old else None
        was = {a.id: a for a in before.arrows} if before else {}
        diff, width = old is not None, 5 if old is not None else 4

        def row(arrow: Arrow, prior: Arrow | None, src: Doc, gone: bool = False) -> str:
            state, what_was, how_was = "", "", ""
            if gone:
                state = "gone"
            elif diff and prior is None:
                state = "new"
            elif diff and prior is not None:
                if prior.what != arrow.what:
                    what_was = f'<span class="was"><span class="lbl">было:</span>{plain(prior.what)}</span>'
                if (prior.sender, prior.receiver, prior.how, prior.kind) != (
                    arrow.sender,
                    arrow.receiver,
                    arrow.how,
                    arrow.kind,
                ):
                    text = f"{self.dir_text(prior)} · {bare(prior.how)} · {prior.kind}"
                    how_was = f'<span class="was"><span class="lbl">было:</span>{esc(text)}</span>'
                inside = [ln.raw for ln in prior.inside] != [
                    ln.raw for ln in arrow.inside
                ]
                state = "changes" if what_was or how_was or inside else ""
            attrs = f' data-kind="{KINDS.get(arrow.kind, "")}"' + (
                f' data-state="{state}"' if state else ""
            )
            if not gone:
                attrs += f' id="{esc(spot_id(base, "a-" + arrow.id))}"'
            mark = f'<td class="m">{chg(state)}</td>' if diff else ""
            cls = ' class="gone-t"' if gone else ""
            who = self.model.processes[src.path]
            how = self.how(self.arrow_ctx(ctx, who, arrow), src, arrow)
            return (
                f'<tr{attrs}>{mark}<td class="n">{esc(arrow.number)}</td><td{cls}>{plain(arrow.what)}{what_was}</td>'
                f'<td{cls}>{esc(self.dir_text(arrow))}<span class="how">{how}</span>{how_was}</td>'
                f'<td><span class="kd"><i></i>{esc(arrow.kind)}</span></td></tr>'
            )

        bodies = []
        for stage in proc.stages:
            sec = doc.section(stage.anchor)
            state = ctx.cmp.section(sec).state if sec else ""
            rows = [
                f'<tr class="stg" id="{esc(spot_id(base, stage.anchor))}"><th colspan="{width}" scope="rowgroup">'
                f"{stage.number} · {plain(stage.title)}{chg(state)}</th></tr>"
            ]
            note = self.paras(ctx, doc, sec) if sec else ""
            if note:
                rows.append(f'<tr class="note"><td colspan="{width}">{note}</td></tr>')
            rows += [row(arrow, was.pop(arrow.id, None), doc) for arrow in stage.arrows]
            bodies.append(f"<tbody>{''.join(rows)}</tbody>")
        if was and old is not None:
            rows = [
                f'<tr class="stg"><th colspan="{width}" scope="rowgroup">Уходят</th></tr>'
            ]
            rows += [row(arrow, None, old, gone=True) for arrow in was.values()]
            bodies.append(f"<tbody>{''.join(rows)}</tbody>")
        head = (
            '<th class="m"><span class="sr">Что изменилось</span></th>' if diff else ""
        )
        head += "<th>№</th><th>Что передаётся</th><th>Кто → кому · как</th><th>Вид</th>"
        top = doc.top
        names = (
            "Кто запускает",
            "Чем кончается",
            "Работает ли сейчас",
            "Не происходит",
            "Участники",
        )
        related = next(
            (sec for sec in doc.sections if sec.kind == "Связанные процессы"), None
        )
        lead = ""
        if related:
            lead = f'<dt class="lbl">Связанные процессы</dt><dd>{self.paras(ctx, doc, related)}</dd>'
        body = (
            self.paras(ctx, doc, top)
            + self.dl(ctx, doc, top, names, tail=lead)
            + f"<table><thead><tr>{head}</tr></thead>{''.join(bodies)}</table>"
        )
        group = top.value("Группа")
        return self.frame(
            ctx,
            doc,
            fr,
            kind="process",
            icon=ic("process"),
            title=plain(doc.title),
            meta=["процесс", *([esc(group)] if group else [])],
            body=body,
        )

    def tables(self, ctx: Ctx, doc: Doc, sec: Section) -> str:
        """Таблицы раздела как есть: ячейки — строками md."""
        out = []
        for table in sec.tables:
            head = "".join(f"<th>{plain(col)}</th>" for col in table.columns)
            rows = [
                "<tr>"
                + "".join(
                    f"<td>{self.inline(ctx, doc, row.get(col, ''))}</td>"
                    for col in table.columns
                )
                + "</tr>"
                for row in table.rows
            ]
            out.append(
                f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
            )
        return "".join(out)

    def b_generic(self, ctx: Ctx, doc: Doc, fr: Frame) -> str:
        """Документ без своей вёрстки (сервис на странице изменения): текст, поля и разделы подряд."""
        top, base = doc.top, self.base(ctx, doc)
        names = tuple(f.name for f in top.fields if f.name != "Код")
        body = self.paras(ctx, doc, top) + self.dl(ctx, doc, top, names)
        for sec in doc.sections:
            spot = f' id="{esc(spot_id(base, sec.anchor))}"' if sec.anchor else ""
            names = tuple(f.name for f in sec.fields if f.name != "Код")
            body += (
                f"<h4{spot}>{chg(self.sec_state(ctx, sec, names))}{plain(sec.title)}</h4>"
                + self.paras(ctx, doc, sec, quiet=True)
                + self.tables(ctx, doc, sec)
                + self.dl(ctx, doc, sec, names)
            )
        code = "".join(code_spans(part) for part in (top, *doc.sections))
        return self.frame(
            ctx,
            doc,
            fr,
            kind="doc",
            icon=ic(TYPE_ICON.get(doc.type, "service")),
            title=plain(doc.title),
            meta=[esc(doc.type or "документ")],
            body=body,
            autos=auto(row2("из кода", code)),
        )

    # ── каркас страницы: шапка, оглавление слева, паспорт ──

    def put(self, ctx: Ctx, doc: Doc, base: str = "") -> None:
        """Документ стоит на этой странице: главным (base "") или блоком с этим id."""
        ctx.here[doc.path] = base
        self.placed.setdefault(doc.path, set()).add(ctx.page)

    def nav(self, ctx: Ctx, sub: str = "") -> str:
        """Оглавление карты слева — одно на всех страницах: система, процессы по группам, сервисы, пакеты,
        идущее изменение. sub — этапы текущего процесса."""

        def item(page: str, inner: str, n: object = "", more: str = "") -> str:
            cur = ' aria-current="page"' if page == ctx.page else ""
            num = f'<span class="n">{n}</span>' if n != "" else ""
            return f'<li><a href="{esc(self.rel_url(ctx, page))}"{cur}>{inner}{num}</a>{more if cur else ""}</li>'

        out = ['<nav class="nav" aria-label="Оглавление карты">', "<h2>Система</h2>"]
        out.append(f"<ul>{item(SYSTEM, ic('map') + 'Доска системы')}</ul>")
        groups = self.proc_groups()
        if groups:
            out.append("<h2>Процессы</h2>")
        for group, procs in groups:
            if group:
                out.append(f'<div class="grp">{esc(group)}</div>')
            rows = [
                item(
                    f"ASIS/_processes/{p.key}.html",
                    ic("process") + esc(p.title),
                    len(p.arrows),
                    sub,
                )
                for p in procs
            ]
            out.append(f"<ul>{''.join(rows)}</ul>")
        for title, package in (("Сервисы", False), ("Пакеты", True)):
            names = [
                name
                for name in self.services
                if (self.kind(name) == "package") == package
            ]
            if not names:
                continue
            rows = []
            for name in names:
                total = sum(len(found) for found in self.docs_of(name).values())
                rows.append(
                    item(
                        f"ASIS/{name}/service.html",
                        ic(self.svc_icon(name)) + esc(name),
                        total,
                    )
                )
            out.append(f"<h2>{title}</h2><ul>{''.join(rows)}</ul>")
        if self.change:
            out.append(
                f"<h2>Идёт изменение</h2><ul>{item(CHANGE, ic('change') + plain(self.change.title))}</ul>"
            )
        out.append(
            '<p class="foot">Числа — сколько документов у сервиса и сколько стрелок у процесса. '
            "Оглавление собирается само.</p></nav>"
        )
        return "".join(out)

    def shell(
        self,
        ctx: Ctx,
        *,
        kind: str,
        title: str,
        crumbs: list[tuple[str, str]],
        main: str,
        rail: str = "",
        sub: str = "",
        lanes: int = 0,
    ) -> str:
        """Страница целиком: шапка с переключателем «как есть / как будет» и поиском, оглавление, содержимое."""
        root = posixpath.relpath(".", posixpath.dirname(ctx.page))
        system = str(self.model.settings.get("name") or "Карта")
        symbols = "".join(
            f'<symbol id="i-{name}" viewBox="0 0 16 16">{body}</symbol>'
            for name, body in ICONS.items()
        )
        path = []
        for i, (label, page) in enumerate(crumbs):
            if i == len(crumbs) - 1:
                path.append(f"<b>{label}</b>")
            else:
                path.append(
                    f'<a href="{esc(self.rel_url(ctx, *page.split("#", 1)))}">{label}</a><span class="sep">/</span>'
                )
        if ctx.world == "TOBE":
            world = f'<a href="{esc(self.rel_url(ctx, SYSTEM))}">как есть</a><span aria-current="true">как будет</span>'
        elif self.change:
            world = f'<span aria-current="true">как есть</span><a href="{esc(self.rel_url(ctx, CHANGE))}">как будет</a>'
        else:
            world = '<span aria-current="true">как есть</span><span class="off" title="изменения сейчас нет">как будет</span>'
        style = f' style="--lanes: {lanes}"' if lanes else ""
        shell_cls = "shell has-rail" if rail else "shell"
        return "\n".join(
            [
                "<!doctype html>",
                f'<html lang="ru"{style}>',
                "<head>",
                '<meta charset="utf-8">',
                '<meta name="viewport" content="width=device-width, initial-scale=1">',
                f"<title>{esc(bare(title))} — {esc(system)} · карта</title>",
                "<!-- Собрано build.py из документов md карты; руками не править. -->",
                '<link rel="preconnect" href="https://fonts.googleapis.com">',
                '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
                f'<link href="{esc(FONTS)}" rel="stylesheet">',
                f'<link rel="stylesheet" href="{root}/_shared/page.css">',
                "</head>",
                f'<body data-page="{kind}" data-root="{root}">',
                f'<svg width="0" height="0" style="position:absolute" aria-hidden="true">{symbols}</svg>',
                '<header class="top">',
                f'<a class="brand" href="{esc(self.rel_url(ctx, SYSTEM))}"><span class="mark">{ic("map")}</span>'
                f"{esc(system)} · карта</a>",
                f'<nav class="crumbs" aria-label="Где мы">{"".join(path)}</nav>',
                f'<div class="world" role="group" aria-label="Какую карту показывать">{world}</div>',
                f'<label class="find"><span class="sr">Поиск по карте</span>{ic("search")}'
                '<input type="search" placeholder="Метод, таблица, шаг, процесс" autocomplete="off">'
                "<kbd>Ctrl K</kbd></label>",
                "</header>",
                f'<div class="{shell_cls}">',
                self.nav(ctx, sub),
                f'<main class="doc">{main}</main>',
                rail,
                "</div>",
                f'<script src="{root}/_shared/keys.js"></script>',
                f'<script src="{root}/_shared/page.js"></script>',
                "</body>",
                "</html>",
                "",
            ]
        )

    def head(
        self,
        ctx: Ctx,
        doc_path: str,
        *,
        kind: str,
        title: str,
        note: str,
        lead: str,
        facts: list[tuple[str, str]],
        legend: str,
        cls: str = "",
        facts_cls: str = "facts",
    ) -> str:
        """Паспорт страницы: заголовок, тип и счёт, адрес md главного документа, сводка, факты, обозначения."""
        copy = f"{self.model.root.name}/md/{doc_path}"
        cells = "".join(
            f'<div><dt class="lbl">{label}</dt><dd>{value}</dd></div>'
            for label, value in facts
            if value
        )
        return (
            f'<header class="head{cls}" data-type="{kind}"><div class="head-top"><h1>{title}<span class="kind">{note}</span></h1>'
            '<span class="addr" title="Этот документ для Claude: назови адрес — он откроет файл">'
            f'<span class="mono">md/{esc(doc_path)}</span><button class="copy" type="button" data-copy="{esc(copy)}"'
            f' aria-label="Скопировать адрес документа">{ic("copy")}</button></span></div>'
            f'{lead}<dl class="{facts_cls}">{cells}</dl>'
            + (
                f'<div class="legend" aria-label="Обозначения">{legend}</div>'
                if legend
                else ""
            )
            + "</header>"
        )

    def lead(self, ctx: Ctx, doc: Doc) -> str:
        """Сводка главного документа: текст его верхней части."""
        return "".join(
            f'<p class="lead">{self.inline(ctx, doc, text)}</p>'
            for text in doc.top.text
        )

    def part_icon(self, kind: str, name: str) -> str:
        """Значок участника процесса."""
        if kind == "сервис":
            return ic(self.svc_icon(name))
        return ic(
            {"человек": "person", "расписание": "job", "провайдер": "external"}.get(
                kind, "service"
            )
        )

    # ── страница процесса ──

    def page_process(self, proc: Process) -> str:
        """Страница процесса: паспорт, дорожки участников со стрелками и шагами, справочник процесса."""
        pdoc = self.model.docs[proc.doc]
        ctx = Ctx("ASIS", f"ASIS/_processes/{proc.key}.html")
        self.put(ctx, pdoc)
        # шаги: что стоит во «внутри» каждой стрелки и у какой стрелки шаг нарисован первый раз
        inside: dict[str, list[tuple[Link, Doc | None, Section | None]]] = {}
        first: dict[tuple[str, str], Arrow] = {}
        for arrow in proc.arrows:
            for ln in arrow.inside:
                doc = self.find("ASIS", pdoc, ln.to_world, ln.to_path)
                sec = doc.section(ln.to_anchor) if doc else None
                inside.setdefault(arrow.id, []).append((ln, doc, sec))
                if doc and sec and (doc.path, sec.anchor) not in first:
                    first[(doc.path, sec.anchor)] = arrow
                    ctx.spots[(doc.path, sec.anchor)] = step_id(doc, sec.anchor)
        # справочник: документы, на которые ссылаются паспорт, стрелки и шаги; у настроек — только нужные
        refs: dict[str, Doc] = {}
        used: dict[str, set[str]] = {}

        def take(src: Doc, links: list[Link]) -> None:
            for ln in links:
                doc = (
                    self.find("ASIS", src, ln.to_world, ln.to_path)
                    if ln.scope == mapdoc.IN_MAP
                    else None
                )
                if doc is None or doc.type not in REF_TYPES:
                    continue
                refs.setdefault(doc.path, doc)
                if doc.type == "настройки":
                    used.setdefault(doc.path, set()).add(ln.to_anchor)

        take(pdoc, [ln for ln in pdoc.links if ln.sec < 0 and ln.field != "Участники"])
        for arrow in proc.arrows:
            take(pdoc, arrow.how_links)
            for ln, doc, sec in inside.get(arrow.id, []):
                if doc and sec:
                    take(
                        doc,
                        [
                            x
                            for x in doc.links
                            if x.sec >= 0 and doc.sections[x.sec] is sec
                        ],
                    )
                elif doc:
                    take(pdoc, [ln])
        grown = True
        while grown:  # настройки, на которые ссылаются сами блоки справочника: их строки тоже нужны
            grown = False
            for doc in refs.values():
                for ln in doc.links:
                    aim = (
                        self.find("ASIS", doc, ln.to_world, ln.to_path)
                        if ln.scope == mapdoc.IN_MAP
                        else None
                    )
                    if (
                        aim is None
                        or aim.path not in used
                        or ln.to_anchor in used[aim.path]
                    ):
                        continue
                    shown = used.get(doc.path, set())
                    if (
                        doc.type == "настройки"
                        and "" not in shown
                        and ln.anchor not in shown
                    ):
                        continue
                    used[aim.path].add(ln.to_anchor)
                    grown = True
        for doc in refs.values():
            ctx.here[doc.path] = block_id(doc.rel)

        drawn: set[tuple[str, str]] = set()
        slices: set[str] = set()

        def arrow_row(arrow: Arrow) -> str:
            if arrow.src < 0 or arrow.dst < 0:
                wire = ""
            elif arrow.src == arrow.dst:
                wire = (
                    f'<span class="wire self" style="--a:{arrow.src}; --span:0"></span>'
                )
            else:
                back = " back" if arrow.dst < arrow.src else ""
                span = abs(arrow.dst - arrow.src)
                wire = f'<span class="wire{back}" style="--a:{min(arrow.src, arrow.dst)}; --span:{span}"></span>'
            parts = []
            for ln, doc, sec in inside.get(arrow.id, []):
                if doc is None:
                    self.doc_link(ctx, ln)  # назовёт ошибку: документа нет
                    continue
                svc = (
                    f'<span class="svc">{esc(doc.service)}</span>'
                    if doc.service
                    else ""
                )
                if sec is None:
                    inner = self.doc_link(replace(ctx, svc=doc.service), ln)
                    parts.append(
                        f'<div class="step cont">{svc}<span>{inner}</span></div>'
                    )
                    continue
                key = (doc.path, sec.anchor)
                if key in drawn:
                    if first[key] is not arrow:
                        start = first[key]
                        parts.append(
                            f'<div class="step cont">{svc}<span>продолжает шаг «{plain(sec.title)}» — стрелка '
                            f'<a href="#a-{esc(start.id)}">{esc(start.number)}</a></span></div>'
                        )
                    continue
                drawn.add(key)
                slices.add(doc.path)
                self.placed.setdefault(doc.path, set()).add(ctx.page)
                sctx = replace(ctx, svc=doc.service)
                parts.append(
                    f'<div class="step" id="{esc(ctx.spots[key])}"><div class="step-h">{svc}<h4>{plain(sec.title)}</h4></div>'
                    f"{self.paras(sctx, doc, sec)}{self.rel(sctx, doc, sec)}{self.flags(sctx, doc, sec)}</div>"
                )
            steps = f'<div class="steps">{"".join(parts)}</div>' if parts else ""
            what = arrow.what[:1].upper() + arrow.what[1:]
            how = self.how(self.arrow_ctx(ctx, proc, arrow), pdoc, arrow)
            return (
                f'<div class="row" data-kind="{KINDS.get(arrow.kind, "")}" id="a-{esc(arrow.id)}">'
                f'<div class="score">{wire}</div><article class="arrow"><div class="arrow-h">'
                f'<span class="num">{esc(arrow.number)}</span><h3>{plain(what)}</h3>'
                f'<span class="kind"><i></i>{esc(arrow.kind)}</span></div>'
                f'<div class="how"><span class="dir">{esc(self.dir_text(arrow))}</span>{how}</div>{steps}</article></div>'
            )

        stages, sub = [], []
        for stage in proc.stages:
            sec = pdoc.section(stage.anchor)
            note = self.paras(ctx, pdoc, sec) if sec else ""
            if note:
                note = f'<div class="row"><div class="score"></div><div class="stage-note">{note}</div></div>'
            spot = f' id="{esc(stage.anchor)}"' if stage.anchor else ""
            stages.append(
                f'<section class="stage"{spot}><div class="stage-h"><div class="score"></div><h2>'
                f'<span class="num">{stage.number}</span>{plain(stage.title)}'
                f'<span class="cnt">{count(len(stage.arrows), "стрелка")}</span></h2></div>{note}'
                f"{''.join(arrow_row(arrow) for arrow in stage.arrows)}</section>"
            )
            if stage.anchor:
                sub.append(
                    f'<li><a href="#{esc(stage.anchor)}"><span class="num">{stage.number}</span>{plain(stage.title)}</a></li>'
                )
        related = next(
            (sec for sec in pdoc.sections if sec.kind == "Связанные процессы"), None
        )
        tail = ""
        if related and related.text:
            tail = (
                '<section class="related" id="sec-related"><h2>Связанные процессы</h2>'
                f"{self.paras(ctx, pdoc, related)}</section>"
            )
        ext = {"провайдер": ' class="ext"'}
        lanes = "".join(
            f"<span{ext.get(p.kind, '')}>{self.part_icon(p.kind, p.name)}{esc(p.name)}</span>"
            for p in proc.participants
        )
        blocks = "".join(
            self.block(ctx, doc, Frame(only=used.get(doc.path)))
            for doc in refs.values()
        )
        flow = (
            '<section class="flow" aria-label="Процесс по стрелкам"><div class="lanes-head">'
            f'<div class="lanes" aria-hidden="true">{lanes}</div><div class="cap">'
            '<span class="lbl">Что передаётся · как · что делает каждый участник</span>'
            '<span class="mode" role="group" aria-label="Сколько показывать">'
            '<button type="button" data-mode="brief" aria-pressed="false">кратко</button>'
            '<button type="button" data-mode="full" aria-pressed="true">с шагами</button></span></div></div>'
            f"{''.join(stages)}{tail}"
            f'<p class="flow-end">Собрано из {count(1 + len(slices) + len(refs), "документ")}: процесс, '
            f"{count(len(slices), 'срез')} и {count(len(refs), 'документ')} справочника.</p></section>"
        )
        ref = (
            '<aside class="ref" aria-label="Справочник процесса"><div class="ref-h"><h2>Справочник процесса</h2>'
            f"<span>{count(len(refs), 'документ')}, на которые ссылаются стрелки и шаги</span></div>"
            f'<div class="blocks">{blocks}</div></aside>'
        )
        # паспорт
        top = pdoc.top
        numbers = {arrow.id: arrow for arrow in proc.arrows}

        def by_number(text: str) -> str:
            """`id стрелки` в тексте → её номер ссылкой на строку."""

            def swap(found: re.Match) -> str:
                arrow = numbers.get(html.unescape(found.group(1)))
                return (
                    f'<a href="#a-{esc(arrow.id)}">{esc(arrow.number)}</a>'
                    if arrow
                    else found.group(0)
                )

            return re.sub(r"<code>([^<]+)</code>", swap, text)

        state, word, rest = self.works(proc)
        works = f'<span class="st" data-state="{state}">{esc(word)}</span>'
        if rest:
            works += " — " + by_number(self.inline(ctx, pdoc, rest))
        missing = top.get("Не происходит")
        if missing and missing.items:
            rows = "".join(
                f"<li>{by_number(self.inline(ctx, pdoc, text))}</li>"
                for text in missing.items
            )
            works += (
                f'<div class="lbl miss">Не происходит</div><ul class="ul">{rows}</ul>'
            )
        who = "".join(
            f"<li{ext.get(p.kind, '')}>{self.part_icon(p.kind, p.name)}"
            f"{self.doc_link(ctx, p.link, keys=False) if p.link else esc(p.name)}</li>"
            for p in proc.participants
        )
        kinds = [
            kind
            for kind in mapdoc.ARROW_KINDS
            if any(a.kind == kind for a in proc.arrows)
        ]
        head = self.head(
            ctx,
            pdoc.path,
            kind="process",
            title=plain(pdoc.title),
            note=f"{ic('process')}процесс · {count(len(proc.stages), 'этап')} · {count(len(proc.arrows), 'стрелка')}",
            lead=self.lead(ctx, pdoc),
            facts=[
                ("Кто запускает", self.inline(ctx, pdoc, top.value("Кто запускает"))),
                ("Чем кончается", self.inline(ctx, pdoc, top.value("Чем кончается"))),
                ("Работает ли сейчас", works),
                ("Участники", f'<ul class="who">{who}</ul>'),
            ],
            legend=legend_kinds(kinds) + LEGEND_PROCESS + LEGEND_PROBLEM,
        )
        group = top.value("Группа")
        crumbs = [("Система", SYSTEM), ("Процессы", f"{SYSTEM}#processes")]
        if group:
            crumbs.append((esc(group), f"{SYSTEM}#processes"))
        crumbs.append((plain(pdoc.title), ""))
        return self.shell(
            ctx,
            kind="process",
            title=pdoc.title,
            crumbs=crumbs,
            main=f'{head}<div class="body">{flow}{ref}</div>',
            sub=f'<ul class="sub">{"".join(sub)}</ul>' if sub else "",
            lanes=max(len(proc.participants), 1),
        )

    # ── страница сервиса ──

    def link_service(self, doc: Doc) -> str:
        """Сервис системы, которого зовёт связь; "" — внешний провайдер."""
        for ln in doc.links:
            if ln.sec < 0 and ln.field == "Кого" and ln.scope == mapdoc.IN_MAP:
                aim = self.find(doc.world, doc, ln.to_world, ln.to_path)
                return aim.service if aim else ""
        return ""

    def connects(self, package: str) -> list[str]:
        """Сервисы, которые подключают общий пакет: ссылки раздела «Кто подключает» его документа."""
        doc = self.model.docs.get(f"ASIS/{package}/service.md")
        out = []
        for ln in doc.links if doc else []:
            if ln.section == "Кто подключает" and ln.scope == mapdoc.IN_MAP:
                aim = self.find("ASIS", doc, ln.to_world, ln.to_path)
                if aim and aim.type == "сервис" and aim.service not in out:
                    out.append(aim.service)
        return out

    def scheme(self, ctx: Ctx, name: str, links: list[Doc]) -> str:
        """Схема «кто зовёт сервис и кого зовёт он»: собирается из документов связей — своих и чужих."""
        package = self.kind(name) == "package"
        ins: list[str] = self.connects(name) if package else []
        calls: list[Link] = []
        for other in self.services if not package else ():
            if other != name and any(
                self.link_service(d) == name
                for d in self.docs_of(other).get("связь", [])
            ):
                ins.append(other)
        for doc in self.docs_of(name).get("метод", []):
            calls += [call.link for call in mapdoc.callers(self.model, doc.rel, "ASIS")]
        outs = [(doc, *self.callee(doc)) for doc in links]
        if not ins and not outs:
            return ""

        def node(service: str) -> str:
            href = esc(self.rel_url(ctx, f"ASIS/{service}/service.html"))
            return f'<a class="node" href="{href}">{ic(self.svc_icon(service))}{esc(service)}</a>'

        def fan(n: int, back: bool, kinds: list[str]) -> str:
            paths = []
            for i in range(n):
                y = round((i + 0.5) * 100 / n, 2)
                d = (
                    f"M0 {y} C 50 {y}, 50 50, 100 50"
                    if back
                    else f"M0 50 C 50 50, 50 {y}, 100 {y}"
                )
                cls = ' class="ext"' if kinds[i] == "external" else ""
                paths.append(f'<path{cls} d="{d}"/>')
            cls = "fan in" if back else "fan"
            return (
                f'<span class="{cls}" aria-hidden="true"><svg viewBox="0 0 100 100" preserveAspectRatio="none">'
                f"{''.join(paths)}</svg></span>"
            )

        rows = "grid-template-rows: repeat({}, minmax(0, 1fr))"
        left = f'<ul class="ins" style="{rows.format(len(ins))}">{"".join(f"<li>{node(s)}</li>" for s in ins)}</ul>'
        right = []
        for doc, callee, kind in outs:
            href, ref = self.url(ctx, doc)
            icon = (
                ic("external")
                if kind == "external"
                else ic(self.svc_icon(self.link_service(doc)))
            )
            cls = "node ext" if kind == "external" else "node"
            right.append(
                f'<li data-kind="{kind}"><a class="{cls}" href="{esc(href)}" data-ref="{esc(ref)}">{icon}{esc(callee)}</a></li>'
            )
        me = f'<span class="node me">{ic(self.svc_icon(name))}{esc(name)}</span>'
        sch = (
            (
                left + fan(len(ins), True, ["request"] * len(ins))
                if ins
                else "<span></span><span></span>"
            )
            + me
            + (
                fan(len(outs), False, [kind for _, _, kind in outs])
                + f'<ul class="outs" style="{rows.format(len(outs))}">{"".join(right)}</ul>'
                if outs
                else "<span></span><span></span>"
            )
        )
        if package:
            caption = f"Кто подключает {esc(name)}"
            auto_rows = row2(
                f"подключают {name}", f"<span>{esc(', '.join(ins))}</span>"
            )
        else:
            caption = f"Кто зовёт {esc(name)} и кого зовёт он"
            words = []
            for kind, word in (
                ("request", "запросом"),
                ("external", "внешний провайдер"),
            ):
                found = [callee for _, callee, k in outs if k == kind]
                if found:
                    words.append(f"{esc(', '.join(found))} — {word}")
            nobody = (
                "человек — на экранах интерфейса"
                if self.kind(name) == "frontend"
                else "никто"
            )
            callers = (
                self.who(ctx, calls) or f"<span>{esc(', '.join(ins) or nobody)}</span>"
            )
            auto_rows = row2(f"кто зовёт {name}", callers) + row2(
                f"кого зовёт {name}", f"<span>{'; '.join(words) or 'никого'}</span>"
            )
        return (
            f'<figure class="scheme"><figcaption><b>{caption}</b><span class="meta">схема · собирается сама</span>'
            f'</figcaption><div class="sch">{sch}</div><div class="auto">{auto_rows}</div></figure>'
        )

    def page_service(self, name: str) -> str:
        """Страница сервиса или пакета: паспорт и документы его папки блоками, по разделам один под другим."""
        sdoc = self.model.docs[f"ASIS/{name}/service.md"]
        ctx = Ctx("ASIS", f"ASIS/{name}/service.html", svc=name)
        self.put(ctx, sdoc)
        index = self.model.docs.get(f"ASIS/{name}/index.md")
        if index:
            self.put(ctx, index)
        docs = self.docs_of(name)
        for found in docs.values():
            for doc in found:
                ctx.here[doc.path] = block_id(doc.rel)
        total = sum(len(found) for found in docs.values())
        word = self.kind_word(name)
        sections, rail, kinds = [], [], set()
        proxy = next(
            (sec for sec in sdoc.sections if sec.kind == "Куда уходят запросы"), None
        )
        if proxy:
            body = self.tables(ctx, sdoc, proxy) + self.paras(ctx, sdoc, proxy)
            block = (
                f'<article class="blk wide" id="d-proxy" data-type="proxy"><div class="bd">{body}</div>'
                f"{auto(row2('из кода', code_spans(proxy)))}{self.footer(sdoc)}</article>"
            )
            sections.append(
                (
                    "proxy",
                    "Куда уходят запросы",
                    len(proxy.tables[0].rows) if proxy.tables else 0,
                    "правила прокси в порядке проверки",
                    "grid",
                    block,
                )
            )
        for kind, folder, title, note, _ in FOLDERS:
            found = docs.get(kind, [])
            extra = ""
            if kind == "связь" and (found or self.kind(name) != "package"):
                extra = self.scheme(ctx, name, found)
            if kind == "связь" and not found:
                note = "сам {svc} никого не зовёт; кто зовёт его — на схеме"
            if not found and not extra:
                continue
            fr = Frame(owner=False, cut=kind == "срез")
            blocks = extra + "".join(self.block(ctx, doc, fr) for doc in found)
            n = len(found)
            if kind == "настройки":
                n = sum(1 for doc in found for sec in doc.sections if sec.level == 3)
            if kind == "связь":
                kinds |= {
                    "запрос"
                    if self.callee(doc)[1] == "request"
                    else "внешний провайдер"
                    for doc in found
                }
                kinds |= {"запрос"} if extra and "fan in" in extra else set()
            if kind == "срез":
                for doc in found:
                    proc = mapdoc.process(self.model, doc.name, "ASIS")
                    kinds |= {
                        a.kind
                        for sec in doc.sections
                        for a in self.step_arrows(proc, doc, sec)
                    }
            sections.append(
                (
                    folder,
                    title,
                    n,
                    note.format(svc=name),
                    "grid links" if kind == "связь" else "grid",
                    blocks,
                )
            )
        body = []
        for folder, title, n, note, cls, blocks in sections:
            body.append(
                f'<section class="sec" id="{folder}" aria-labelledby="h-{folder}"><div class="sec-h">'
                f'<h2 id="h-{folder}">{title}<span class="cnt">{n}</span></h2><span class="note">{esc(note)}</span></div>'
                f'<div class="{cls}">{blocks}</div></section>'
            )
            rail.append(
                f'<li><a href="#{folder}">{title}<span class="n">{n}</span></a></li>'
            )
        # паспорт
        facts = []
        for sec in sdoc.sections:
            if sec.kind in ("Как устроен", "Кто подключает", "Тесты"):
                code = code_spans(sec, "code")
                text = self.paras(ctx, sdoc, sec) + (
                    f'<div class="rel">{code}</div>' if code else ""
                )
                facts.append((sec.title, text))
        packages = [
            p
            for p in self.services
            if self.kind(p) == "package" and name in self.connects(p)
        ]
        if packages:
            keys = "".join(
                f'<a class="key" href="{esc(self.rel_url(ctx, f"ASIS/{p}/service.html"))}">{esc(p)}</a>'
                for p in packages
            )
            facts.append(("Подключает пакеты", f'<div class="rel">{keys}</div>'))
        problems = docs.get("проблема", [])
        if problems:
            rows = []
            for doc in sorted(
                problems,
                key=lambda d: (
                    list(SEVERITY).index(d.top.value("Важность"))
                    if d.top.value("Важность") in SEVERITY
                    else 9
                ),
            ):
                level = doc.top.value("Важность")
                badge = (
                    f'<span class="sev" data-state="{SEVERITY[level]}">{esc(level)}</span>'
                    if level in SEVERITY
                    else ""
                )
                short = doc.title.split(":", 1)[0]
                rows.append(
                    f'<div>{badge}<a class="more" href="#{block_id(doc.rel)}" data-ref="{block_id(doc.rel)}">{plain(short)}</a></div>'
                )
            facts.append(("Проблемы", "".join(rows)))
        ordered = [kind for kind in mapdoc.ARROW_KINDS if kind in kinds]
        head = self.head(
            ctx,
            sdoc.path,
            kind="service",
            title=f'<span class="mono">{esc(name)}</span>',
            note=f"{ic(self.svc_icon(name))}{word} · {count(total, 'документ')}",
            lead=self.lead(ctx, sdoc),
            facts=facts,
            legend=legend_kinds(ordered)
            + (LEGEND_PROBLEM if problems else "")
            + LEGEND_AUTO,
            cls=" no-rule",
            facts_cls="facts fluid",
        )
        copy = f"{self.model.root.name}/md/ASIS/{name}/index.md"
        end = (
            f'<p class="doc-end">Собрано из {count(total + 1, "документ")}: {word} и {count(total, "документ")} его папки. '
            f'Оглавление для сессии — <span class="mono">md/ASIS/{esc(name)}/index.md</span>'
            f'<button class="copy" type="button" data-copy="{esc(copy)}" aria-label="Скопировать адрес оглавления">'
            f"{ic('copy')}</button></p>"
        )
        aside = (
            '<aside class="rail" aria-label="На этой странице"><h2>На этой странице</h2>'
            f"<ul>{''.join(rail)}</ul></aside>"
            if rail
            else ""
        )
        group = "Пакеты" if self.kind(name) == "package" else "Сервисы"
        return self.shell(
            ctx,
            kind="service",
            title=name,
            crumbs=[
                ("Система", SYSTEM),
                (group, f"{SYSTEM}#services"),
                (f'<span class="mono">{esc(name)}</span>', ""),
            ],
            main=f'{head}<div class="sections">{"".join(body)}</div>{end}',
            rail=aside,
        )

    # ── страница системы ──

    def objects(self) -> list[Doc]:
        """Объекты «как есть» всех сервисов: сервисы — в порядке реестра, объекты сервиса — по имени файла."""
        return [
            doc
            for name in self.services
            for doc in self.docs_of(name).get("объект", [])
        ]

    def svc_procs(self, name: str) -> list[Process]:
        """Процессы «как есть», в которых сервис — участник."""
        found = mapdoc.processes(self.model, "ASIS")
        return [
            p
            for p in found
            if any(x.kind == "сервис" and x.name == name for x in p.participants)
        ]

    def board(self) -> tuple[str, dict[str, tuple[list[str], list[str]]]]:
        """Доска системы: узлы — человек, интерфейсы, сервисы, пакеты, внешние провайдеры; линии — связи по видам.
        Колонки считаются сами: человек слева, провайдеры справа, сервис стоит правее всех, кто его зовёт.
        Возвращает svg и для каждого процесса (по ключу) — его узлы и линии на доске: путь при наведении."""
        procs = mapdoc.processes(self.model, "ASIS")
        nodes: dict[str, dict] = {}
        edges: dict[str, tuple[str, str, str, str]] = {}

        def edge(src: str, dst: str, kind: str, label: str = "") -> None:
            if src in nodes and dst in nodes and src != dst:
                edges.setdefault(f"{src}--{dst}", (src, dst, kind, label))

        if any(p.kind == "человек" for proc in procs for p in proc.participants):
            nodes["human"] = {"kind": "human", "title": "человек", "w": 140, "h": 44}
        for name in self.services:
            doc = self.model.docs[f"ASIS/{name}/service.md"]
            lines = textwrap.wrap(bare(doc.phrase).rstrip("."), 30) or [""]
            if len(lines) > 2:
                lines = [lines[0], lines[1][:28].rstrip(" ,;:—") + "…"]
            nodes[name] = {
                "kind": self.kind(name),
                "title": name,
                "lines": lines,
                "w": 236,
                "h": 100 if len(lines) > 1 else 84,
            }
        providers: dict[str, str] = {}
        for name in self.services:
            for doc in self.docs_of(name).get("связь", []):
                callee, kind = self.callee(doc)
                if kind == "request":
                    edge(
                        name,
                        self.link_service(doc),
                        "request",
                        doc.top.value("Подпись"),
                    )
                    continue
                pid = providers.setdefault(callee, f"ext-{len(providers) + 1}")
                nodes.setdefault(
                    pid,
                    {
                        "kind": "external",
                        "title": callee,
                        "w": max(184, 62 + 8 * len(callee)),
                        "h": 62,
                    },
                )
                edge(name, pid, "external", doc.top.value("Подпись"))
            if self.kind(name) == "package":
                for user in self.connects(name):
                    edge(user, name, "package", "подключает пакет")
        for proc in procs:
            for arrow in proc.arrows:
                if arrow.kind != "человек" or arrow.src < 0 or arrow.dst < 0:
                    continue
                pair_ = (proc.participants[arrow.src], proc.participants[arrow.dst])
                for one in pair_:
                    if one.kind == "сервис" and any(x.kind == "человек" for x in pair_):
                        edge("human", one.name, "human", "человек")
        if not nodes:
            return '<p class="note">В карте пока нет сервисов.</p>', {}

        # колонки: сервис стоит правее всех, кто его зовёт или подключает
        inner = [n for n, d in nodes.items() if d["kind"] not in ("human", "external")]
        callers = {
            n: [s for s, d, _, _ in edges.values() if d == n and s in inner]
            for n in inner
        }
        depth: dict[str, int] = {}

        def layer(name: str, trail: tuple[str, ...] = ()) -> int:
            if name in trail:
                return 1
            if name not in depth:
                depth[name] = 1 + max(
                    (layer(c, (*trail, name)) for c in callers[name]), default=0
                )
            return depth[name]

        deepest = max((layer(n) for n in inner), default=0)
        cols: list[list[str]] = [[] for _ in range(deepest + 2)]
        if "human" in nodes:
            cols[0].append("human")
        for name in inner:
            cols[layer(name)].append(name)
        cols[-1] += list(providers.values())
        cols = [names for names in cols if names]
        for c, names in enumerate(cols):
            for name in names:
                nodes[name]["col"] = c
        for c, names in enumerate(
            cols
        ):  # порядок в колонке — по высоте тех, кто зовёт: меньше пересечений
            n = len(names)
            order = {}
            for i, name in enumerate(names):
                ys = [
                    nodes[s]["y"]
                    for s, d, _, _ in edges.values()
                    if d == name and nodes[s]["col"] < c
                ]
                order[name] = sum(ys) / len(ys) if ys else (i + 0.5) * 100 / n
            names.sort(key=order.__getitem__)
            step = min(36.0, 72.0 / (n - 1)) if n > 1 else 0.0
            for i, name in enumerate(names):
                nodes[name]["y"] = round(50 + (i - (n - 1) / 2) * step, 2)
        pad, gap = 14, 44
        widths = [max(nodes[n]["w"] for n in names) for names in cols]
        total = pad * 2 + sum(widths) + gap * (len(cols) - 1)
        xs, gut, left = [], [], float(pad)
        for width in widths:
            xs.append((left + width / 2) * 100 / total)
            left += width
            gut.append((left + gap / 2) * 100 / total)
            left += gap

        # линии: по строке, уголком через промежуток между колонками или в обход по свободной высоте
        def blocked(y: float, first: int, last: int) -> bool:
            return any(
                abs(nodes[n]["y"] - y) < 11
                for c in range(first, last + 1)
                for n in cols[c]
            )

        def clear(name: str, y: float) -> bool:
            """Свободна ли колонка узла между ним и высотой y: линия выйдет из узла вверх или вниз."""
            here = nodes[name]["y"]
            return not any(
                min(here, y) - 11 < nodes[n]["y"] < max(here, y) + 11
                for n in cols[nodes[name]["col"]]
                if n != name
            )

        lanes: dict[int, list[str]] = {}
        taken: dict[float, int] = {}
        routes = []
        for eid, (src, dst, kind, label) in edges.items():
            ca, cb, ya, yb = (
                nodes[src]["col"],
                nodes[dst]["col"],
                nodes[src]["y"],
                nodes[dst]["y"],
            )
            a, b = ("n", src, ""), ("n", dst, "")
            if ca == cb:
                points, side = [(a, ya), (b, yb)], "top" if ya < yb else "bottom"
            else:
                forward = cb > ca
                lo, hi = (ca + 1, cb - 1) if forward else (cb + 1, ca - 1)
                near = ("g", str(ca if forward else ca - 1), f"from:{src}")
                far = ("g", str(cb - 1 if forward else cb), f"to:{dst}")
                side = "left" if forward else "right"
                if ya == yb and not blocked(ya, lo, hi):
                    points = [(a, ya), (b, yb)]
                elif not blocked(ya, lo, hi):
                    points = [(a, ya), (far, ya), (far, yb), (b, yb)]
                elif not blocked(yb, lo, hi):
                    points = (
                        [(a, ya), (a, yb), (b, yb)]
                        if clear(src, yb)
                        else [(a, ya), (near, ya), (near, yb), (b, yb)]
                    )
                else:
                    ys = sorted(
                        {nodes[n]["y"] for c in range(lo, hi + 1) for n in cols[c]}
                    )
                    free = [
                        y
                        for y in [9.0, 95.0, *((p + q) / 2 for p, q in zip(ys, ys[1:]))]
                        if not blocked(y, lo, hi)
                    ]
                    way = min(free or [95.0], key=lambda y: abs(y - ya) + abs(y - yb))
                    used = taken.get(way, 0)
                    taken[way] = used + 1
                    way += ((used + 1) // 2) * 2.4 * (1 if used % 2 else -1)
                    out_ = (
                        [(a, ya), (a, way)]
                        if clear(src, way)
                        else [(a, ya), (near, ya), (near, way)]
                    )
                    points = [*out_, (far, way), (far, yb), (b, yb)]
            for spec, _ in points:
                if spec[0] == "g" and spec[2] not in lanes.setdefault(int(spec[1]), []):
                    lanes[int(spec[1])].append(spec[2])
            routes.append((eid, kind, label, points, side))
            nodes[dst].setdefault("heads", []).append((kind, eid, side))

        def x_of(spec: tuple[str, str, str]) -> float:
            if spec[0] == "n":
                return xs[nodes[spec[1]]["col"]]
            slots = lanes[int(spec[1])]
            return (
                gut[int(spec[1])] + (slots.index(spec[2]) - (len(slots) - 1) / 2) * 0.9
            )

        out = []
        for c, names in enumerate(cols):
            kinds = {nodes[n]["kind"] for n in names}
            words = [
                w
                for k, w in (
                    ("human", "человек"),
                    ("frontend", "интерфейс"),
                    ("service", "сервисы"),
                    ("package", "пакеты"),
                    ("external", "внешние провайдеры"),
                )
                if k in kinds
            ]
            out.append(
                f'<svg x="{xs[c]:.2f}%" y="0"><g class="nd"><text class="cap" y="27">{" · ".join(words)}</text></g></svg>'
            )
        for eid, kind, label, points, _ in sorted(
            routes, key=lambda r: r[1] != "package"
        ):
            lines = "".join(
                f'<line class="e" x1="{x_of(p):.2f}%" y1="{y1:.2f}%" x2="{x_of(q):.2f}%" y2="{y2:.2f}%"/>'
                for (p, y1), (q, y2) in zip(points, points[1:])
            )
            title = f"<title>{esc(label)}</title>" if label else ""
            out.append(f'<g data-kind="{kind}" data-e="{esc(eid)}">{title}{lines}</g>')
        for name, node in nodes.items():
            w, h, kind = node["w"], node["h"], node["kind"]
            hw, hh = w / 2, h / 2
            rect = f'x="{-hw:g}" y="{-hh:g}" width="{w}" height="{h}"'
            heads = ""
            for head_kind, eid, side in node.get("heads", []):
                d = {
                    "left": f"M{-hw - 1:g},0 l-10,-5.5 v11 z",
                    "right": f"M{hw + 1:g},0 l10,-5.5 v11 z",
                    "top": f"M0,{-hh - 1:g} l-5.5,-10 h11 z",
                    "bottom": f"M0,{hh + 1:g} l-5.5,10 h11 z",
                }[side]
                heads += f'<path class="ah" data-kind="{head_kind}" data-e="{esc(eid)}" d="{d}"/>'
            if kind == "human":
                inner_svg = (
                    f'<rect class="back" {rect} rx="22"/><g class="in"><rect class="box" {rect} rx="22"/>'
                    f'<use href="#i-person" x="{-hw + 16:g}" y="-8" width="16" height="16"/>'
                    f'<text class="tt" x="{-hw + 39:g}" y="5">{esc(node["title"])}</text></g>'
                )
                tip, href, data_type = "человек", "", "human"
            elif kind == "external":
                inner_svg = (
                    f'<rect class="back" {rect} rx="6"/><g class="in"><rect class="box" {rect} rx="6"/>'
                    f'<use href="#i-external" x="{-hw + 14:g}" y="-22" width="16" height="16"/>'
                    f'<text class="tt" x="{-hw + 37:g}" y="-9">{esc(node["title"])}</text>'
                    f'<text class="ct" x="{-hw + 37:g}" y="12">внешний провайдер</text></g>'
                )
                tip, href, data_type = (
                    f"{node['title']} — внешний провайдер",
                    "",
                    "external",
                )
            else:
                docs = self.docs_of(name)
                counts = []
                for word, key in (
                    ("метод", "метод"),
                    ("экран", "экран"),
                    ("функция", "функция пакета"),
                ):
                    if docs.get(key):
                        counts.append(count(len(docs[key]), word))
                if kind != "package":
                    counts.append(count(len(self.svc_procs(name)), "процесс"))
                problems = docs.get("проблема", [])
                mark = ""
                if problems:
                    mark = (
                        f'<g class="pm"><circle cx="{hw - 96:g}" cy="{-hh + 18.5:g}" r="4.5"/>'
                        f'<text class="ct" x="{hw - 87:g}" y="{-hh + 23:g}">{count(len(problems), "проблема")}</text></g>'
                    )
                base = ""
                if any(
                    doc.top.value("Вид") == "таблица"
                    for doc in docs.get("хранилище", [])
                ):
                    base = (
                        f'<g class="dbm"><line x1="{hw - 84:g}" y1="{hh - 21:g}" x2="{hw - 70:g}" y2="{hh - 21:g}"/>'
                        f'<text class="ct" x="{hw - 64:g}" y="{hh - 17:g}">своя база</text></g>'
                    )
                text = "".join(
                    f'<text class="ph" x="{-hw + 14:g}" y="{-hh + 45 + 17 * i:g}">{esc(line)}</text>'
                    for i, line in enumerate(node["lines"])
                )
                lid = (
                    f'<line class="lid" x1="{-hw:g}" y1="{-hh + 5:g}" x2="{hw:g}" y2="{-hh + 5:g}"/>'
                    if kind == "package"
                    else ""
                )
                inner_svg = (
                    f'<rect class="back" {rect} rx="6"/><g class="in"><rect class="box" {rect} rx="6"/>{lid}'
                    f'<use href="#i-{self.svc_icon(name)}" x="{-hw + 14:g}" y="{-hh + 10:g}" width="16" height="16"/>'
                    f'<text class="nm" x="{-hw + 38:g}" y="{-hh + 23:g}">{esc(name)}</text>{mark}{text}'
                    f'<text class="ct" x="{-hw + 14:g}" y="{hh - 17:g}">{" · ".join(counts)}</text>{base}</g>'
                )
                phrase = bare(self.model.docs[f"ASIS/{name}/service.md"].phrase)
                tip, href = f"{name} — {phrase}", f"{name}/service.html"
                data_type = "package" if kind == "package" else "service"
            body = f'<g class="nd"><title>{esc(tip)}</title>{inner_svg}</g>'
            if href:
                body = f'<a href="{esc(href)}">{body}</a>'
            out.append(
                f'<svg class="n" data-n="{esc(name)}" data-type="{data_type}" x="{xs[node["col"]]:.2f}%" y="{node["y"]:.2f}%">'
                f'{body}<g class="nd">{heads}</g></svg>'
            )
        paths: dict[str, tuple[list[str], list[str]]] = {}
        for proc in procs:
            ids = []
            for p in proc.participants:
                nid = {"человек": "human", "провайдер": providers.get(p.name, "")}.get(
                    p.kind, p.name
                )
                ids.append(nid)
            eids = []
            for arrow in proc.arrows:
                if arrow.src < 0 or arrow.dst < 0:
                    continue
                for eid in (
                    f"{ids[arrow.src]}--{ids[arrow.dst]}",
                    f"{ids[arrow.dst]}--{ids[arrow.src]}",
                ):
                    if eid in edges and eid not in eids:
                        eids.append(eid)
            for name in self.services:
                exports = (
                    self.docs_of(name).get("функция пакета", [])
                    if self.kind(name) == "package"
                    else []
                )
                if any(
                    one.process == proc.key
                    for doc in exports
                    for one in mapdoc.doc_processes(self.model, doc.rel)
                ):
                    eids += [
                        eid
                        for eid, (src, dst, _, _) in edges.items()
                        if dst == name and src in ids
                    ]
                    ids.append(name)
            paths[proc.key] = ([i for i in dict.fromkeys(ids) if i in nodes], eids)
        label = (
            "Кто кого зовёт: человек, интерфейсы, сервисы, пакеты, внешние провайдеры"
        )
        rows = max(len(names) for names in cols)
        svg = (
            f'<svg class="board" id="board" role="group" aria-label="{label}" style="min-width: {total}px; --rows: {rows}">'
            f"{''.join(out)}</svg>"
        )
        return svg, paths

    def page_system(self) -> str:
        """Страница системы: паспорт, доска, процессы с путём на доске, таблица сервисов и пакетов, провайдеры."""
        ctx = Ctx("ASIS", SYSTEM)
        index = self.model.docs.get("ASIS/index.md")
        if index:
            self.put(ctx, index)
        procs = mapdoc.processes(self.model, "ASIS")
        services = [n for n in self.services if self.kind(n) != "package"]
        packages = [n for n in self.services if self.kind(n) == "package"]
        board, paths = self.board()

        def page(name: str) -> str:
            return esc(self.rel_url(ctx, f"ASIS/{name}/service.html"))

        # таблица сервисов и пакетов
        rows, problems = [], []
        for name in services:
            doc, docs = self.model.docs[f"ASIS/{name}/service.md"], self.docs_of(name)
            cells = ""
            for key in ("метод", "экран", "хранилище", "фоновая работа"):
                n = len(docs.get(key, []))
                cells += f'<td class="n{"" if n else " z"}">{n}</td>'
            found = docs.get("проблема", [])
            problems += found
            cell = '<td class="z">нет</td>'
            if found:
                levels = [d.top.value("Важность") for d in found]
                top = next((lv for lv in SEVERITY if lv in levels), "")
                badge = (
                    f'<span class="sev" data-state="{SEVERITY[top]}">{esc(top)}</span>: '
                    if top
                    else ""
                )
                cell = (
                    f'<td><a href="{page(name)}#problems">{badge}{len(found)}</a></td>'
                )
            rows.append(
                f'<tr><td class="c"><a href="{page(name)}">{ic(self.svc_icon(name))}{esc(name)}</a></td>'
                f'<td>{plain(doc.phrase)}</td>{cells}{cell}<td class="n">{len(self.svc_procs(name))}</td></tr>'
            )
        pack = []
        for name in packages:
            doc, docs = self.model.docs[f"ASIS/{name}/service.md"], self.docs_of(name)
            users = (
                ", ".join(
                    f'<a class="mono" href="{page(u)}">{esc(u)}</a>'
                    for u in self.connects(name)
                )
                or "никто"
            )
            pack.append(
                f'<tr><td class="c"><a href="{page(name)}">{ic("pkg")}{esc(name)}</a><span class="lbl">пакет</span></td>'
                f"<td>{plain(doc.phrase)}</td><td>{count(len(docs.get('функция пакета', [])), 'функция')}</td>"
                f'<td colspan="5"><span class="lbl">подключают</span>{users}</td></tr>'
            )
        table = (
            '<section class="list-sec" id="services" aria-label="Сервисы и пакеты"><div class="ref-h">'
            f"<h2>Сервисы и пакеты</h2><span>{count(len(services), 'сервис')} и {count(len(packages), 'пакет')}; "
            'числа — сколько у сервиса документов каждого типа</span></div><article class="blk list" data-type="system">'
            '<div class="bd"><table class="svc-table"><colgroup><col class="w-name"><col class="w-what">'
            '<col class="w-num"><col class="w-num"><col class="w-num"><col class="w-num"><col class="w-prob">'
            '<col class="w-proc"></colgroup><thead><tr><th>Имя</th><th>Что делает</th><th>Методы</th><th>Экраны</th>'
            "<th>Хранилища</th><th>Фоновая работа</th><th>Проблемы</th><th>В процессах</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody>"
            + (f'<tbody class="pk">{"".join(pack)}</tbody>' if pack else "")
            + "</table></div>"
            '<div class="auto"><div class="row2"><span class="lbl">собрано само</span>'
            "<span>имя и фраза — из документа сервиса, числа — по списку его документов</span></div></div></article></section>"
        )
        # объекты: данные сервисов, над которыми есть действия
        objs = []
        for doc in self.objects():
            procs = mapdoc.doc_processes(self.model, doc.rel)
            names = ", ".join(
                self.a_tag(ctx, self.model.docs[p.doc], "", esc(p.title), keys=False)
                for p in (mapdoc.process(self.model, one.process) for one in procs)
                if p is not None
            )
            names = names or f'<span class="lbl">{mapdoc.NOTHING}</span>'
            objs.append(
                f'<tr><td class="c">{self.a_tag(ctx, doc, "", esc(doc.title), keys=False)}</td>'
                f'<td>{plain(doc.phrase)}</td><td><a class="mono" href="{page(doc.service)}">{esc(doc.service)}</a></td>'
                f"<td>{names}</td></tr>"
            )
        if objs:
            table += (
                '<section class="list-sec" id="objects" aria-label="Объекты"><div class="ref-h">'
                f"<h2>Объекты</h2><span>{count(len(objs), 'объект')}: данные сервисов, над которыми есть действия</span>"
                '</div><article class="blk list" data-type="objects"><div class="bd"><table class="obj-table">'
                "<thead><tr><th>Объект</th><th>Что это</th><th>Сервис</th><th>В процессах</th></tr></thead>"
                f"<tbody>{''.join(objs)}</tbody></table></div>"
                '<div class="auto"><div class="row2"><span class="lbl">собрано само</span>'
                "<span>фраза — из документа объекта, процессы — по методам его действий</span></div></div>"
                "</article></section>"
            )
        # процессы
        groups = self.proc_groups()
        plist = []
        for group, found in groups:
            items = []
            for proc in found:
                state, word, _ = self.works(proc)
                nodes, edges = paths.get(proc.key, ([], []))
                who = ", ".join(p.name for p in proc.participants)
                items.append(
                    f'<li class="proc" data-state="{state}" data-proc="{esc(proc.key)}" data-nodes="{esc(" ".join(nodes))}"'
                    f' data-edges="{esc(" ".join(edges))}"><a class="proc-n" href="{esc(self.rel_url(ctx, f"ASIS/_processes/{proc.key}.html"))}">'
                    f'{plain(proc.title)}</a><p class="proc-who">{esc(who)}</p><div class="proc-f"><span class="lbl">'
                    f"{count(len(proc.stages), 'этап')} · {count(len(proc.arrows), 'стрелка')}</span>"
                    f'<span class="st" data-state="{state}">{esc(word)}</span></div></li>'
                )
            head = f'<h3 class="lbl">{esc(group)}</h3>' if group else ""
            plist.append(f'{head}<ul class="plist">{"".join(items)}</ul>')
        named = [g for g, _ in groups if g]
        tally = count(len(procs), "процесс") + (
            f" в {len(named)} {plural(len(named), ('группе', 'группах', 'группах'))}"
            if named
            else ""
        )
        side = (
            '<section class="procs" id="processes" aria-label="Процессы"><div class="ref-h"><h2>Процессы</h2>'
            f"<span>{tally}</span></div>{''.join(plist)}</section>"
        )
        # внешние провайдеры: своей страницы нет, описаны связью зовущего
        ext = []
        for name in self.services:
            for doc in self.docs_of(name).get("связь", []):
                callee, kind = self.callee(doc)
                if kind != "external":
                    continue
                caller = self.a_tag(ctx, doc, "", esc(name), keys=False)
                copy = f"{self.model.root.name}/md/{doc.path}"
                ext.append(
                    f'<article class="blk" data-type="link"><header>{ic("external", style="color: var(--k-external)")}'
                    f'<h3>{esc(callee)}</h3><span class="meta">связь</span></header><div class="bd"><dl class="dl">'
                    f'<dt class="lbl">Кто зовёт</dt><dd><span class="pair">{caller}<i></i>{esc(callee)}</span></dd>'
                    f'<dt class="lbl">Зачем</dt><dd>{self.inline(ctx, doc, doc.paragraph)}</dd></dl></div>'
                    f"{auto(self.in_procs(ctx, doc))}"
                    f'<footer><span class="mono">md/{esc(doc.path)}</span><button class="copy" type="button"'
                    f' data-copy="{esc(copy)}" aria-label="Скопировать адрес документа">{ic("copy")}</button></footer></article>'
                )
        if ext:
            side += (
                '<section class="ext-sec" id="providers" aria-label="Внешние провайдеры"><div class="ref-h">'
                f"<h2>Внешние провайдеры</h2></div>{''.join(ext)}"
                '<p class="note">У провайдера своей страницы нет: он описан связью того, кто его зовёт.</p></section>'
            )
        # паспорт
        facts = []
        if self.change:
            facts.append(
                (
                    "Идёт изменение",
                    f'<a href="{esc(self.rel_url(ctx, CHANGE))}">{plain(self.change.title)}</a>',
                )
            )
        if problems:
            rows = []
            for level, state in SEVERITY.items():
                found = [d for d in problems if d.top.value("Важность") == level]
                links = "; ".join(
                    self.a_tag(
                        ctx,
                        d,
                        "",
                        f"{esc(d.service)} — {plain(d.title.split(':', 1)[0])}",
                        keys=False,
                    )
                    for d in found
                )
                if found:
                    rows.append(
                        f'<div><span class="sev" data-state="{state}">{esc(level)}</span> {len(found)}: {links}</div>'
                    )
            facts.append(("Проблемы", "".join(rows)))
        legend = (
            '<div class="legend"><div class="lg"><div class="g"><span class="lbl">Узел</span>'
            '<span class="k"><span class="box"></span>сервис</span><span class="k"><span class="box pkg"></span>пакет</span>'
            '<span class="k"><span class="box ext"></span>внешний провайдер</span></div>'
            '<div class="g"><span class="lbl">Вид связи</span><span class="k" data-kind="human"><i></i>человек</span>'
            '<span class="k" data-kind="request"><i></i>запрос</span>'
            '<span class="k" data-kind="db"><i></i>своя база</span>'
            '<span class="k" data-kind="external"><i></i>внешний провайдер</span>'
            '<span class="k" data-kind="package"><i class="thin"></i>подключает пакет</span></div></div>'
            f'<div class="lg">{LEGEND_PROCESS}{LEGEND_PROBLEM}</div></div>'
        )
        facts.append(("Обозначения", legend))
        about = str(self.model.settings.get("about") or "")
        system = str(self.model.settings.get("name") or "Система")
        note = f"{ic('map')}система · {count(len(services), 'сервис')}"
        if packages:
            note += f" · {count(len(packages), 'пакет')}"
        note += f" · {count(len(procs), 'процесс')}"
        head = self.head(
            ctx,
            "ASIS/index.md",
            kind="system",
            title=esc(system),
            note=note,
            lead=f'<p class="lead">{plain(about)}</p>' if about else "",
            facts=facts,
            legend="",
            facts_cls="facts sys" if len(facts) == 3 else f"facts sys n{len(facts)}",
        )
        main = (
            f'{head}<div class="sys-zones"><div class="main-col"><section class="board-sec" aria-label="Доска системы">'
            '<div class="ref-h"><h2>Доска</h2><span>узел сервиса или пакета — ссылка на его страницу</span>'
            "<span>наведите на процесс справа — его путь останется ярким</span></div>"
            f'<div class="board-wrap">{board}</div></section>{table}</div>'
            f'<aside class="sys-side" aria-label="Процессы и внешние провайдеры">{side}</aside>'
            '<p class="page-end"><span>Страница собрана из одного документа — оглавления системы.</span>'
            "<span>Оглавление собирается само из документов сервисов, пакетов и процессов.</span></p></div>"
        )
        return self.shell(
            ctx, kind="system", title=system, crumbs=[("Система", "")], main=main
        )

    # ── страница изменения ──

    def read_repo(self, path: str) -> str:
        """Текст файла репо вне md карты (требования изменения); файла нет — пустая строка."""
        if path not in self._texts:
            file = self.model.repo / path
            self._texts[path] = (
                file.read_text(encoding="utf-8-sig") if file.is_file() else ""
            )
        return self._texts[path]

    def requirement(self, path: str, anchor: str) -> dict:
        """Пункт требований по якорю {#…}: название, состояние по пометке, слова решающего, текст, варианты.
        Пункт ищется в том файле требований, на который ведёт ссылка раздела «Решения»; пометки (открыто)
        и (не согласовано) читает mapdoc.text_marks — так же, как «где мы» и проверка."""
        text = self.read_repo(path)
        lines = text.replace("\r\n", "\n").split("\n")
        marks = {mark.line: mark for mark in mapdoc.text_marks(text)}
        for i, line in enumerate(lines):
            if f"{{#{anchor}}}" not in line:
                continue
            mark = marks.get(i + 1)
            body, state = line.strip(), "decided"
            if mark:
                body = mark.plain
                state = "open" if mark.mark == mapdoc.OPEN else "unagreed"
            body = re.sub(r"^[-*]\s+", "", body).strip()
            if not mark and "(по рекомендации)" in body:
                state = "recommended"
                body = body.replace("(по рекомендации)", "").strip()
            bold = re.search(r"\*\*(.+?)\*\*", body)
            rest = body.split(f"{{#{anchor}}}", 1)[1].strip()
            said = who = ""
            if rest.startswith("("):
                level, end = 0, len(rest) - 1
                for j, char in enumerate(rest):
                    level += (char == "(") - (char == ")")
                    if level == 0:
                        end = j
                        break
                note, rest = rest[1:end], rest[end + 1 :].lstrip(" :").strip()
                quote = re.search(r"«.*»", note)
                said = quote.group(0) if quote else ""
                who = (note[: quote.start()] if quote else note).rstrip(" :")
            options = []
            for more in lines[i + 1 :]:
                if not re.match(r"^\s+[-*]\s+", more):
                    break
                options.append(re.sub(r"^\s+[-*]\s+", "", more).strip())
            return {
                "state": state,
                "title": bold.group(1) if bold else "",
                "said": said,
                "who": who,
                "text": rest,
                "options": options,
            }
        return {}

    def questions(self) -> int:
        """Сколько строк требований изменения ждут решающего: пометки (открыто) и (не согласовано) по всему
        набору требований — файл по полю «Требования:» и md папки задачи рядом с ним."""
        files, _ = mapdoc.change_requirements(self.model)
        return len(mapdoc.requirement_marks(files, self.model.repo))

    def doc_ref(self, ctx: Ctx, doc: Doc) -> str:
        """Ссылка на документ с названием его типа — в списках блока работ."""
        href, ref = self.url(ctx, doc)
        title = (
            f'<span class="mono">{esc(doc.title)}</span>'
            if doc.type in KEY_TYPES
            else plain(doc.title)
        )
        data = f' data-ref="{esc(ref)}"' if ref else ""
        return f'<a href="{esc(href)}"{data}><span class="lbl">{esc(doc.type)}</span>{title}</a>'

    def footer(self, doc: Doc) -> str:
        copy = f"{self.model.root.name}/md/{doc.path}"
        return (
            f'<footer><span class="mono">md/{esc(doc.path)}</span><button class="copy" type="button" data-copy="{esc(copy)}"'
            f' aria-label="Скопировать адрес документа">{ic("copy")}</button></footer>'
        )

    def b_work(
        self, ctx: Ctx, block: mapdoc.Block, done: dict[str, bool], approved: bool
    ) -> str:
        """Блок работ: где, после чего, какие документы делает правдой, что в коде, тесты, «Готово, когда»."""
        doc = self.model.docs[block.doc]
        self.placed.setdefault(doc.path, set()).add(ctx.page)
        head, sep, tail = doc.title.partition(": ")
        title = plain(doc.title)
        if sep and head in self.model.services:
            title = f'<span class="mono">{esc(head)}</span>: {plain(tail)}'
        state = "done" if block.done else "waiting"
        badge = (
            f'<span class="st" data-state="done">{ic("check", "ic tick")}сделан</span>'
        )
        if not block.done:
            badge = '<span class="st" data-state="waiting">ждёт</span>'
        where = "".join(
            f'<span class="svc">{esc(w.strip())}</span>'
            for w in re.split(r"[,·]", block.where)
            if w.strip()
        )
        rows = [f'<div class="in"><dt class="lbl">Где</dt><dd>{where}</dd></div>']
        if block.after:
            after = ", ".join(
                f'<a href="#{esc(b)}" data-ref="{esc(b)}">{block_no(b)}</a>'
                for b in block.after
            )
            rows.append(
                f'<div class="in"><dt class="lbl">После</dt><dd>{after}</dd></div>'
            )
        groups: dict[str, list[Doc]] = {"changes": [], "new": [], "gone": []}
        for ln in [*block.docs, *block.gone]:
            aim = self.find("TOBE", doc, ln.to_world, ln.to_path)
            if aim is None:
                self.doc_link(ctx, ln)  # назовёт ошибку: документа нет
            elif ln in block.gone:
                groups["gone"].append(aim)
            else:
                groups[
                    "new" if mapdoc.tobe_kind(self.model, aim) == "новый" else "changes"
                ].append(aim)
        items = []
        for name, (one, many) in (
            ("changes", ("меняется", "меняются")),
            ("new", ("новый", "новые")),
            ("gone", ("уходит", "уходят")),
        ):
            found = groups[name]
            if found:
                refs = "".join(self.doc_ref(ctx, aim) for aim in found)
                items.append(
                    f"<li>{chg(name, one if len(found) == 1 else many)}{refs}</li>"
                )
        if items:
            rows.append(
                f'<div><dt class="lbl">Делает правдой</dt><dd><ul class="true">{"".join(items)}</ul></dd></div>'
            )
        for sec in doc.sections:
            texts = [
                found.group(1) if (found := mapdoc.ITEM_RE.match(text)) else text
                for text in sec.text
            ]
            if not texts:
                continue
            if sec.kind == "Что в коде":
                lis = "".join(
                    f"<li>{self.inline(ctx, doc, text)}</li>" for text in texts
                )
                inner = f'<details><summary>{count(len(texts), "правка")}</summary><ul class="ul">{lis}</ul></details>'
            elif sec.kind == "Тесты":
                lis = ""
                for text in texts:
                    main, _, rest = text.partition(" — ")
                    rest = (
                        f'<span class="lbl">{self.inline(ctx, doc, rest)}</span>'
                        if rest
                        else ""
                    )
                    lis += f"<li><span>{self.inline(ctx, doc, main)}</span>{rest}</li>"
                inner = f'<ul class="tests">{lis}</ul>'
            elif sec.kind == "Готово, когда":
                lis = "".join(
                    f"<li>{ic('box', 'ic off')}{ic('boxed', 'ic on')}<span>{self.inline(ctx, doc, text)}</span></li>"
                    for text in texts
                )
                inner = f'<ul class="ready">{lis}</ul>'
            else:
                continue
            rows.append(
                f'<div><dt class="lbl">{esc(sec.title)}</dt><dd>{inner}</dd></div>'
            )
        if block.done:
            now = f'<span class="lbl">Сделано</span><span>{self.inline(ctx, doc, block.done_text)}</span>'
        elif not approved:
            now = '<span class="lbl">Сейчас</span><span>начнётся после «да» на описание</span>'
        else:
            waits = ", ".join(block_no(b) for b in block.after if not done.get(b))
            now = f'<span class="lbl">Сейчас</span><span>{"ждёт " + waits if waits else "можно делать"}</span>'
        return (
            f'<article class="blk" id="{esc(block.id)}" data-type="block" data-state="{state}"><header>{ic("block")}'
            f'<h3><span class="bn">{block_no(block.id)}</span>{title}</h3>{badge}</header>'
            f'<div class="bd">{self.paras(ctx, doc, doc.top)}<dl class="wk">{"".join(rows)}</dl></div>'
            f'<div class="now">{now}</div>{self.footer(doc)}</article>'
        )

    def page_change(self) -> str:
        """Страница изменения: паспорт, решения, блоки работ волнами, документы изменения с «было → станет»."""
        cdoc = self.change
        assert cdoc is not None
        ctx = Ctx("TOBE", CHANGE)
        self.put(ctx, cdoc)
        top = cdoc.top
        blocks = mapdoc.blocks(self.model)
        for block in blocks:
            ctx.here[block.doc] = block.id
        # документы изменения: новые версии, новые документы и уходящие
        docs: list[tuple[Doc, str, Doc | None]] = []
        for doc in self.model.docs.values():
            if (
                doc.world == "TOBE"
                and doc.type
                and doc.type not in ("изменение", "блок работ")
            ):
                state = (
                    "new" if mapdoc.tobe_kind(self.model, doc) == "новый" else "changes"
                )
                docs.append((doc, state, self.model.docs.get(f"ASIS/{doc.rel}")))
        docs += [(self.model.docs[f"ASIS/{rel}"], "gone", None) for rel in self.gone]
        for doc, _, _ in docs:
            ctx.here[doc.path] = block_id(doc.rel)
        order = [kind for kind, *_ in FOLDERS]
        docs.sort(
            key=lambda item: (
                order.index(item[0].type) if item[0].type in order else -1,
                item[0].rel,
            )
        )
        why = {}
        gone_sec = next((sec for sec in cdoc.sections if sec.kind == "Уходят"), None)
        for text in gone_sec.text if gone_sec else []:
            found = mapdoc.LINK_RE.search(masked(text))
            if found:
                aim = self.target(ctx, cdoc, text[found.start(2) : found.end(2)])[0]
                if aim:
                    why[aim.path] = self.inline(
                        ctx, cdoc, text[found.end() :].lstrip(" —").strip()
                    )
        groups: dict[str, list[tuple[Doc, str, Doc | None]]] = {}
        for item in docs:
            key = item[0].service or (
                "_processes" if item[0].type == "процесс" else "_other"
            )
            groups.setdefault(key, []).append(item)
        keys = sorted(
            groups,
            key=lambda k: (
                self.services.index(k) if k in self.services else len(self.services),
                k,
            ),
        )

        def tally(items: list[tuple[Doc, str, Doc | None]]) -> str:
            out = ""
            for state, word in (
                ("new", "новый"),
                ("changes", "меняется"),
                ("gone", "уходит"),
            ):
                n = sum(1 for _, s, _ in items if s == state)
                out += chg(state, count(n, word)) if n else ""
            return out

        sections, side_docs = [], []
        for key in keys:
            items = groups[key]
            name = {"_processes": "процессы", "_other": "прочее"}.get(key, key)
            icon = ic("process" if key == "_processes" else self.svc_icon(key))
            label = (
                name
                if key.startswith("_")
                else f'<span class="mono">{esc(name)}</span>'
            )
            body = ""
            for doc, state, old in items:
                fr = Frame(state=state, why=why.get(doc.path, ""))
                body += self.block(replace(ctx, cmp=Cmp(old)), doc, fr)
            cls = "g-doc g-wide" if len(items) > 2 else "g-doc"
            sections.append(
                f'<section class="{cls}" id="g-{esc(key)}" aria-label="Документы {esc(name)}"><h3 class="g-h">{icon}{label}'
                f'<span class="cnt">{count(len(items), "документ")}</span><span class="tally">{tally(items)}</span></h3>'
                f'<div class="blocks">{body}</div></section>'
            )
            side_docs.append(
                f'<li><a href="#g-{esc(key)}"><span class="nm">{icon}{esc(name)}<span class="n">{len(items)}</span></span>'
                f'<span class="marks">{tally(items)}</span></a></li>'
            )
        # решения: строки раздела «Решения» ведут на пункты требований, состояние — по пометке пункта
        words = {
            "decided": "решено",
            "recommended": "по рекомендации",
            "unagreed": "не согласовано",
            "open": "открыто",
        }
        decider = self.model.settings.get("decider") or {}
        to_whom = (
            str(decider.get("to") or "решающему")
            if isinstance(decider, dict)
            else "решающему"
        )
        whom = (
            str(decider.get("name") or "решающий")
            if isinstance(decider, dict)
            else "решающий"
        )
        decisions, states = [], dict.fromkeys(words, 0)
        dec_sec = next((sec for sec in cdoc.sections if sec.kind == "Решения"), None)
        for text in dec_sec.text if dec_sec else []:
            item = mapdoc.ITEM_RE.match(text)
            found = mapdoc.LINK_RE.search(masked(text))
            if not item or not found:
                continue
            short, raw = (
                text[found.start(1) : found.end(1)],
                text[found.start(2) : found.end(2)],
            )
            scope, _, path, anchor = mapdoc.link_target(
                "TOBE", cdoc.rel, raw, self.model.root.name
            )
            req = (
                self.requirement(path, anchor)
                if scope == mapdoc.IN_REPO and anchor
                else {}
            )
            state = req.get("state", "decided")
            states[state] += 1
            if req.get("said"):
                said = f'<p class="said">{esc(req["said"])} <span class="lbl">— {esc(req["who"])}</span></p>'
            elif state == "recommended":
                said = '<p class="said none">Решила сессия сама, по рекомендации: цена и отвергнутое — в пункте требований.</p>'
            elif state == "unagreed":
                said = f'<p class="said none">Предложение сессии: {esc(whom)} ещё не ответил.</p>'
            elif state == "open":
                said = f'<p class="said none">Вопрос {esc(to_whom)}: варианты с ценой, рекомендуемый — первым.</p>'
            else:
                said = ""
            rows = f'<dt class="lbl">Суть</dt><dd>{plain(short)}</dd>'
            full = ""
            if req.get("text"):
                full = f'<details class="req"><summary>Требование целиком</summary><p>{plain(bare_links(req["text"]))}</p></details>'
            options = "".join(
                f"<li>{plain(bare_links(opt))}</li>" for opt in req.get("options", [])
            )
            options = f'<ol class="opts">{options}</ol>' if options else ""
            where = (
                f'<span class="mono addr-s">{esc(path)}#{esc(anchor)}</span>'
                if req
                else ""
            )
            n = len(decisions) + 1
            decisions.append(
                f'<li class="dec" id="dec-{n}" data-state="{state}"><div class="dec-h"><span class="num">{n}</span>'
                f'<h3>{plain(req.get("title") or short)}</h3><span class="dst" data-state="{state}">{words[state]}</span></div>'
                f'<div class="dec-b">{said}<dl class="dl">{rows}</dl>{options}{full}{where}</div></li>'
            )
        summary = " · ".join(f"{n} {words[state]}" for state, n in states.items() if n)
        decs = (
            '<section class="decs" id="decisions" aria-labelledby="h-dec"><div class="ref-h"><h2 id="h-dec">Решения</h2>'
            f'<span>{summary}</span></div><ol class="dec-list">{"".join(decisions)}</ol></section>'
        )
        # паспорт: можно ли начинать код
        asked = self.questions()
        approved = top.get("Описание утверждено")
        ready = sum(1 for b in blocks if b.done)
        if asked:
            gate = (
                '<span class="st" data-state="hold">Код начинать нельзя</span>: '
                f'<a href="#decisions">{count(asked, "вопрос")} {esc(to_whom)}</a>'
            )
        elif approved:
            gate = (
                f'<span class="st" data-state="approved">{ic("check", "ic tick")}Описание утверждено</span> '
                f"{self.inline(ctx, cdoc, approved.value)}. "
                f"Готово {ready} из {len(blocks)} {plural(len(blocks), ('блока', 'блоков', 'блоков'))}"
            )
        else:
            gate = '<span class="st" data-state="hold">Код начинать нельзя</span>: описание ждёт «да»'
        # блоки работ волнами
        done = {b.id: b.done for b in blocks}
        waves: dict[int, list[mapdoc.Block]] = {}
        for block in blocks:
            waves.setdefault(block.wave, []).append(block)
        wave_html, side_blocks = [], []
        for wave in sorted(waves, key=lambda w: (w == 0, w)):
            after = sorted({a for b in waves[wave] for a in b.after})
            if wave == 0:
                name, note = "Вне волн", "в поле «После» круг"
            else:
                name = f"Волна {wave}"
                note = (
                    "идёт первой"
                    if wave == 1
                    else "после " + ", ".join(block_no(a) for a in after)
                )
            cards = "".join(
                self.b_work(ctx, b, done, bool(approved) and not asked)
                for b in waves[wave]
            )
            wave_html.append(
                f'<section class="wave" aria-label="{name}"><h3 class="wave-h">{name}<span class="lbl">{note}</span></h3>'
                f'<div class="wave-b">{cards}</div></section>'
            )
            links = ""
            for b in waves[wave]:
                state = (
                    f'<span class="st" data-state="done">{ic("check", "ic tick")}сделан</span>'
                    if b.done
                    else '<span class="st" data-state="waiting">ждёт</span>'
                )
                links += (
                    f'<li><a href="#{esc(b.id)}" data-ref="{esc(b.id)}"><span class="nm"><span class="bn">{block_no(b.id)}</span>'
                    f'<span>{plain(b.title)}</span></span><span class="marks">{state}</span></a></li>'
                )
            side_blocks.append(f'<div class="grp">{name}</div><ul>{links}</ul>')
        work = (
            '<section class="work" id="blocks" aria-labelledby="h-work"><div class="ref-h"><h2 id="h-work">Блоки работ</h2>'
            f"<span>{count(len(blocks), 'блок')} в {len(waves)} {plural(len(waves), ('волне', 'волнах', 'волнах'))}: "
            f'блоки одной волны идут одновременно</span></div><div class="waves">{"".join(wave_html)}</div></section>'
        )
        # что не задето и что увидит человек
        notes = ""
        for sec in cdoc.sections:
            if sec.kind in ("Не задеты", "Последствия") and sec.text:
                notes += f'<section><div class="ref-h"><h2>{esc(sec.title)}</h2></div>{self.paras(ctx, cdoc, sec)}</section>'
        notes = f'<div class="after">{notes}</div>' if notes else ""
        all_docs = (
            '<section class="docs" id="docs" aria-labelledby="h-docs"><div class="ref-h"><h2 id="h-docs">Документы изменения</h2>'
            f"<span>{count(len(docs), 'документ')} в новом виде. Отметка стоит у изменённого места, под ним — «было».</span>"
            f'</div><div class="groups">{"".join(sections)}</div></section>'
        )
        side = (
            '<aside class="chg-side" aria-label="В изменении"><h2>В изменении</h2><h3>Документы</h3>'
            f"<ul>{''.join(side_docs)}</ul><h3>Блоки работ</h3>{''.join(side_blocks)}</aside>"
        )
        services = {doc.service for doc, _, _ in docs if doc.service}
        procs = sum(1 for doc, _, _ in docs if doc.type == "процесс")
        note = f"{ic('change')}изменение · {count(len(services), 'сервис')}"
        if procs:
            note += f" · {count(procs, 'процесс')}"
        note += f" · {count(len(docs), 'документ')}"
        branch = self.inline(ctx, cdoc, top.value("Ветка"))
        # ревью ветки — рядом с «Описание утверждено»: поле пишет шаг сдачи
        described = f'<div class="gate">{gate}</div>'
        if top.get("Ревью"):
            described += f'<div><span class="lbl">Ревью</span> {self.inline(ctx, cdoc, top.value("Ревью"))}</div>'
        reqs = self.inline(ctx, cdoc, top.value("Требования"))
        if top.get("Размер"):
            reqs += f'<div><span class="lbl">Размер</span> {self.inline(ctx, cdoc, top.value("Размер"))}</div>'
        legend = (
            '<div class="g"><span class="lbl">Документ и место в нём</span>'
            f"{chg('new')}{chg('changes')}<span>под изменённым — строка «было»</span>{chg('gone')}</div>"
            '<div class="g"><span class="lbl">Решение</span>'
            + "".join(
                f'<span class="dst" data-state="{state}">{word}</span>'
                for state, word in words.items()
            )
            + '</div><div class="g"><span class="lbl">Блок работ</span><span class="st" data-state="waiting">ждёт</span>'
            f'<span class="st" data-state="done">{ic("check", "ic tick")}сделан</span></div>'
            + legend_kinds(
                [kind for kind in ("человек", "запрос", "база", "внешний провайдер")]
            )
        )
        head = self.head(
            ctx,
            cdoc.path,
            kind="change",
            title=plain(cdoc.title),
            note=note,
            lead=self.lead(ctx, cdoc),
            facts=[
                ("Ветка", branch),
                ("Требования", reqs),
                ("Описание", described),
                ("Документы", f'<div class="tally">{tally(docs)}</div>'),
            ],
            legend=legend,
        )
        main = f'{head}<div class="zones"><div class="main"><div class="plan">{decs}{work}</div>{notes}{all_docs}</div>{side}</div>'
        crumbs = [("Система", SYSTEM), ("Изменение", CHANGE), (plain(cdoc.title), "")]
        return self.shell(
            ctx, kind="change", title=cdoc.title, crumbs=crumbs, main=main
        )

    # ── оглавления md и список для поиска ──

    def md_system(self) -> str:
        """md/ASIS/index.md — оглавление системы по шаблону templates/system.md."""
        settings = self.model.settings
        out = [MARK, f"# {settings.get('name') or 'Система'}", ""]
        if settings.get("about"):
            out += [str(settings["about"]), ""]
        services = [n for n in self.services if self.kind(n) != "package"]
        packages = [n for n in self.services if self.kind(n) == "package"]
        if services:
            out += ["## Сервисы", ""]
        for name in services:
            doc, docs = self.model.docs[f"ASIS/{name}/service.md"], self.docs_of(name)
            numbers = " · ".join(
                f"{word} {len(docs.get(kind, []))}"
                for word, kind in (
                    ("методов", "метод"),
                    ("экранов", "экран"),
                    ("хранилищ", "хранилище"),
                    ("проблем", "проблема"),
                )
            )
            out.append(
                f"- [{name}]({name}/service.md) — {bare_links(doc.phrase)} · {numbers}"
            )
        if packages:
            out += ["", "## Пакеты", ""]
        for name in packages:
            doc, docs = self.model.docs[f"ASIS/{name}/service.md"], self.docs_of(name)
            users = ", ".join(self.connects(name)) or "никто"
            out.append(
                f"- [{name}]({name}/service.md) — {bare_links(doc.phrase)} · функций {len(docs.get('функция пакета', []))}"
                f" · подключают: {users}"
            )
        found = self.objects()
        if found:
            out += ["", "## Объекты", ""]
        for doc in found:
            line = (
                f"- [{doc.title}]({doc.rel}) — {bare_links(doc.phrase)} · {doc.service}"
            )
            procs = [p.title for p in mapdoc.doc_processes(self.model, doc.rel)]
            if procs:
                line += f" · в процессах: {', '.join(procs)}"
            out.append(line)
        groups = self.proc_groups()
        if groups:
            out += ["", "## Процессы"]
        for group, procs in groups:
            out += ["", f"### {group or 'Без группы'}", ""]
            for proc in procs:
                who = ", ".join(p.name for p in proc.participants)
                state = {
                    "works": "работает",
                    "partly": "частично",
                    "broken": "не работает",
                }.get(self.works(proc)[0], "")
                out.append(
                    f"- [{proc.title}](_processes/{proc.key}.md) — {who} · этапов {len(proc.stages)}"
                    f" · стрелок {len(proc.arrows)}" + (f" · {state}" if state else "")
                )
        ext, problems = [], []
        for name in self.services:
            docs = self.docs_of(name)
            for doc in docs.get("связь", []):
                callee, kind = self.callee(doc)
                if kind == "external":
                    ext.append(f"- {callee} — зовёт [{name}]({doc.rel})")
            problems += docs.get("проблема", [])
        if ext:
            out += ["", "## Внешние провайдеры", "", *ext]
        if problems:
            out += ["", "## Проблемы", ""]
            rank = list(SEVERITY)
            problems.sort(
                key=lambda d: (
                    rank.index(d.top.value("Важность"))
                    if d.top.value("Важность") in rank
                    else 9
                )
            )
            out += [
                f"- {d.top.value('Важность')} · [{d.title}]({d.rel}) — {d.service}"
                for d in problems
            ]
        return "\n".join(out) + "\n"

    def md_service(self, name: str) -> str:
        """md/ASIS/<сервис>/index.md — оглавление сервиса: объект, одна фраза, ссылка, в каких процессах участвует."""
        doc, docs = self.model.docs[f"ASIS/{name}/service.md"], self.docs_of(name)
        out = [
            MARK,
            f"# {name} — оглавление",
            "",
            bare_links(doc.phrase),
            "",
            f"Документ сервиса: [{name}](service.md)",
        ]
        for kind, _, _, _, title in FOLDERS:
            found = docs.get(kind, [])
            if not found:
                continue
            out += ["", f"## {title}", ""]
            for one in found:
                line = f"- [{one.title}]({one.rel.split('/', 1)[1]})"
                if one.phrase:
                    line += f" — {bare_links(one.phrase)}"
                if kind == "настройки":
                    line += f" — настроек {sum(1 for sec in one.sections if sec.level == 3)}"
                procs = [p.title for p in mapdoc.doc_processes(self.model, one.rel)]
                if procs:
                    line += f" · в процессах: {', '.join(procs)}"
                out.append(line)
        return "\n".join(out) + "\n"

    def keys(self) -> str:
        """html/_shared/keys.js — список для поиска в шапке: название, что это, адрес от папки html/."""
        ctx = Ctx("ASIS", "index.html")
        found: list[dict[str, str]] = []

        def add(title: str, kind: str, doc: Doc, anchor: str = "") -> None:
            where = self.home(doc, doc.world)
            if where:
                found.append(
                    {
                        "t": bare(title),
                        "k": kind,
                        "u": self.rel_url(ctx, where[0], spot_id(where[1], anchor)),
                    }
                )

        found.append(
            {
                "t": str(self.model.settings.get("name") or "Система"),
                "k": "система",
                "u": SYSTEM,
            }
        )
        for proc in mapdoc.processes(self.model, "ASIS"):
            add(proc.title, "процесс", self.model.docs[proc.doc])
        for name in self.services:
            add(name, self.kind_word(name), self.model.docs[f"ASIS/{name}/service.md"])
            for kind, docs in self.docs_of(name).items():
                for doc in docs:
                    add(doc.title, f"{kind} · {name}", doc)
                    for sec in doc.sections:
                        if not sec.anchor:
                            continue
                        if kind == "срез" or (
                            kind == "фоновая работа" and sec.kind == "шаг"
                        ):
                            add(sec.title, f"шаг · {name}", doc, sec.anchor)
                        elif kind == "хранилище":
                            add(
                                f"{doc.title}.{sec.title}",
                                f"колонка · {name}",
                                doc,
                                sec.anchor,
                            )
                        elif kind == "настройки" and sec.level == 3:
                            add(sec.title, f"настройка · {name}", doc, sec.anchor)
        if self.change:
            add(self.change.title, "изменение", self.change)
        rows = ",\n".join(
            json.dumps(one, ensure_ascii=False, sort_keys=True) for one in found
        )
        return f"/* Собрано build.py: список для поиска по карте. Руками не править. */\nwindow.MAP_KEYS = [\n{rows}\n];\n"

    # ── сборка целиком ──

    def build(self) -> dict[str, str]:
        """Все собранные файлы: путь от корня карты → текст. Ошибки сборки копятся в self.errors."""
        out: dict[str, str] = {"md/ASIS/index.md": self.md_system()}
        for name in self.services:
            out[f"md/ASIS/{name}/index.md"] = self.md_service(name)
        out[f"html/{SYSTEM}"] = self.page_system()
        for name in self.services:
            out[f"html/ASIS/{name}/service.html"] = self.page_service(name)
        for proc in mapdoc.processes(self.model, "ASIS"):
            out[f"html/ASIS/_processes/{proc.key}.html"] = self.page_process(proc)
        if self.change:
            out[f"html/{CHANGE}"] = self.page_change()
        for name in ("page.css", "page.js"):
            out[f"html/_shared/{name}"] = (
                (PAGES / name).read_text(encoding="utf-8").replace("\r\n", "\n")
            )
        out["html/_shared/keys.js"] = self.keys()
        for doc in self.model.docs.values():
            if doc.path not in self.placed:
                self.error(f"md/{doc.path} · документ не стоит ни на одной странице")
        self.errors += [e for e in check_links(out) if e not in self.errors]
        return out


def block_no(block: str) -> str:
    """Номер блока работ для человека: «b1» → «Б1»."""
    digits = re.sub(r"\D", "", block)
    return f"Б{digits}" if digits else esc(block)


def bare_links(text: str) -> str:
    """Текст требований: ссылка md — её текстом (цели — не документы карты)."""
    return mapdoc.LINK_RE.sub(lambda m: m.group(1), text)


def check_links(files: dict[str, str]) -> list[str]:
    """Сверка собранных страниц: каждый id на странице один, каждая ссылка ведёт на собранную страницу и на id,
    который на ней есть. Возвращает ошибки строками «страница · что не так»."""
    pages = {path: text for path, text in files.items() if path.endswith(".html")}
    ids = {path: re.findall(r'\sid="([^"]*)"', text) for path, text in pages.items()}
    errors = []
    for path, text in pages.items():
        twice = sorted({one for one in ids[path] if ids[path].count(one) > 1})
        errors += [f"{path} · id «{one}» стоит на странице дважды" for one in twice]
        for raw in re.findall(r'\s(?:href|src)="([^"]*)"', text):
            url = html.unescape(raw)
            if re.match(r"^[a-z][a-z0-9+.-]*:", url):
                continue
            file, _, frag = url.partition("#")
            aim = (
                posixpath.normpath(posixpath.join(posixpath.dirname(path), file))
                if file
                else path
            )
            if aim not in files:
                errors.append(f"{path} · ссылка «{url}»: страницы {aim} нет")
            elif frag and aim in ids and frag not in ids[aim]:
                errors.append(
                    f"{path} · ссылка «{url}»: на странице {aim} нет места #{frag}"
                )
    return errors


def sync(root: Path, files: dict[str, str], check: bool) -> list[str]:
    """Сверяет собранное с диском и, если не check, записывает. Возвращает отличия строками «путь · что не так».
    Лишнее в html/ и собранные оглавления md, которых больше нет в сборке, удаляются. Чужую папку html/ — ту,
    что сборщик не собирал (в ней нет его _shared/keys.js), — он не чистит: только дописывает своё."""
    diffs = []
    keys = root / "html" / "_shared" / "keys.js"
    ours = keys.is_file() and "build.py" in keys.read_text("utf-8", "replace")[:200]
    for rel, text in files.items():
        path, data = root / rel, text.encode("utf-8")
        old = path.read_bytes().replace(b"\r\n", b"\n") if path.is_file() else None
        if old == data:
            continue
        diffs.append(
            f"{rel} · {'файла нет' if old is None else 'отличается от свежего'}"
        )
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    extra = [p for p in (root / "html").rglob("*") if p.is_file()] if ours else []
    for path in [
        *(root / "md" / "ASIS").glob("index.md"),
        *(root / "md" / "ASIS").glob("*/index.md"),
    ]:
        if path.read_text(encoding="utf-8-sig", errors="replace").startswith(MARK):
            extra.append(path)
    for path in sorted(extra):
        rel = path.relative_to(root).as_posix()
        if rel not in files:
            diffs.append(f"{rel} · лишний файл")
            if not check:
                path.unlink()
    return diffs


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="build.py",
        description="Сборщик страниц карты. Подробности — в шапке файла.",
    )
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="ничего не писать; код 1, если собранное устарело",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else mapdoc.default_root()
    try:
        model = mapdoc.load(root)
    except mapdoc.MapError as error:
        print(f"build: {error}", file=sys.stderr)
        return 2
    site = Site(model)
    files = site.build()
    if site.errors:
        print(
            f"build: ошибок сборки — {len(site.errors)}, ничего не записано",
            file=sys.stderr,
        )
        for error in site.errors:
            print(f"  {error}", file=sys.stderr)
        return 1
    diffs = sync(root, files, args.check)
    pages = sum(1 for rel in files if rel.endswith(".html"))
    if args.check:
        for diff in diffs:
            print(f"  {diff}")
        print(
            f"build --check: {'собранное устарело — ' + str(len(diffs)) if diffs else 'собранное свежо'}"
        )
        return 1 if diffs else 0
    print(
        f"build: страниц {pages}, файлов {len(files)}, записано или убрано {len(diffs)} — {root / 'html'}"
    )
    if model.errors:
        print(
            f"build: ошибок разбора md — {len(model.errors)}; их называет проверка карты"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
