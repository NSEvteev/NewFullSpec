"""Проверка карты: документы md сверяются с шаблонами своих типов, друг с другом, с кодом и с «как будет».

Зачем. Документы карты пишут сессии и агенты, а читают их другие сессии, сборщик страниц и команды. Ошибку
в документе — ссылку в никуда, поле не из шаблона, шаг без стрелки, метод без описания — должен ловить скрипт,
а не читатель. Каждая строка проверки говорит, где ошибка, какая она и что сделать.

Кто зовёт. Сессия после правки документов и перед коммитом; хук после правки md карты (hook.py — режим --doc);
change.py после переноса «как будет» в «как есть»; тесты tests/test_check.py. Команды — из корня репо:

  python architecture/tools/check.py --root <корень карты>
      все проверки; печатает ошибки и строку «ошибок: N»; есть предупреждения — после неё они и последней
      строкой «предупреждений: N»
  python architecture/tools/check.py --root <корень карты> --staged
      то же, но показывает ошибки только документов, изменённых в индексе git, и документов, которые на них
      ссылаются
  python architecture/tools/check.py --root <корень карты> --doc md/ASIS/orders/methods/orders-get.md
      то же, но показывает ошибки только названных документов (можно несколько через пробел) и документов,
      которые на них ссылаются. Путь — от корня карты (md/ASIS/…), от папки md (ASIS/…, TOBE/…) или внутри
      мира (orders/… — тогда «как есть»); годится и полный путь файла
  python architecture/tools/check.py --root <корень карты> --accept
      записать контрольные суммы кода, на который ведут «Код:» сверяемых документов, в md/.sums.json
  python architecture/tools/check.py --root <корень карты> --accept src/orders/orders/api.py::read_order
      записать сумму одного имени (можно несколько через пробел): документ сверен с изменившимся кодом

Корень карты — папка с project/ и md/; корень репо для путей «Код:» — папка над ним. Без --root — карта репо.

Строка ошибки: <путь md от корня карты>[:<раздел>] · <код> · <что не так и что сделать>. Раздел — якорь, а где
якоря нет — заголовок. У ошибки не о документе на месте пути стоит файл или папка, о которых речь.

Проверки и их коды (номер — как в tests/test_check.py и в папках samples/bad/<номер>-<имя>/):
   1 разбор     ошибки разбора, которые накопила модель mapdoc: нет заголовка, битая таблица, «Код:» не разобран,
                пункт объекта не по шаблону или строка раздела объекта — не пункт
   2 ссылка     ссылка md ведёт на существующий файл и якорь; у документа «как будет» цель ищется сначала
                в md/TOBE, потом в md/ASIS; после изменения ссылка не должна вести на уходящий документ
                и на якорь, которого нет в новой версии цели
   3 шаблон     документ соответствует шаблону типа по таблице mapdoc.TYPES: первый абзац, обязательные поля
                и разделы, поля и разделы не из шаблона, порядок, якоря разделов, колонки таблиц, виды и id
                стрелок; «События:» у потока, «Кто подключает» у пакета, единицы из списка настроек проекта;
                у объекта — «Хранилище:» на хранилище своего сервиса или «нет», у свойства «Задаёт:» и
                «Значения:», переход — по свойству с перечнем «…» и значениями из него, пять действий (создать,
                список, один, изменить, удалить) первыми и по порядку, итог — документ метода или «нет», «Где
                видно» — документы экранов, «нет» — только в «Переходы» и «Где видно», пометок требований нет;
                место «<…>» из скелета шаблона, оставшееся незаполненным; имя поля с опечаткой («Вручнуюю:») —
                разбор принял бы такую строку за текст
   4 потолок    первый абзац метода — не длиннее двух фраз, процесса — четырёх
   5 связи      «Обрабатывает:», «Читает:», «Пишет:», «Зовёт:», «Проблемы:» стоят только там, где их разрешает
                шаблон; у метода и экрана «Читает:», «Пишет:», «Зовёт:» — только если его не обрабатывает ни
                один шаг; у фоновой работы с шагами — только в шагах
   6 шаги       у среза есть процесс, и сервис — его участник; каждый шаг среза стоит хотя бы в одном «внутри»
                своего процесса; каждая ссылка «внутри» ведёт на шаг среза того же процесса или фоновой работы;
                участники стрелок названы в «Участники:»
   7 вызов      «Зовёт:» ведёт на раздел документа связи или на функцию пакета; раздел связи с сервисом системы
                несёт «Метод:» — ссылку на документ метода, у связи с провайдером этого поля нет
   8 код        «Код:» стоит там, где его требует шаблон, — у сервисов с кодом; у сервиса с code: false
                в реестре и у проблемы с «Смотри:» поля «Код:» нет
   9 функция    «Код:» ведёт на существующий файл и имя в нём — через symbols.py
  10 сумма      текст кода, на который ведёт «Код:», тот же, что в md/.sums.json; изменился — строка
                «сверить: <документ и раздел> — изменилась <путь::имя>»: ошибка, пока документ не сверят
                с кодом и не примут заново (--accept); у новой ссылки суммы ещё нет — тоже ошибка
  11 полнота    у сервиса есть md/ASIS/<сервис>/.facts.json — метод, таблица, настройка окружения, функция
                пакета, экран из фактов описаны документом или разделом, а описанное есть в фактах; колонка
                с разделом есть в таблице; у числовой колонки названа единица. Служебные имена — service_names
                настроек проекта — пропускаются
  12 как-будет  каждый новый и изменённый документ md/TOBE стоит в «Документы:» ровно одного блока; блок
                называет только документы «как будет»; уходящий назван в «Уходят» change.md, есть в md/ASIS
                и не лежит в md/TOBE; «После:» блоков без кругов; описание утверждено — в требованиях (файл
                по полю «Требования:» и md папки задачи рядом с ним: mapdoc.change_requirements) нет пометок
                (открыто) и (не согласовано); документ md/TOBE, побайтно равный md/ASIS, — «не меняется»
  13 дом        каждый документ стоит хотя бы на одной странице: у документа папки сервиса есть service.md
                этого сервиса, у документа «как будет» — change.md

Предупреждения. Кроме ошибок проверка называет слова, которые стоит заменить. Предупреждение — не ошибка: код
выхода не меняет, печатается после строки «ошибок: N», последней строкой — «предупреждений: N»; предупреждений
нет — нет и этих строк. Код у предупреждений один — «слово»:
  слово из ключа words настроек проекта («слово: замена») в тексте документа — строка
      <путь md от корня карты>[:<раздел>] · слово · «<слово, как написано>» — замени: <замена>
  слово из ключа qualifiers («слово: [уточнения]»), когда в той же фразе нет ни одного уточнения, — строка
      <путь md от корня карты>[:<раздел>] · слово · «<слово, как написано>» — уточни в той же фразе: <уточнения>
Слово — начало слова, регистр не важен: «раннер» ловит «раннера» и «Раннеры». Слово заглавными буквами (API) —
целиком и с учётом регистра. После «/» и «-» слово не ищется: там часть пути или имени (/api/v1). Не смотрится то,
что стоит в `обратных кавычках`, в ссылке md (её текст и адрес), в якоре {#…} и внутри ограды ```: там имена из
кода. Уточнение засчитывается везде, и в кавычках, и в ссылке. Фраза кончается точкой, «!», «?» или «…». Собранные
оглавления не смотрятся. Одно слово в одном разделе называется один раз. С --doc и --staged предупреждения
показываются только по самим названным или изменённым документам — без тех, кто на них ссылается. Ключей words
и qualifiers в настройках нет — предупреждений нет.

Пока идёт изменение. Связи между документами (проверки 2, 5, 6, 7) сверяются дважды: в мире «как есть» и в мире
«как будет» — md/TOBE поверх md/ASIS без уходящих. Ошибка нетронутого документа «как есть», которая появляется
только в мире «как будет», помечена словами «после изменения». С кодом (проверки 9, 10, 11) сверяются только
документы «как есть», которых изменение не трогает: у документа с новой версией в md/TOBE и у уходящего код
уже может быть переписан блоком, а у документа md/TOBE — ещё не написан. Их сверяют после переноса.

Суммы — md/.sums.json: {"about": что это, "sums": {"<путь от корня репо>::<имя>": "<сумма>"}}; путь без «::» —
файл целиком. Пишет только --accept. Без имён он записывает суммы сверяемых документов и убирает суммы, на
которые больше никто не ссылается; суммы кода, на который ведут только документы изменения, не трогает.

Факты — md/ASIS/<сервис>/.facts.json: их вынимает из кода разбор (FACTS.md рядом). Проверка читает из раздела
каждой части списки methods (method, path), tables (name, columns: name, type), settings (name, kind), exports
(name), pages (path) — от какой бы части они ни пришли.

Что читает: карту через mapdoc.load (с ней — настройки проекта: units, service_names, words, qualifiers), код
по ссылкам «Код:», md/.sums.json, md/ASIS/<сервис>/.facts.json, файлы требований изменения; для предупреждений —
текст документов md; с --staged — индекс git. Что пишет: только md/.sums.json и только с --accept.

Коды выхода: 0 — ошибок нет (предупреждения кода не меняют), у --accept — суммы записаны; 1 — есть ошибки,
у --accept — имени нет в карте или в коде; 2 — неверный вызов: в корне карты нет md/, неизвестный флаг, git
не ответил на --staged, у --doc назван файл, который не лежит в md/ASIS или md/TOBE этой карты.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapdoc  # noqa: E402
import symbols  # noqa: E402

# Коды проверок: номер проверки → код в строке ошибки.
PARSE = "разбор"
LINK = "ссылка"
TEMPLATE = "шаблон"
LENGTH = "потолок"
RELATION = "связи"
STEP = "шаги"
CALL = "вызов"
CODE = "код"
SYMBOL = "функция"
SUM = "сумма"
FACTS = "полнота"
TOBE = "как-будет"
HOME = "дом"
CODES = {
    1: PARSE,
    2: LINK,
    3: TEMPLATE,
    4: LENGTH,
    5: RELATION,
    6: STEP,
    7: CALL,
    8: CODE,
    9: SYMBOL,
    10: SUM,
    11: FACTS,
    12: TOBE,
    13: HOME,
}

# Код предупреждений: слова, которые стоит заменить или уточнить. В CODES его нет: предупреждение — не ошибка.
WORD = "слово"
# Слово ищется с начала слова; после «/» и «-» стоит часть пути или имени (`/api/v1`), а не слово.
WORD_START = r"(?<![\w/-])"
ANCHOR_MARK_RE = re.compile(r"\{#[^}\s]*\}")

# Потолок первого абзаца: тип документа → сколько фраз.
LIMITS = {"метод": 2, "процесс": 4}
# Поля, которые у точки входа пишутся, только если её не обрабатывает ни один шаг.
OWN_RELATIONS = ("Читает", "Пишет", "Зовёт")
MOMENT_FIELDS = ("Хранится", "Означает", "Пример")
# Типы колонок, которым нужна единица (имя типа — до скобки, строчными).
NUMERIC = frozenset(
    "integer int int2 int4 int8 bigint smallint numeric decimal real float float4"
    " float8 money".split()
) | {"double precision"}
# Настройки из фактов, которым нужен раздел: поле класса настроек и чтение окружения в коде.
SETTING_KINDS = ("", "field", "environ")
FACT_LISTS = ("methods", "tables", "settings", "exports", "pages")
ANCHOR_RE = re.compile(r"^[a-z0-9_-]+$")
UNIT_RE = re.compile(r"^`([^`]+)`\s*—\s*(.+)$")
PHRASE_END_RE = re.compile(r"[.!?…]+[»”\")]*(?=\s|$)")
SUMS_ABOUT = (
    "Контрольные суммы текста кода, на который ведут «Код:» документов карты."
    " Пишет check.py --accept, руками не правится. sums: «путь от корня репо::имя»"
    " (без «::» — файл целиком) → сумма текста на день, когда документ сверили с кодом."
)
AFTER_CHANGE = " — так станет после изменения: возьми документ в md/TOBE и поправь там"


@dataclass(frozen=True)
class Finding:
    """Одна ошибка проверки."""

    path: str  # путь от корня карты: «md/ASIS/orders/service.md»; не о документе — файл или папка
    section: str  # якорь или заголовок раздела; "" — документ целиком
    code: str  # код проверки
    text: str  # что не так и что сделать
    line: int = field(default=0, compare=False)  # строка документа: только для порядка

    def __str__(self) -> str:
        place = f"{self.path}:{self.section}" if self.section else self.path
        return f"{place} · {self.code} · {self.text}"


class Ctx:
    """Карта и то, что о ней нужно нескольким проверкам сразу."""

    def __init__(self, model: mapdoc.Model):
        self.model = model
        self.change = model.docs.get("TOBE/change.md")
        self.has_tobe = any(doc.world == "TOBE" for doc in model.docs.values())
        self.gone = {link.to_path for link in mapdoc.gone(model)}
        self._symbols: dict[str, symbols.Symbol | None] = {}

    def generated(self, doc: mapdoc.Doc) -> bool:
        return bool(doc.type) and mapdoc.TYPE[doc.type].generated

    def docs(self, world: str = "") -> list[mapdoc.Doc]:
        """Документы, которые пишут руками: все или одного мира (у «как будет» — мир целиком)."""
        found = mapdoc.view(self.model, world) if world else self.model.docs
        return [doc for doc in found.values() if not self.generated(doc)]

    def superseded(self, doc: mapdoc.Doc) -> bool:
        """Документ «как есть», который изменение меняет или убирает: с кодом он уже не сверяется."""
        if doc.world != "ASIS":
            return False
        return f"TOBE/{doc.rel}" in self.model.docs or doc.rel in self.gone

    def has_code(self, service: str) -> bool:
        info = self.model.services.get(service)
        return isinstance(info, dict) and info.get("code", True) is not False

    def file(self, rel: str) -> Path | None:
        """Файл кода по пути от корня репо; None — файла нет или путь уходит из репо."""
        path = (self.model.repo / rel).resolve()
        if not path.is_relative_to(self.model.repo) or not path.is_file():
            return None
        return path

    def symbol(self, key: str) -> symbols.Symbol | None:
        """Имя в коде по записи «путь::имя»; None — файла или имени нет."""
        if key not in self._symbols:
            rel, _, name = key.partition("::")
            path = self.file(rel)
            self._symbols[key] = symbols.find(path, name) if path else None
        return self._symbols[key]


def _label(doc: mapdoc.Doc, part: mapdoc.Section | None) -> str:
    if part is None or part is doc.top:
        return ""
    return part.anchor or part.title


def _at(
    doc: mapdoc.Doc,
    part: mapdoc.Section | None,
    code: str,
    text: str,
    line: int = 0,
) -> Finding:
    where = part.line if part is not None else 0
    return Finding(f"md/{doc.path}", _label(doc, part), code, text, line or where)


def _part(doc: mapdoc.Doc, link: mapdoc.Link) -> mapdoc.Section | None:
    return doc.sections[link.sec] if link.sec >= 0 else None


def _name(doc: mapdoc.Doc, part: mapdoc.Section | None = None) -> str:
    """Документ и раздел словами: «срез «orders · Создание заказа», шаг «Принимает заказ»»."""
    base = f"{doc.type or 'документ'} «{doc.title}»"
    if part is None or part is doc.top:
        return base
    # у постоянного раздела вид совпадает с заголовком: «раздел «Как устроен»»
    kind = part.kind if part.kind and part.kind != part.title else "раздел"
    return f"{base}, {kind} «{part.title}»"


def _ref(link: mapdoc.Link) -> str:
    return f"ссылка «{link.text}» → `{link.raw}`"


def _key(ref: mapdoc.CodeRef) -> str:
    return f"{ref.path}::{ref.name}" if ref.name else ref.path


def count_phrases(text: str) -> int:
    """Сколько фраз в абзаце: фраза кончается точкой, «!», «?» или «…», за которыми пробел или конец
    строки; знаки внутри `кода` и внутри ссылки не считаются."""

    def hide(found: re.Match) -> str:
        return "x" * len(found.group(0))

    masked = mapdoc.LINK_RE.sub(hide, mapdoc.CODE_SPAN_RE.sub(hide, text))
    ends = list(PHRASE_END_RE.finditer(masked))
    tail = masked[ends[-1].end() :] if ends else masked
    return len(ends) + (1 if tail.strip() else 0)


# ─── 1. разбор ─────────────────────────────────────────────────────────────────────────────────────


def check_parse(ctx: Ctx) -> list[Finding]:
    out = []
    for error in ctx.model.errors:
        path, _, text = error.partition(" · ")
        doc = ctx.model.docs.get(path.removeprefix("md/"))
        if doc is not None and ctx.generated(doc):
            continue  # собранное сборщиком: его сверяет сборщик
        out.append(Finding(path, "", PARSE, text))
    return out


# ─── 2. ссылка ─────────────────────────────────────────────────────────────────────────────────────


def _leaving(doc: mapdoc.Doc, link: mapdoc.Link) -> bool:
    """Ссылка, которая называет уходящий документ: её сверяет проверка «как будет»."""
    if doc.type == "изменение":
        return link.section == "Уходят"
    return doc.type == "блок работ" and link.field == "Уходят"


def check_links(ctx: Ctx) -> list[Finding]:
    model = ctx.model
    out = []
    for doc in ctx.docs():
        for link in doc.links:
            if link.scope == mapdoc.OUTSIDE or _leaving(doc, link):
                continue
            part = _part(doc, link)
            if link.problem == "файла нет":
                where = " ни в md/TOBE, ни в md/ASIS" if doc.world == "TOBE" else ""
                text = (
                    f"{_ref(link)} — файла нет{where}: поправь путь (он от папки"
                    " своего файла) или убери ссылку"
                )
                out.append(_at(doc, part, LINK, text, link.line))
            elif link.problem == "якоря нет":
                text = (
                    f"{_ref(link)} — якоря #{link.to_anchor} в цели нет: поправь якорь"
                    f" или поставь `{{#{link.to_anchor}}}` заголовку нужного раздела"
                )
                out.append(_at(doc, part, LINK, text, link.line))
            elif link.scope == mapdoc.IN_MAP and not link.found:
                text = f"{_ref(link)} — это не документ карты: ссылка ведёт на файл md"
                out.append(_at(doc, part, LINK, text, link.line))
    if not ctx.has_tobe:
        return out
    # мир «как будет»: цель не должна уходить, а якорь — пропадать в новой версии цели
    will = mapdoc.view(model, "TOBE")
    for doc in ctx.docs("TOBE"):
        note = AFTER_CHANGE if doc.world == "ASIS" else ""
        for link in doc.links:
            if link.scope != mapdoc.IN_MAP or link.problem or link.to_world:
                continue
            if not link.found or _leaving(doc, link):
                continue
            part = _part(doc, link)
            aim = will.get(link.to_path)
            if aim is None:
                text = (
                    f"{_ref(link)} — документ уходит (change.md, «Уходят»): после"
                    f" переноса ссылка сломается, убери её{note}"
                )
                out.append(_at(doc, part, LINK, text, link.line))
            elif doc.world == "ASIS" and aim.world == "TOBE":
                if link.to_anchor and link.to_anchor not in aim.anchors():
                    text = (
                        f"{_ref(link)} — в новой версии цели md/{aim.path} якоря"
                        f" #{link.to_anchor} нет: верни якорь в новую версию или"
                        " поправь ссылку" + note
                    )
                    out.append(_at(doc, part, LINK, text, link.line))
    return out


# ─── 3. шаблон ─────────────────────────────────────────────────────────────────────────────────────


def _fields(
    doc: mapdoc.Doc,
    part: mapdoc.Section,
    allowed: tuple[str, ...],
    required: tuple[str, ...],
    where: str,
) -> list[Finding]:
    """Поля одной части документа против шаблона: чужие, пустые, двойные, недостающие, порядок."""
    spec = mapdoc.TYPE[doc.type]
    out = []
    names = [item.name for item in part.fields]
    for item in part.fields:
        if item.name not in allowed:
            relation = item.name in mapdoc.LINK_FIELDS
            what = "поле связи" if relation else "поле"
            text = (
                f"{what} «{item.name}:» здесь не пишется: {where} такого поля нет"
                f" (шаблон {spec.template})"
            )
            code = RELATION if relation else TEMPLATE
            out.append(_at(doc, part, code, text, item.line))
        elif not item.value and not item.items:
            text = f"поле «{item.name}:» пустое: допиши значение или убери поле"
            out.append(_at(doc, part, TEMPLATE, text, item.line))
    for name in dict.fromkeys(names):
        if names.count(name) > 1:
            text = f"поле «{name}:» стоит {names.count(name)} раза: оставь одно"
            out.append(_at(doc, part, TEMPLATE, text))
    for name in required:
        if name != "Код" and name not in names:  # «Код:» — проверка 8
            text = f"нет обязательного поля «{name}:» (шаблон {spec.template})"
            out.append(_at(doc, part, TEMPLATE, text))
    present = [name for name in dict.fromkeys(names) if name in allowed]
    wanted = [name for name in allowed if name in present]
    if present != wanted:
        text = (
            f"поля идут не в порядке шаблона: сейчас {', '.join(present)} —"
            f" по шаблону {', '.join(wanted)}"
        )
        out.append(_at(doc, part, TEMPLATE, text))
    return out


def _shape(rule: mapdoc.SectionSpec) -> str:
    return f"{'#' * rule.level} {rule.title or '<' + rule.kind + '>'}"


def _sections(doc: mapdoc.Doc) -> list[Finding]:
    """Разделы документа против шаблона: чужие, якоря, поля, таблицы, обязательные, порядок."""
    spec = mapdoc.TYPE[doc.type]
    rules = {rule.kind: rule for rule in spec.sections}
    top_level = [rule.kind for rule in spec.sections if rule.level == 2]
    out = []
    last = ""
    for part in doc.sections:
        rule = rules.get(part.kind) if part.kind else None
        if rule is None:
            shapes = ", ".join(_shape(item) for item in spec.sections)
            hint = f"в шаблоне — {shapes}" if shapes else "у этого типа разделов нет"
            text = (
                f"раздела «{part.title}» (уровень {part.level}) нет в шаблоне типа"
                f" «{spec.name}»: {hint} (шаблон {spec.template})"
            )
            out.append(_at(doc, part, TEMPLATE, text))
            continue
        if rule.anchor and not part.anchor:
            text = (
                f"у раздела «{part.title}» нет якоря: допиши `{{#…}}` в конец"
                " заголовка — на раздел ссылаются по якорю"
            )
            out.append(_at(doc, part, TEMPLATE, text))
        if part.anchor and not ANCHOR_RE.match(part.anchor):
            text = (
                f"якорь {{#{part.anchor}}}: в якоре только латиница строчными,"
                " цифры, дефис и подчёркивание"
            )
            out.append(_at(doc, part, TEMPLATE, text))
        where = f"у раздела «{rule.kind}» типа «{spec.name}»"
        out += _fields(doc, part, rule.fields, rule.required, where)
        if rule.table:
            out += _table(doc, part, rule)
        if rule.level == 2:
            if last and top_level.index(rule.kind) < top_level.index(last):
                text = (
                    f"раздел «{part.title}» стоит после «{rules[last].title or last}»,"
                    f" а по шаблону — раньше (шаблон {spec.template})"
                )
                out.append(_at(doc, part, TEMPLATE, text))
            else:
                last = rule.kind
    kinds = {part.kind for part in doc.sections}
    for rule in spec.sections:
        if rule.must and rule.kind not in kinds:
            text = f"нет обязательного раздела {_shape(rule)} (шаблон {spec.template})"
            out.append(_at(doc, None, TEMPLATE, text))
    return out


def _table(
    doc: mapdoc.Doc, part: mapdoc.Section, rule: mapdoc.SectionSpec
) -> list[Finding]:
    wanted = ", ".join(rule.table)
    if not part.tables:
        if rule.kind != "этап":
            return []
        text = f"у этапа нет таблицы стрелок с колонками: {wanted}"
        return [_at(doc, part, TEMPLATE, text)]
    table = part.tables[0]
    # каких колонок не хватает, говорит разбор; здесь — лишние и не в том порядке
    full = set(rule.table) <= set(table.columns) or rule.kind != "этап"
    if full and tuple(table.columns) != rule.table:
        text = f"колонки таблицы — {', '.join(table.columns)}; по шаблону — {wanted}"
        return [_at(doc, part, TEMPLATE, text, table.line)]
    return []


def _by_type(ctx: Ctx, doc: mapdoc.Doc) -> list[Finding]:
    """Условия, которые шаблон ставит словами: у потока, пакета, таблицы, колонки-момента, стрелок."""
    model = ctx.model
    out = []
    if doc.type == "метод" and doc.top.get("Вид") and not doc.top.get("События"):
        text = "у потока (поле «Вид:») обязательны «События:» — событие, когда, поля"
        out.append(_at(doc, None, TEMPLATE, text))
    if doc.type == "сервис":
        info = model.services.get(doc.service)
        package = isinstance(info, dict) and info.get("kind") == "package"
        if package and not any(p.kind == "Кто подключает" for p in doc.sections):
            text = (
                "у общего пакета обязателен раздел «## Кто подключает»: строка на"
                " каждый сервис, который подключает пакет"
            )
            out.append(_at(doc, None, TEMPLATE, text))
    if doc.type == "хранилище":
        units = model.settings.get("units")
        units = [str(unit) for unit in units] if isinstance(units, list) else []
        listed = doc.top.get("Единицы")
        for item in [listed.value, *listed.items] if listed else []:
            found = UNIT_RE.match(item.strip())
            if item and not found:
                text = f"строка «Единицы:» «{item}» — пиши «`колонка` — единица»"
                out.append(_at(doc, None, TEMPLATE, text, listed.line))
            elif found and units and found.group(2).strip() not in units:
                text = (
                    f"единица «{found.group(2).strip()}» у `{found.group(1)}` не из"
                    f" списка units настроек проекта: {', '.join(units)}"
                )
                out.append(_at(doc, None, TEMPLATE, text, listed.line))
        for part in doc.sections:
            have = [name for name in MOMENT_FIELDS if part.get(name)]
            if have and len(have) < len(MOMENT_FIELDS):
                lost = ", ".join(f"«{n}:»" for n in MOMENT_FIELDS if n not in have)
                text = f"у колонки-момента нужны все три поля — нет {lost}"
                out.append(_at(doc, part, TEMPLATE, text))
    if doc.type == "процесс" and doc.path in model.processes:
        seen: set[str] = set()
        for arrow in model.processes[doc.path].arrows:
            stage = doc.section(arrow.stage)
            if arrow.kind not in mapdoc.ARROW_KINDS:
                text = (
                    f"стрелка «{arrow.id}»: вид «{arrow.kind}» не из списка —"
                    f" {', '.join(mapdoc.ARROW_KINDS)}"
                )
                out.append(_at(doc, stage, TEMPLATE, text, arrow.line))
            if not arrow.id or arrow.id in seen:
                what = f"id «{arrow.id}» повторяется" if arrow.id else "нет id"
                text = f"у стрелки {what}: id стрелки постоянный и один на процесс"
                out.append(_at(doc, stage, TEMPLATE, text, arrow.line))
            seen.add(arrow.id)
    if doc.type == "объект" and doc.path in model.objects:
        out += _object(ctx, doc, model.objects[doc.path])
    return out


def _aim(
    ctx: Ctx, link: mapdoc.Link | None, kind: str
) -> tuple[bool, mapdoc.Doc | None]:
    """Ведёт ли ссылка объекта на документ типа kind: (годится, цель). Битую ссылку называет проверка ссылок —
    здесь она годится, чтобы не сказать дважды."""
    if link is None:
        return False, None
    if link.problem:
        return True, None
    aim = mapdoc.target(ctx.model, link) if link.scope == mapdoc.IN_MAP else None
    return aim is not None and aim.type == kind, aim


def _object(ctx: Ctx, doc: mapdoc.Doc, item: mapdoc.Obj) -> list[Finding]:
    """Объект по шаблону object.md: «Хранилище:» — хранилище своего сервиса или «нет»; у свойства — «Задаёт:»
    и «Значения:»; переход — по свойству с перечнем «…» и значениями из него; пять стандартных действий
    первыми и по порядку, итог — документ метода или «нет»; «Где видно» — документы экранов; «нет» — только
    в «Переходы» и «Где видно»; пометок требований в карте нет. Как пункт выглядит, сверил разбор."""
    out = []
    parts = {part.kind: part for part in doc.sections if part.kind}

    def say(where: str, text: str, line: int = 0) -> None:
        out.append(_at(doc, parts.get(where), TEMPLATE, text, line))

    storage = doc.top.get("Хранилище")
    if storage is not None and storage.value != mapdoc.NOTHING:
        fits, aim = _aim(ctx, item.storage, "хранилище")
        text = ""
        if item.storage is None:
            text = (
                f"«Хранилище:» — «{storage.value}»: нужна одна ссылка на документ"
                " хранилища `[<таблица>](../storage/<таблица>.md)` или слово «нет»"
            )
        elif not fits:
            what = _name(aim) if aim else f"`{item.storage.raw}`"
            text = (
                f"«Хранилище:» ведёт на {what}: нужна ссылка на документ хранилища"
                " — `../storage/<таблица>.md`"
            )
        elif aim is not None and aim.service != doc.service:
            text = (
                f"«Хранилище:» ведёт на хранилище сервиса {aim.service}, а объект лежит"
                f" у {doc.service}: объект живёт у сервиса, который хранит его данные —"
                f" перенеси документ в md/{doc.world}/{aim.service}/objects/"
            )
        if text:
            out.append(_at(doc, None, TEMPLATE, text, storage.line))
    for title in mapdoc.OBJECT_PARTS:
        part = parts.get(title)
        if part is None:
            continue  # нет раздела: сказала проверка разделов
        if title in item.none and title in ("Свойства", "Действия"):
            say(
                title,
                f"в разделе «{title}» слово «{mapdoc.NOTHING}» не пишется: у объекта"
                " есть хотя бы одно свойство и всегда пять действий",
            )
        elif not part.text:
            tail = (
                f" или одно слово «{mapdoc.NOTHING}»"
                if title in ("Переходы", "Где видно")
                else ""
            )
            say(title, f"раздел «{title}» пустой: допиши пункты{tail}")
    lists = (item.props, item.moves, item.actions, item.seen)
    for title, found in zip(mapdoc.OBJECT_PARTS, lists):
        for one in found:
            if one.mark:
                say(
                    title,
                    f"строка {one.line}: пометка ({one.mark}) в карте не пишется: вопросы"
                    " и предложения живут в требованиях задачи — реши пункт и убери"
                    " пометку",
                    one.line,
                )
    # свойства
    names = [prop.name for prop in item.props]
    for name in dict.fromkeys(names):
        if names.count(name) > 1:
            say(
                "Свойства",
                f"свойство `{name}` описано {names.count(name)} раза: оставь один пункт",
            )
    for prop in item.props:
        lost = [
            w for w, v in (("Задаёт", prop.sets), ("Значения", prop.values)) if not v
        ]
        if lost:
            say(
                "Свойства",
                f"у свойства `{prop.name}` нет {' и '.join(f'«{w}:»' for w in lost)}:"
                " пиши «- `имя` — что это. Задаёт: человек, система или провайдер."
                " Значения: …»",
                prop.line,
            )
    # переходы
    by_name = {prop.name: prop for prop in item.props}
    for move in item.moves:
        prop = by_name.get(move.prop)
        if prop is None:
            text = (
                f"переход по свойству `{move.prop}`, а в «Свойства» его нет: допиши"
                " свойство или поправь имя"
            )
        elif not prop.choices:
            text = (
                f"переход по свойству `{move.prop}`, а его значения — не перечень «…»:"
                " переход пишется только у свойства с перечнем"
            )
        else:
            lost = [v for v in (move.src, move.dst) if v not in prop.choices]
            if not lost:
                continue
            listed = " / ".join(f"«{c}»" for c in prop.choices)
            text = (
                f"переход `{move.prop}`: «{move.src}» → «{move.dst}» — значения"
                f" «{lost[0]}» нет в перечне свойства: {listed}"
            )
        say("Переходы", text, move.line)
    # действия
    verbs = [action.verb for action in item.actions]
    standard = ", ".join(mapdoc.ACTIONS)
    # строку действия не понял разбор — он о ней и сказал: набор действий не сверяется
    missing = [verb for verb in mapdoc.ACTIONS if verb not in verbs]
    first = verbs[: len(mapdoc.ACTIONS)]
    for verb in missing if "Действия" not in item.broken else ():
        say(
            "Действия",
            f"нет действия «{verb}»: у объекта всегда пять действий — {standard};"
            f" такого действия нет — итог «{mapdoc.NOTHING}»",
        )
    if not missing and first != list(mapdoc.ACTIONS):
        say(
            "Действия",
            f"действия идут не по шаблону: сейчас {', '.join(first)} — первыми пять"
            f" в порядке: {standard}, вложенные — после них",
        )
    for verb in dict.fromkeys(verbs):
        if verbs.count(verb) > 1:
            say(
                "Действия",
                f"действие «{verb}» стоит {verbs.count(verb)} раза: оставь одно",
            )
    for action in item.actions:
        if action.result == mapdoc.NOTHING:
            continue
        fits, aim = _aim(ctx, action.link, "метод")
        if fits:
            continue
        if aim is not None:
            what = f"ведёт на {_name(aim)}"
        elif action.link is not None:
            what = f"ведёт на `{action.link.raw}`"
        else:
            what = f"«{action.result}»"
        say(
            "Действия",
            f"действие «{action.verb}»: итог {what} — нужна ссылка на документ метода"
            f" `[<МЕТОД> <путь>](../methods/<имя>.md)` или слово «{mapdoc.NOTHING}»",
            action.line,
        )
    # где видно
    for seen in item.seen:
        fits, aim = _aim(ctx, seen.link, "экран")
        if not fits:
            what = _name(aim) if aim else f"`{seen.raw}`"
            say(
                "Где видно",
                f"«{seen.text}» ведёт на {what}: нужна ссылка на документ экрана —"
                " `../pages/<экран>.md`, у чужого сервиса"
                " `../../<сервис>/pages/<экран>.md`",
                seen.line,
            )
    return out


# Место для своего текста в скелете шаблона: «<путь>», «<кто может звать>».
BLANK_RE = re.compile(r"<[^<>\n]+>")
# Строка, похожая на поле: «Слово: …» или «Два слова: …» с заглавной буквы в начале строки.
FIELD_LIKE_RE = re.compile(r"^([А-ЯЁ][А-Яа-яЁё]*(?: [а-яё]+)?):(?: |$)")
KNOWN_FIELDS = sorted(
    {
        name
        for spec in mapdoc.TYPES
        for name in (*spec.fields, *(n for part in spec.sections for n in part.fields))
    }
)
_SKELETONS: dict[str, frozenset[str]] = {}


def skeleton_blanks(template: str) -> frozenset[str]:
    """Места «<…>» из скелета шаблона типа: ограда ``` раздела «## Скелет». Шаблона нет — пусто."""
    if template not in _SKELETONS:
        found: set[str] = set()
        try:
            text = (mapdoc.templates_dir() / template).read_text(encoding="utf-8")
        except OSError:
            text = ""
        body = text.partition("## Скелет")[2].split("```")
        if len(body) > 2:
            found = set(BLANK_RE.findall(body[1]))
        _SKELETONS[template] = frozenset(found)
    return _SKELETONS[template]


def _leftovers(ctx: Ctx, doc: mapdoc.Doc) -> list[Finding]:
    """То, что разбор молча принял бы за текст: места заготовки, оставшиеся незаполненными, и поле
    с опечаткой в имени."""
    try:
        text = (ctx.model.root / "md" / doc.path).read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []  # не читается: об этом сказал разбор
    places = skeleton_blanks(mapdoc.TYPE[doc.type].template)
    out, blanks, fence = [], [], False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        blanks += [(n, x) for x in BLANK_RE.findall(line) if x in places]
        like = FIELD_LIKE_RE.match(line)
        name = like.group(1) if like else ""
        near = difflib.get_close_matches(name, KNOWN_FIELDS, n=1, cutoff=0.8)
        if name and name not in KNOWN_FIELDS and near:
            say = (
                f"строка {n}: «{name}:» похоже на поле «{near[0]}:» с опечаткой — разбор примет"
                " строку за текст; поправь имя поля или начни фразу иначе"
            )
            out.append(_at(doc, None, TEMPLATE, say, n))
    if blanks:
        n, first = blanks[0]
        say = (
            f"незаполненных мест заготовки: {len(blanks)} — первое «{first}» в строке {n}:"
            " заполни или убери строку"
        )
        out.append(_at(doc, None, TEMPLATE, say, n))
    return out


def check_template(ctx: Ctx) -> list[Finding]:
    out = []
    for doc in ctx.docs():
        if not doc.type:
            continue  # путь не подходит ни под один тип: сказал разбор
        spec = mapdoc.TYPE[doc.type]
        if doc.service and doc.service not in ctx.model.services:
            text = (
                f"папки «{doc.service}» нет в реестре project/services.yaml: добавь"
                " запись сервиса или поправь путь документа"
            )
            out.append(_at(doc, None, TEMPLATE, text))
        see_other = doc.type == "проблема" and doc.top.get("Смотри")
        if spec.paragraph and not doc.paragraph and not see_other:
            text = (
                "нет первого абзаца: под заголовком — что это, одной-двумя фразами"
                f" (шаблон {spec.template})"
            )
            out.append(_at(doc, None, TEMPLATE, text))
        where = f"у типа «{spec.name}»"
        out += _fields(doc, doc.top, spec.fields, spec.required, where)
        out += _sections(doc)
        out += _by_type(ctx, doc)
        out += _leftovers(ctx, doc)
    return out


# ─── 4. потолок ────────────────────────────────────────────────────────────────────────────────────


def check_length(ctx: Ctx) -> list[Finding]:
    out = []
    for doc in ctx.docs():
        limit = LIMITS.get(doc.type)
        count = count_phrases(doc.paragraph) if limit else 0
        if limit and count > limit:
            text = (
                f"в первом абзаце фраз — {count}, у типа «{doc.type}» не больше"
                f" {limit}: оставь, что видно снаружи, подробности — в срезе"
            )
            out.append(_at(doc, None, LENGTH, text))
    return out


# ─── 5. связи ──────────────────────────────────────────────────────────────────────────────────────


def check_relations(ctx: Ctx, world: str) -> list[Finding]:
    out = []
    for doc in ctx.docs(world):
        own = [f.name for f in doc.top.fields if f.name in OWN_RELATIONS]
        if not own:
            continue
        fields = ", ".join(f"«{name}:»" for name in own)
        if doc.type in ("метод", "экран"):
            steps = mapdoc.handlers(ctx.model, doc.rel, world)
            if steps:
                text = (
                    f"у типа «{doc.type}» {fields} — только если его не обрабатывает"
                    " ни один шаг, а его обрабатывает"
                    f" {mapdoc.who(ctx.model, steps[0])}: что он читает, пишет и"
                    " зовёт, записано в шагах — поля убери"
                )
                out.append(_at(doc, None, RELATION, text))
        elif doc.type == "фоновая работа":
            if any(part.kind == "шаг" for part in doc.sections):
                text = (
                    f"у работы есть шаги, а {fields} — в верхней части: перенеси в шаги"
                )
                out.append(_at(doc, None, RELATION, text))
    return out


# ─── 6. шаги ───────────────────────────────────────────────────────────────────────────────────────


def _is_step(proc: mapdoc.Process, aim: mapdoc.Doc, anchor: str) -> bool:
    """Годится ли цель во «внутри» стрелки: шаг среза этого процесса, шаг фоновой работы или фоновая
    работа без шагов."""
    part = aim.section(anchor) if anchor else None
    step = part is not None and part.kind == "шаг"
    if aim.type == "срез":
        return aim.name == proc.key and step
    if aim.type == "фоновая работа":
        return step or (not anchor and not aim.sections)
    return False


def check_steps(ctx: Ctx, world: str) -> list[Finding]:
    model = ctx.model
    out = []
    for doc in ctx.docs(world):
        if doc.type != "срез":
            continue
        proc = mapdoc.process(model, doc.name, world)
        if proc is None:
            text = (
                f"у среза нет процесса: документа _processes/{doc.name}.md нет —"
                " имя файла среза — ключ его процесса"
            )
            out.append(_at(doc, None, STEP, text))
            continue
        members = {p.link.to_path.split("/")[0] for p in proc.participants if p.link}
        if doc.service not in members:
            text = (
                f"у сервиса {doc.service} есть срез, а в «Участники:» процесса"
                f" «{proc.title}» его нет: допиши участника в md/{proc.doc}"
            )
            out.append(_at(doc, None, STEP, text))
        inside = {(ln.to_path, ln.to_anchor) for a in proc.arrows for ln in a.inside}
        for part in doc.sections:
            if part.kind == "шаг" and part.anchor:
                if (doc.rel, part.anchor) not in inside:
                    text = (
                        f"шаг не стоит ни в одном «внутри» процесса «{proc.title}»:"
                        " поставь его в колонку «внутри» стрелки, которую он делает"
                        f" (md/{proc.doc})"
                    )
                    out.append(_at(doc, part, STEP, text))
    for proc in mapdoc.processes(model, world):
        doc = model.docs[proc.doc]
        for arrow in proc.arrows:
            stage = doc.section(arrow.stage)
            ends = ((arrow.sender, arrow.src), (arrow.receiver, arrow.dst))
            for name, index in ends:
                if name and index < 0:
                    text = (
                        f"стрелка «{arrow.id}»: участника «{name}» нет в «Участники:»"
                        " — допиши его туда или поправь имя в стрелке"
                    )
                    out.append(_at(doc, stage, STEP, text, arrow.line))
            for link in arrow.inside:
                aim = mapdoc.target(model, link, world)
                if link.problem or aim is None:
                    continue  # сказала проверка ссылок
                if link.to_anchor and link.to_anchor not in aim.anchors():
                    continue
                if not _is_step(proc, aim, link.to_anchor):
                    text = (
                        f"стрелка «{arrow.id}»: «внутри» ведёт на `{link.raw}` — это"
                        f" не шаг среза процесса «{proc.key}» и не шаг фоновой работы:"
                        f" нужна ссылка `../<сервис>/processes/{proc.key}.md#<шаг>`"
                    )
                    out.append(_at(doc, stage, STEP, text, arrow.line))
    return out


# ─── 7. вызов ──────────────────────────────────────────────────────────────────────────────────────


def check_calls(ctx: Ctx, world: str) -> list[Finding]:
    model = ctx.model
    out = []
    for doc in ctx.docs(world):
        for link in doc.links:
            if link.kind != "зовёт" or link.problem:
                continue
            aim = mapdoc.target(model, link, world)
            if aim is None:
                continue
            part = _part(doc, link)
            if aim.type == "связь":
                if not link.to_anchor:
                    text = (
                        f"«Зовёт:» ведёт на документ связи целиком (`{link.raw}`):"
                        " нужен раздел метода, который зовут, — допиши `#<якорь>`"
                    )
                    out.append(_at(doc, part, CALL, text, link.line))
            elif aim.type != "функция пакета":
                text = (
                    f"«Зовёт:» ведёт на {_name(aim)}: по сети зовут через раздел"
                    " документа связи — `../links/<кого>.md#<метод>`, функцию общего"
                    " пакета — ссылкой на её документ"
                )
                out.append(_at(doc, part, CALL, text, link.line))
        if doc.type != "связь":
            continue
        to_service = any(ln.sec < 0 and ln.field == "Кого" for ln in doc.links)
        for index, part in enumerate(doc.sections):
            if part.kind != "метод":
                continue
            method = part.get("Метод")
            if method is None:
                if to_service:
                    text = (
                        "у раздела нет поля «Метод:»: зовут сервис системы — нужна"
                        " ссылка на документ его метода"
                    )
                    out.append(_at(doc, part, CALL, text))
                continue
            if not to_service:
                text = (
                    "поле «Метод:» у связи с провайдером не пишется: документа"
                    " метода у провайдера нет"
                )
                out.append(_at(doc, part, CALL, text, method.line))
                continue
            links = [ln for ln in doc.links if ln.sec == index and ln.field == "Метод"]
            aims = [mapdoc.target(model, ln, world) for ln in links if not ln.problem]
            wrong = [aim for aim in aims if aim is not None and aim.type != "метод"]
            if len(links) != 1 or wrong:
                what = f"ведёт на {_name(wrong[0])}" if wrong else "без одной ссылки"
                text = (
                    f"«Метод:» {what}: нужна одна ссылка на документ метода —"
                    " `../../<сервис>/methods/<имя>.md`"
                )
                out.append(_at(doc, part, CALL, text, method.line))
    return out


# ─── 8. код ────────────────────────────────────────────────────────────────────────────────────────


def check_code_field(ctx: Ctx) -> list[Finding]:
    out = []
    for doc in ctx.docs():
        if not doc.type or doc.service not in ctx.model.services:
            continue
        spec = mapdoc.TYPE[doc.type]
        rules = {rule.kind: rule.required for rule in spec.sections}
        see_other = doc.type == "проблема" and doc.top.get("Смотри")
        parts = [(doc.top, spec.required)]
        parts += [(part, rules.get(part.kind, ())) for part in doc.sections]
        for part, required in parts:
            code = part.get("Код")
            if not ctx.has_code(doc.service):
                if code:
                    text = (
                        "у сервиса без кода в этом репо (code: false в реестре) поля"
                        " «Код:» нет: убери его, число подтверди живым источником или"
                        " решением с датой — в тексте"
                    )
                    out.append(_at(doc, part, CODE, text, code.line))
            elif see_other:
                if code:
                    text = (
                        "у проблемы с «Смотри:» поля «Код:» нет: оно в документе"
                        " того сервиса, в чьём коде причина"
                    )
                    out.append(_at(doc, part, CODE, text, code.line))
            elif "Код" in required and code is None:
                text = (
                    "нет обязательного поля «Код:»: последней строкой —"
                    f" `путь от корня репо::функция` (шаблон {spec.template})"
                )
                out.append(_at(doc, part, CODE, text))
    return out


# ─── 9. функция ────────────────────────────────────────────────────────────────────────────────────


def code_places(
    ctx: Ctx, checked: bool
) -> dict[str, list[tuple[mapdoc.Doc, mapdoc.Section]]]:
    """Ссылки «Код:» карты: запись «путь::имя» → где стоит. checked — только сверяемые с кодом
    документы: «как есть», которых изменение не меняет и не убирает."""
    out: dict[str, list[tuple[mapdoc.Doc, mapdoc.Section]]] = {}
    for doc in ctx.docs():
        if not ctx.has_code(doc.service):
            continue
        if checked and (doc.world != "ASIS" or ctx.superseded(doc)):
            continue
        for part in (doc.top, *doc.sections):
            for ref in part.code:
                out.setdefault(_key(ref), []).append((doc, part))
    return out


def check_symbols(ctx: Ctx) -> list[Finding]:
    out = []
    for key, places in code_places(ctx, checked=True).items():
        rel, _, name = key.partition("::")
        path = ctx.file(rel)
        if path is None:
            text = f"`{key}` — файла {rel} нет: поправь путь, он от корня репо"
        elif ctx.symbol(key) is None:
            close = symbols.similar(path, name)
            hint = f" (похожие: {', '.join(close)})" if close else ""
            text = (
                f"`{key}` — имени {name} нет в файле{hint}: поправь имя после «::»;"
                " вложенная функция и метод — через точку"
            )
        else:
            continue
        out += [_at(doc, part, SYMBOL, text) for doc, part in places]
    return out


# ─── 10. сумма ─────────────────────────────────────────────────────────────────────────────────────


def sums_path(model: mapdoc.Model) -> Path:
    return model.root / "md" / ".sums.json"


def load_sums(model: mapdoc.Model) -> tuple[dict[str, str] | None, str]:
    """Записанные суммы: (суммы, "") ; файла нет — (None, ""); файл не читается — (None, почему)."""
    path = sums_path(model)
    if not path.is_file():
        return None, ""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        sums = data["sums"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        return None, " ".join(str(error).split()) or type(error).__name__
    if not isinstance(sums, dict):
        return None, "в ключе sums ожидается словарь «путь::имя → сумма»"
    return {str(key): str(value) for key, value in sums.items()}, ""


def check_sums(ctx: Ctx) -> list[Finding]:
    places = code_places(ctx, checked=True)
    recorded, error = load_sums(ctx.model)
    if error:
        text = f"файл сумм не читается ({error}): запиши заново — check.py --accept"
        return [Finding("md/.sums.json", "", SUM, text)]
    found = {key: ctx.symbol(key) for key in places}
    live = {key: symbol for key, symbol in found.items() if symbol is not None}
    if recorded is None:
        if not live:
            return []
        text = (
            f"файла сумм нет, а ссылок «Код:» на код — {len(live)}: сверь документы"
            " с кодом и запиши суммы — check.py --accept"
        )
        return [Finding("md/.sums.json", "", SUM, text)]
    out = []
    for key, symbol in live.items():
        what = "изменилась" if "::" in key else "изменился файл"
        for doc, part in places[key]:
            if key not in recorded:
                text = (
                    f"сумма `{key}` не записана: сверь {_name(doc, part)} с кодом и"
                    f" прими — check.py --accept {key}"
                )
            elif recorded[key] != symbol.sum:
                text = (
                    f"сверить: {_name(doc, part)} — {what} `{key}`; сверил документ с"
                    f" кодом и поправил, что разошлось, — прими: check.py --accept {key}"
                )
            else:
                continue
            out.append(_at(doc, part, SUM, text))
    return out


def accept(model: mapdoc.Model, names: list[str]) -> tuple[int, list[str]]:
    """Записывает суммы в md/.sums.json: (код выхода, строки для печати). Без имён — суммы всех сверяемых
    документов; с именами — только этих записей «путь::имя»."""
    ctx = Ctx(model)
    old = load_sums(model)[0] or {}
    everything = code_places(ctx, checked=False)
    if names:
        new = dict(old)
        bad = []
        for name in names:
            key = name.replace("\\", "/")
            symbol = ctx.symbol(key) if key in everything else None
            if key not in everything:
                bad.append(f"{key} — на это не ведёт ни один «Код:» карты")
            elif symbol is None:
                bad.append(f"{key} — файла или имени нет в коде")
            else:
                new[key] = symbol.sum
        if bad:
            return 1, [f"check: {line}" for line in bad]
    else:
        checked = code_places(ctx, checked=True)
        new = {k: v for k, v in old.items() if k in everything and k not in checked}
        for key in checked:
            symbol = ctx.symbol(key)
            if symbol is not None:
                new[key] = symbol.sum
    data = {"about": SUMS_ABOUT, "sums": dict(sorted(new.items()))}
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    sums_path(model).write_text(text, encoding="utf-8", newline="\n")
    added = len(new.keys() - old.keys())
    changed = sum(1 for key in new.keys() & old.keys() if new[key] != old[key])
    removed = len(old.keys() - new.keys())
    line = (
        f"суммы записаны в md/.sums.json: всего {len(new)}, новых {added},"
        f" изменённых {changed}, убрано {removed}"
    )
    return 0, [line]


# ─── 11. полнота ───────────────────────────────────────────────────────────────────────────────────


def fact_lists(facts: dict) -> dict[str, list[dict]]:
    """Списки из фактов сервиса, по которым сверяется полнота: имя списка → записи всех частей."""
    out: dict[str, list[dict]] = {}
    parts = facts.get("parts")
    for part in parts if isinstance(parts, list) else []:
        section = facts.get(part)
        if not isinstance(section, dict):
            continue
        for name in FACT_LISTS:
            if isinstance(section.get(name), list):
                found = [item for item in section[name] if isinstance(item, dict)]
                out.setdefault(name, []).extend(found)
    return out


def _complete(
    ctx: Ctx,
    service: str,
    have: dict[str, str],
    docs: list[mapdoc.Doc],
    what: str,
    folder: str,
    skip: set[str],
) -> list[Finding]:
    """Объекты из фактов против документов одного типа: have — ключ объекта → где он в коде."""
    will = {doc.title for doc in ctx.docs("TOBE") if doc.service == service}
    described = {doc.title for doc in docs}
    out = []
    for key, where in have.items():
        if key in described or key in skip or key in will:
            continue
        place = f" ({where})" if where else ""
        text = (
            f"{what} {key} есть в коде{place}, а документа нет: напиши"
            f" md/ASIS/{service}/{folder}/<имя>.md по шаблону"
        )
        out.append(Finding(f"md/ASIS/{service}/{folder}", "", FACTS, text))
    for doc in docs:
        if doc.title not in have and not ctx.superseded(doc):
            text = (
                f"{what} {doc.title} описан, а в коде его нет (факты"
                f" md/ASIS/{service}/.facts.json): опечатка в заголовке, документ"
                " устарел или факты пора вынуть заново"
            )
            out.append(_at(doc, None, FACTS, text))
    return out


def _tables(
    ctx: Ctx, service: str, tables: list[dict], docs: list[mapdoc.Doc], names: dict
) -> list[Finding]:
    stored = [doc for doc in docs if doc.top.value("Вид") == "таблица"]
    have = {str(t.get("name", "")): str(t.get("ref", "")) for t in tables}
    out = _complete(ctx, service, have, stored, "таблица", "storage", set())
    skip = set(names.get("columns") or [])
    by_name = {str(table.get("name", "")): table for table in tables}
    for doc in stored:
        table = by_name.get(doc.title)
        if table is None or ctx.superseded(doc):
            continue
        columns = [c for c in table.get("columns") or [] if isinstance(c, dict)]
        known = {str(column.get("name", "")) for column in columns}
        for part in doc.sections:
            if part.kind == "колонка" and part.title not in known:
                text = (
                    f"колонки {part.title} нет в таблице {doc.title} (факты"
                    f" md/ASIS/{service}/.facts.json): опечатка в заголовке или"
                    " раздел устарел"
                )
                out.append(_at(doc, part, FACTS, text))
        listed = doc.top.get("Единицы")
        given = {
            found.group(1)
            for item in ([listed.value, *listed.items] if listed else [])
            if (found := UNIT_RE.match(item.strip()))
        }
        for column in columns:
            name = str(column.get("name", ""))
            kind = str(column.get("type") or "").split("(")[0].strip().lower()
            if kind in NUMERIC and name not in skip and name not in given:
                text = (
                    f"числовая колонка `{name}` без единицы: допиши строку"
                    f" «- `{name}` — <единица>» в «Единицы:»"
                )
                out.append(_at(doc, None, FACTS, text))
    return out


def _settings(
    ctx: Ctx, service: str, settings: list[dict], names: dict
) -> list[Finding]:
    have = {
        str(item.get("name", "")): str(item.get("ref", ""))
        for item in settings
        if str(item.get("kind") or "") in SETTING_KINDS
    }
    skip = set(names.get("settings") or [])
    rel = f"{service}/settings.md"
    doc = mapdoc.view(ctx.model).get(rel)
    will = mapdoc.view(ctx.model, "TOBE").get(rel)
    env = [part for part in doc.sections if part.kind == "настройка"] if doc else []
    later = {part.title for part in will.sections} if will else set()
    described = {part.title for part in env}
    out = []
    for key, where in have.items():
        if key in described or key in skip or key in later:
            continue
        place = f" ({where})" if where else ""
        text = (
            f"настройка {key} есть в коде{place}, а раздела нет: допиши"
            f" «### {key} {{#{key.lower()}}}» в «## Настройки»"
        )
        if doc is None:
            out.append(Finding(f"md/ASIS/{rel}", "", FACTS, text))
        else:
            out.append(_at(doc, None, FACTS, text))
    for part in env:
        if part.title not in have and not ctx.superseded(doc):
            text = (
                f"настройка {part.title} описана, а в коде её нет (факты"
                f" md/ASIS/{service}/.facts.json): опечатка в заголовке, раздел"
                " устарел или факты пора вынуть заново"
            )
            out.append(_at(doc, part, FACTS, text))
    return out


def check_facts(ctx: Ctx) -> list[Finding]:
    model = ctx.model
    names = model.settings.get("service_names")
    names = names if isinstance(names, dict) else {}
    out = []
    for service in model.services:
        path = model.root / "md" / "ASIS" / service / ".facts.json"
        where = f"md/ASIS/{service}/.facts.json"
        if not path.is_file():
            continue
        try:
            facts = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            text = f"факты не читаются ({' '.join(str(error).split())}): вынь заново"
            out.append(Finding(where, "", FACTS, text))
            continue
        lists = fact_lists(facts if isinstance(facts, dict) else {})
        docs = mapdoc.service_docs(model, service)
        if "methods" in lists:
            have = {
                f"{m.get('method', '')} {m.get('path', '')}": str(m.get("ref", ""))
                for m in lists["methods"]
            }
            skip = set(names.get("methods") or [])
            found = docs.get("метод", [])
            out += _complete(ctx, service, have, found, "метод", "methods", skip)
        if "tables" in lists:
            found = docs.get("хранилище", [])
            out += _tables(ctx, service, lists["tables"], found, names)
        if "settings" in lists:
            out += _settings(ctx, service, lists["settings"], names)
        if "exports" in lists:
            have = {
                str(x.get("name", "")): str(x.get("ref", "")) for x in lists["exports"]
            }
            found = docs.get("функция пакета", [])
            out += _complete(ctx, service, have, found, "функция", "exports", set())
        if "pages" in lists:
            have = {
                str(x.get("path", "")): str(x.get("ref", "")) for x in lists["pages"]
            }
            found = docs.get("экран", [])
            out += _complete(ctx, service, have, found, "экран", "pages", set())
    return out


# ─── 12. как-будет ─────────────────────────────────────────────────────────────────────────────────


def _same_bytes(model: mapdoc.Model, rel: str) -> bool:
    base = model.root / "md"
    try:
        return (base / "TOBE" / rel).read_bytes() == (base / "ASIS" / rel).read_bytes()
    except OSError:
        return False


def check_tobe(ctx: Ctx) -> list[Finding]:
    model = ctx.model
    if not ctx.has_tobe:
        return []
    out = []
    blocks = mapdoc.blocks(model)
    ids = {block.id for block in blocks}
    named = {link.to_path for link in mapdoc.gone(model)}
    in_blocks: dict[str, list[str]] = {}
    for block in blocks:
        doc = model.docs[block.doc]
        for link in block.docs:
            if link.problem or not link.found:
                continue  # сказала проверка ссылок
            if link.found.startswith("TOBE/"):
                in_blocks.setdefault(link.found, []).append(block.id)
            else:
                text = (
                    f"«Документы:» называет `{link.raw}`, а в md/TOBE такого документа"
                    " нет: блок делает правдой только документы «как будет» — возьми"
                    " документ в md/TOBE или убери из блока"
                )
                out.append(_at(doc, None, TOBE, text, link.line))
        for link in block.gone:
            if link.to_path not in named:
                text = (
                    f"«Уходят:» называет `{link.raw}`, а в change.md, раздел «Уходят»,"
                    " его нет: уходящий документ называется там"
                )
                out.append(_at(doc, None, TOBE, text, link.line))
        lost = [item for item in block.after if item not in ids]
        if lost:
            text = f"«После:» ведёт на {', '.join(lost)} — такого блока работ нет"
            out.append(_at(doc, None, TOBE, text))
        elif block.wave == 0:
            text = (
                "«После:» замыкается в круг: блок ждёт сам себя через"
                f" {', '.join(block.after)} — убери одну из зависимостей"
            )
            out.append(_at(doc, None, TOBE, text))
    for doc in ctx.docs():
        kind = mapdoc.tobe_kind(model, doc)
        if not kind:
            continue
        owners = list(dict.fromkeys(in_blocks.get(doc.path, [])))
        if not owners:
            text = (
                "документ не стоит ни в одном блоке работ: допиши его в «Документы:»"
                " блока, который делает его правдой"
            )
            out.append(_at(doc, None, TOBE, text))
        elif len(owners) > 1:
            text = (
                f"документ стоит в «Документы:» блоков {', '.join(owners)} — нужно"
                " ровно в одном: оставь в последнем из них"
            )
            out.append(_at(doc, None, TOBE, text))
        if kind == "меняет" and _same_bytes(model, doc.rel):
            text = (
                f"не меняется: документ побайтно равен md/ASIS/{doc.rel} — внеси"
                " правку или убери копию из md/TOBE"
            )
            out.append(_at(doc, None, TOBE, text))
    change = ctx.change
    if change is None:
        return out  # нет change.md: об этом говорит проверка «дом»
    for link in mapdoc.gone(model):
        part = _part(change, link)
        if link.to_world != "ASIS" or not link.found:
            text = (
                f"в «Уходят» назван `{link.raw}`, а в md/ASIS такого документа нет:"
                " уходит документ «как есть» — ссылка вида `../ASIS/<путь>`"
            )
            out.append(_at(change, part, TOBE, text, link.line))
        elif f"TOBE/{link.to_path}" in model.docs:
            text = (
                f"`{link.raw}` назван в «Уходят», а его новая версия лежит в"
                f" md/TOBE/{link.to_path}: документ либо уходит, либо меняется"
            )
            out.append(_at(change, part, TOBE, text, link.line))
    if change.top.get("Описание утверждено"):
        files, _ = mapdoc.change_requirements(model)
        for mark in mapdoc.requirement_marks(files, model.repo):
            text = (
                f"описание утверждено, а в требованиях {mark.file}:{mark.line}"
                f" стоит пометка ({mark.mark}): реши пункт с решающим и убери"
                " пометку"
            )
            out.append(_at(change, None, TOBE, text))
    return out


# ─── 13. дом ───────────────────────────────────────────────────────────────────────────────────────


def check_home(ctx: Ctx) -> list[Finding]:
    model = ctx.model
    will = mapdoc.view(model, "TOBE")
    out = []
    for doc in ctx.docs():
        if not doc.type:
            continue
        page = f"{doc.service}/service.md"
        if doc.world == "ASIS":
            if doc.service and f"ASIS/{page}" not in model.docs:
                text = (
                    "документ не стоит ни на одной странице: у сервиса нет"
                    f" md/ASIS/{page} — главного документа страницы сервиса"
                )
                out.append(_at(doc, None, HOME, text))
        elif ctx.change is None:
            text = (
                "документ не стоит ни на одной странице: нет md/TOBE/change.md —"
                " главного документа страницы изменения"
            )
            out.append(_at(doc, None, HOME, text))
        elif doc.service and page not in will:
            text = (
                "после переноса документ не встанет ни на одну страницу: нет ни"
                f" md/TOBE/{page}, ни md/ASIS/{page} — главного документа страницы"
                " сервиса"
            )
            out.append(_at(doc, None, HOME, text))
    return out


# ─── все проверки ──────────────────────────────────────────────────────────────────────────────────


def _both(ctx: Ctx, check: Callable[[Ctx, str], list[Finding]]) -> list[Finding]:
    """Проверка связей в двух мирах: «как есть» и, если идёт изменение, «как будет». Ошибка нетронутого
    документа «как есть», которой в мире «как есть» нет, помечается словами «после изменения»."""
    out = check(ctx, "ASIS")
    if not ctx.has_tobe:
        return out
    seen = set(out)
    for found in check(ctx, "TOBE"):
        if found.path.startswith("md/ASIS/"):
            if found in seen:
                continue
            found = replace(found, text=found.text + AFTER_CHANGE)
        out.append(found)
    return out


def _order(found: Finding) -> tuple:
    return [part.casefold() for part in found.path.split("/")], found.line, found.code


def run(model: mapdoc.Model) -> list[Finding]:
    """Все проверки карты: ошибки по порядку путей, без повторов."""
    ctx = Ctx(model)
    out = check_parse(ctx)
    out += check_links(ctx)
    out += check_template(ctx)
    out += check_length(ctx)
    out += _both(ctx, check_relations)
    out += _both(ctx, check_steps)
    out += _both(ctx, check_calls)
    out += check_code_field(ctx)
    out += check_symbols(ctx)
    out += check_sums(ctx)
    out += check_facts(ctx)
    out += check_tobe(ctx)
    out += check_home(ctx)
    return sorted(dict.fromkeys(out), key=_order)


# ─── предупреждения: слова ─────────────────────────────────────────────────────────────────────────


def _word_re(word: str) -> re.Pattern:
    """Образец слова из настроек: с начала слова и с любым окончанием, регистр не важен — «раннер» ловит
    «раннера». Слово заглавными буквами (API) — целиком и с учётом регистра: иначе «CLI» ловило бы client_id."""
    if word.isupper():
        return re.compile(rf"{WORD_START}{re.escape(word)}(?!\w)")
    return re.compile(rf"{WORD_START}{re.escape(word)}\w*", re.IGNORECASE)


def word_rules(settings: dict) -> tuple[list, list]:
    """Правила слов из настроек проекта: (words — образец и замена; qualifiers — образец, уточнения как
    написаны и их образцы). Ключа нет или он записан не словарём — правил нет."""
    words = settings.get("words")
    quals = settings.get("qualifiers")
    banned = []
    for word, change in (words if isinstance(words, dict) else {}).items():
        if str(word).strip():
            banned.append((_word_re(str(word).strip()), str(change or "").strip()))
    vague = []
    for word, hints in (quals if isinstance(quals, dict) else {}).items():
        hints = hints if isinstance(hints, list) else [hints]
        names = [str(hint).strip() for hint in hints if str(hint or "").strip()]
        if str(word).strip() and names:
            found = [
                re.compile(rf"(?<!\w){re.escape(n)}", re.IGNORECASE) for n in names
            ]
            vague.append((_word_re(str(word).strip()), names, found))
    return banned, vague


def _phrases(masked: str) -> list[tuple[int, int]]:
    """Границы фраз строки: фраза кончается точкой, «!», «?» или «…», за которыми пробел или конец строки."""
    out, start = [], 0
    for end in PHRASE_END_RE.finditer(masked):
        out.append((start, end.end()))
        start = end.end()
    if masked[start:].strip():
        out.append((start, len(masked)))
    return out


def _doc_words(doc: mapdoc.Doc, text: str, banned: list, vague: list) -> list[Finding]:
    """Предупреждения одного документа по его тексту."""

    def hide(found: re.Match) -> str:
        return mapdoc.FILL * len(found.group(0))

    out = []
    fence = False
    lines = (
        text.lstrip(mapdoc.BOM).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    )
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            fence = not fence
            continue
        if fence or not stripped:
            continue
        if stripped.startswith("<!--") and stripped.endswith("-->"):
            continue
        masked = mapdoc.LINK_RE.sub(hide, mapdoc.CODE_SPAN_RE.sub(hide, line))
        masked = ANCHOR_MARK_RE.sub(hide, masked)
        part = None
        for section in doc.sections:
            if 0 < section.line <= number:
                part = section
        for pattern, change in banned:
            for hit in pattern.finditer(masked):
                advice = f"замени: {change}" if change else "замени простым словом"
                note = f"«{hit.group(0)}» — {advice}"
                out.append(_at(doc, part, WORD, note, number))
        for pattern, names, found in vague:
            for start, end in _phrases(masked):
                hit = pattern.search(masked, start, end)
                if hit and not any(one.search(line[start:end]) for one in found):
                    note = (
                        f"«{hit.group(0)}» — уточни в той же фразе: {', '.join(names)}"
                    )
                    out.append(_at(doc, part, WORD, note, number))
    return out


def warnings(model: mapdoc.Model) -> list[Finding]:
    """Предупреждения карты — слова из настроек проекта, которые стоит заменить (words) или уточнить
    (qualifiers): по порядку путей, без повторов. Ключей в настройках нет — пусто."""
    banned, vague = word_rules(model.settings)
    if not banned and not vague:
        return []
    out = []
    for doc in Ctx(model).docs():
        try:
            text = (model.root / "md" / doc.path).read_bytes().decode("utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue  # не читается: об этом сказал разбор
        out += _doc_words(doc, text, banned, vague)
    return sorted(dict.fromkeys(out), key=_order)


# ─── индекс git ────────────────────────────────────────────────────────────────────────────────────


def staged_files(root: Path) -> list[str] | None:
    """Файлы под корнем карты, изменённые в индексе git: пути от корня карты. None — git не ответил."""
    command = ["git", "-C", str(root), "-c", "core.quotepath=false", "diff"]
    command += ["--cached", "--name-only", "--relative", "-z"]
    try:
        done = subprocess.run(command, capture_output=True, check=False)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    names = done.stdout.decode("utf-8", errors="replace").split("\0")
    return [name for name in names if name]


def named_docs(model: mapdoc.Model, specs: list[str]) -> tuple[list[str], list[str]]:
    """Документы, названные в --doc: (пути от корня карты — «md/ASIS/…», названное, чего в карте нет)."""
    files: list[str] = []
    lost: list[str] = []
    for spec in specs:
        doc, _ = mapdoc.find_doc(model, spec)
        if doc is None:
            lost.append(spec)
        else:
            files.append(f"md/{doc.path}")
    return files, lost


def touched(model: mapdoc.Model, files: list[str]) -> set[str]:
    """Что показывать с --staged и --doc: сами названные файлы и документы, которые ссылаются на названные
    документы (в любом мире: правка «как будет» задевает и тех, кто ссылается на «как есть»)."""
    out = set(files)
    changed = [
        name for name in files if name.startswith("md/") and name.endswith(".md")
    ]
    rels = {name.split("/", 2)[2] for name in changed if name.count("/") >= 2}
    for doc in model.docs.values():
        aims = {ln.to_path for ln in doc.links if ln.scope == mapdoc.IN_MAP}
        if aims & rels:
            out.add(f"md/{doc.path}")
    return out


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="check.py",
        description="Проверка карты: шаблоны, ссылки, связи, код и «как будет»."
        " Подробности — в шапке файла.",
    )
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--staged",
        action="store_true",
        help="только документы, изменённые в индексе git, и те, кто на них ссылается",
    )
    mode.add_argument(
        "--doc",
        nargs="+",
        metavar="MD",
        help="только названные документы и те, кто на них ссылается",
    )
    mode.add_argument(
        "--accept",
        nargs="*",
        metavar="ПУТЬ::ИМЯ",
        help="записать контрольные суммы кода в md/.sums.json: без имён — все",
    )
    args = parser.parse_args(argv)
    try:
        model = mapdoc.load(args.root or mapdoc.default_root())
    except mapdoc.MapError as error:
        print(f"check: {error}", file=sys.stderr)
        return 2
    if args.accept is not None:
        code, lines = accept(model, args.accept)
        for line in lines:
            print(line, file=sys.stderr if code else sys.stdout)
        return code
    named: list[str] = []
    if args.doc:
        named, lost = named_docs(model, args.doc)
        if lost:
            print(
                f"check: документа нет в карте: {', '.join(lost)} — документы карты"
                " лежат в md/ASIS и md/TOBE",
                file=sys.stderr,
            )
            return 2
    found = run(model)
    notes = warnings(model)
    if named:
        shown = touched(model, named)
        found = [item for item in found if item.path in shown]
        notes = [item for item in notes if item.path in named]
    if args.staged:
        files = staged_files(model.root)
        if files is None:
            print(
                f"check: git не ответил на вопрос об индексе в {model.root}",
                file=sys.stderr,
            )
            return 2
        shown = touched(model, files)
        found = [item for item in found if item.path in shown]
        notes = [item for item in notes if item.path in files]
    for item in found:
        print(item)
    print(f"ошибок: {len(found)}")
    # предупреждения — после ошибок; код выхода не меняют
    for item in notes:
        print(item)
    if notes:
        print(f"предупреждений: {len(notes)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
