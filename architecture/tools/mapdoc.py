"""Модель документов карты: читает md карты (один объект — один файл) и строит связи между ними.

Зачем. Сборщик страниц, проверка и команды («кто ссылается») должны видеть документы карты одинаково, поэтому разбор
md — только здесь, своего разбора у них нет. Модель знает: тип документа по его пути, заголовок, первый абзац, поля,
разделы с якорями, таблицы, каждую ссылку md и каждую ссылку на код из поля «Код:». Из этого она собирает то, чего
в документах нарочно нет: кто ссылается на документ или раздел, кто пишет и кто читает хранилище, какие шаги
обрабатывают метод и кто его зовёт, в каких процессах участвует документ, участников и стрелки процесса с номерами,
у объекта — свойства, переходы, действия с методами и экраны, а в процессах он участвует через методы своих действий;
для «как будет» — новые, изменённые и уходящие документы, блоки работ и их волны.

Кто зовёт. Сборщик страниц, проверка и команды — как библиотеку: load(<корень карты>) и функции запросов (view, refs,
users, handlers, callers, process, doc_processes, objects, object_methods, service_docs, code_refs, tobe_kind, gone,
blocks); пункты объекта по одному — parse_prop, parse_move, parse_action, parse_seen. Правила типов —
таблица TYPES: проверка сверяет по ней документы. Здесь же то, что у всех инструментов должно быть одним:
templates_dir и standard_path — где лежат шаблоны типов и стандарт письма; requirement_files, change_requirements
и requirement_marks — из каких файлов состоят требования изменения и какие их строки ждут решающего: пометки
(открыто) и (не согласовано). Отладочный вызов — из корня репо:

  python architecture/tools/mapdoc.py --root <корень карты> --list
      документы по мирам и типам с числом и ошибки разбора
  python architecture/tools/mapdoc.py --root <корень карты> --dump md/ASIS/orders/methods/orders-create.md
      разобранный документ в JSON: поля, разделы, таблицы, ссылки; у процесса — участники, этапы, стрелки;
      у объекта — свойства, переходы, действия, где видно
  python architecture/tools/mapdoc.py --root <корень карты> --refs md/ASIS/orders/storage/orders.md#status
      кто ссылается на документ или раздел и как: вид связи, откуда, в каком поле; у раздела — ещё ссылки
      на документ целиком; у метода — кто зовёт его через связи; в каких процессах участвует

Путь md в командах — от корня карты (md/ASIS/…), от папки md (ASIS/…, TOBE/…) или внутри мира (orders/…, тогда
это «как есть»). Без --root берётся карта репо: ближайшая папка над этим файлом, в которой есть project/settings.yaml.

Что читает. <корень карты>/project/services.yaml и settings.yaml; все *.md под <корень карты>/md/ASIS и md/TOBE;
у ссылки на файл вне md карты — есть ли файл в репо (корень репо — папка над корнем карты); requirement_marks —
файлы требований, которые ему назвали. Ничего не пишет.

Чего не делает. Не читает код и не сверяет «Код:» с ним, не сверяет документы с шаблонами (для этого здесь TYPES),
не собирает страницы. Битый документ загрузку не роняет: ошибки разбора копятся в Model.errors строками
«путь · что не так». Сверка ссылок md с целями — не ошибки разбора: итог стоит у каждой ссылки (Link.problem).

Коды выхода отладочного вызова: 0 — выполнено; 1 — документа или якоря нет в карте, у --list — есть ошибки разбора;
2 — в корне карты нет папки md/ или неверные аргументы.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

WORLDS = ("ASIS", "TOBE")  # «как есть» и «как будет»: папки под md/

# Где лежит цель ссылки md (Link.scope).
IN_MAP = "карта"  # документ карты: md/ASIS/… или md/TOBE/…
IN_REPO = "репо"  # файл репо вне md карты: требования, настройки
OUTSIDE = "внешняя"  # адрес в сети

# Вид связи — по полю, в котором стоит ссылка. В любом другом поле, в тексте и в таблице ссылка — указатель.
POINTER = "указатель"
LINK_FIELDS = {
    "Обрабатывает": "обрабатывает",
    "Зовёт": "зовёт",
    "Пишет": "пишет",
    "Читает": "читает",
    "Проблемы": "проблемы",
}

# Колонки таблиц и закрытый список видов стрелки — из шаблонов процесса и сервиса.
ARROW_COLUMNS = ("id", "кто → кому", "что", "как", "вид", "внутри")
ARROW_KINDS = (
    "человек",
    "запрос",
    "переход браузера",
    "внешний провайдер",
    "Redis",
    "файл",
    "база",
    "память браузера",
    "внутри сервиса",
)
PROXY_COLUMNS = ("префикс", "куда", "путь срезается", "WebSocket", "используется")


# ─── таблица типов ─────────────────────────────────────────────────────────────────────────────────
# Одно место, где записано, какие бывают документы: путь, поля, разделы. Совпадает с шаблонами templates/*.md —
# это сверяет тест. «Обязательное» — то, что в шаблоне выделено жирным. Условия, которые шаблон ставит словами,
# остаются проверке: «Код:» не пишется у сервиса без кода (code: false в реестре) и у проблемы с полем «Смотри:»;
# «События:» обязательны у потока; «Единицы:» — у таблицы с числовыми колонками; «Кто подключает» — у общего пакета;
# у объекта — пять действий по порядку, итог и «Хранилище:» — ссылка или «нет», переход — по значениям из перечня.


@dataclass(frozen=True)
class SectionSpec:
    """Правило раздела в шаблоне типа."""

    # как назвать раздел: «шаг», «колонка», «этап»; у постоянного раздела — его заголовок
    kind: str
    # заголовок постоянного раздела; "" — у каждого раздела заголовок свой
    title: str = ""
    # после title идёт «: <своё>» — «Другие настройки: <откуда>»
    suffix: bool = False
    # уровень заголовка: ## — 2, ### — 3
    level: int = 2
    # kind раздела-родителя (у раздела уровня 3); "" — раздел стоит прямо в документе
    under: str = ""
    # True — якорь {#…} обязателен; False — якоря у раздела нет
    anchor: bool = False
    # разрешённые поля в порядке шаблона и обязательные из них
    fields: tuple[str, ...] = ()
    required: tuple[str, ...] = ()
    # раздел обязателен: хотя бы один
    must: bool = False
    # колонки таблицы раздела; () — таблицы в шаблоне нет
    table: tuple[str, ...] = ()


@dataclass(frozen=True)
class TypeSpec:
    """Правило типа документа."""

    # тип, как в templates/README.md, и файл его шаблона в templates/
    name: str
    template: str
    # шаблон пути от md/<мир>/: <сервис> и <пакет> — папка сервиса, остальные <…> — имя файла
    path: str
    # в каких мирах бывает
    worlds: tuple[str, ...] = WORLDS
    # первый абзац обязателен
    paragraph: bool = True
    # разрешённые поля верхней части в порядке шаблона и обязательные из них
    fields: tuple[str, ...] = ()
    required: tuple[str, ...] = ()
    sections: tuple[SectionSpec, ...] = ()
    # собирает сборщик страниц: руками не пишется, его ссылки в связи не идут
    generated: bool = False


def _names(text: str) -> tuple[str, ...]:
    """«Группа, Доступ, Код» → («Группа», «Доступ», «Код»): список полей в таблице типов — одной строкой."""
    return tuple(text.split(", "))


_LINK = "Адрес, Вход, Ожидание, При отказе, Не доходит, Проблемы, Код"
_LIMIT = _names("Сколько, Где действует, Где хранится, При превышении, Код")
_STEP = "Читает, Пишет, Зовёт, Проблемы, Код"

TYPES: tuple[TypeSpec, ...] = (
    TypeSpec("система", "system.md", "index.md", paragraph=False, generated=True),
    TypeSpec(
        "оглавление",
        "system.md",
        "<сервис>/index.md",
        paragraph=False,
        generated=True,
    ),
    TypeSpec(
        "сервис",
        "service.md",
        "<сервис>/service.md",
        sections=(
            SectionSpec("Как устроен", "Как устроен", fields=("Код",)),
            SectionSpec("Кто подключает", "Кто подключает", fields=("Код",)),
            SectionSpec(
                "Куда уходят запросы",
                "Куда уходят запросы",
                fields=("Код",),
                table=PROXY_COLUMNS,
            ),
            SectionSpec("Тесты", "Тесты"),
        ),
    ),
    TypeSpec(
        "объект",
        "object.md",
        "<сервис>/objects/<ресурс>.md",
        fields=("Хранилище",),
        required=("Хранилище",),
        sections=(
            SectionSpec("Свойства", "Свойства", must=True),
            SectionSpec("Переходы", "Переходы", must=True),
            SectionSpec("Действия", "Действия", must=True),
            SectionSpec("Где видно", "Где видно", must=True),
        ),
    ),
    TypeSpec(
        "связь",
        "link.md",
        "<сервис>/links/<кого>.md",
        fields=_names("Кого, Подпись, " + _LINK),
        required=_names("Кого, Подпись, Вход, Ожидание, При отказе, Код"),
        sections=(
            # раздел повторяет поле верхней части, только когда у метода оно другое
            SectionSpec(
                "метод",
                anchor=True,
                fields=_names("Метод, Подпись, " + _LINK),
                must=True,
            ),
        ),
    ),
    TypeSpec(
        "метод",
        "method.md",
        "<сервис>/methods/<имя>.md",
        fields=_names(
            "Группа, Вид, Ответы, Ошибки, Доступ, События, Поля, Вручную, " + _STEP
        ),
        required=_names("Группа, Доступ, Код"),
    ),
    TypeSpec(
        "функция пакета",
        "export.md",
        "<пакет>/exports/<имя>.md",
        fields=_names("Аргументы, Ошибки, " + _STEP),
        required=("Код",),
    ),
    TypeSpec(
        "экран",
        "page.md",
        "<сервис>/pages/<имя>.md",
        fields=_names(
            "Кому виден, Видит, Может, Состояния, Читает, Зовёт, Проблемы, Код"
        ),
        required=_names("Кому виден, Видит, Может, Код"),
    ),
    TypeSpec(
        "хранилище",
        "storage.md",
        "<сервис>/storage/<имя>.md",
        fields=_names(
            "Вид, Единицы, Формат, Сколько, Путь у сервиса, Тип, Живёт, Где, Код"
        ),
        required=_names("Вид, Код"),
        sections=(
            SectionSpec(
                "колонка",
                anchor=True,
                fields=_names("Хранится, Означает, Пример, Код"),
            ),
        ),
    ),
    TypeSpec(
        "фоновая работа",
        "job.md",
        "<сервис>/jobs/<имя>.md",
        fields=_names("Когда, " + _STEP),
        required=_names("Когда, Код"),
        sections=(
            SectionSpec("шаг", anchor=True, fields=_names("Читает, Пишет, Зовёт, Код")),
        ),
    ),
    TypeSpec(
        "настройки",
        "settings.md",
        "<сервис>/settings.md",
        paragraph=False,
        sections=(
            SectionSpec("Настройки", "Настройки"),
            SectionSpec("настройка", level=3, under="Настройки", anchor=True),
            SectionSpec(
                "Другие настройки", "Другие настройки", suffix=True, anchor=True
            ),
            SectionSpec(
                "другая настройка",
                level=3,
                under="Другие настройки",
                anchor=True,
                fields=_names("Значение, Код"),
            ),
            SectionSpec("Зашито в коде", "Зашито в коде"),
            SectionSpec(
                "число из кода",
                level=3,
                under="Зашито в коде",
                anchor=True,
                fields=_names("Значение, Код"),
                required=_names("Значение, Код"),
            ),
            SectionSpec("Ограничители", "Ограничители"),
            SectionSpec(
                "ограничитель",
                level=3,
                under="Ограничители",
                anchor=True,
                fields=_LIMIT,
                required=_LIMIT,
            ),
        ),
    ),
    TypeSpec(
        "проблема",
        "problem.md",
        "<сервис>/problems/<имя>.md",
        fields=_names("Важность, Проверено, Смотри, Код"),
        required=_names("Важность, Проверено, Код"),
    ),
    TypeSpec(
        "процесс",
        "process.md",
        "_processes/<процесс>.md",
        fields=_names(
            "Кто запускает, Чем кончается, Работает ли сейчас, Не происходит, Участники, Группа"
        ),
        required=_names("Кто запускает, Чем кончается, Работает ли сейчас, Участники"),
        sections=(
            SectionSpec("этап", anchor=True, must=True, table=ARROW_COLUMNS),
            SectionSpec("Связанные процессы", "Связанные процессы"),
        ),
    ),
    TypeSpec(
        "срез",
        "slice.md",
        "<сервис>/processes/<процесс>.md",
        sections=(
            SectionSpec(
                "шаг",
                anchor=True,
                fields=_names("Обрабатывает, " + _STEP),
                required=("Код",),
                must=True,
            ),
        ),
    ),
    TypeSpec(
        "изменение",
        "change.md",
        "change.md",
        worlds=("TOBE",),
        fields=_names("Ветка, Требования, Размер, Описание утверждено, Ревью"),
        required=_names("Ветка, Требования"),
        sections=(
            SectionSpec("Решения", "Решения", must=True),
            SectionSpec("Уходят", "Уходят"),
            SectionSpec("Не задеты", "Не задеты"),
            SectionSpec("Последствия", "Последствия"),
        ),
    ),
    TypeSpec(
        "блок работ",
        "block.md",
        "blocks/<bN>.md",
        worlds=("TOBE",),
        # «Документы:» нет у блока, который документов не меняет: проверка вживую, исправления по ревью
        fields=_names("Где, После, Документы, Уходят"),
        required=("Где",),
        sections=(
            SectionSpec("Что в коде", "Что в коде", must=True),
            SectionSpec("Тесты", "Тесты", must=True),
            # «Сделано:» — последняя строка документа: стоит в его последнем разделе
            SectionSpec(
                "Готово, когда", "Готово, когда", fields=("Сделано",), must=True
            ),
        ),
    ),
)
TYPE = {spec.name: spec for spec in TYPES}
# Имена полей всех типов: строка «<Имя>: …» — поле, только если имя отсюда; остальное — текст.
FIELD_NAMES = frozenset(
    name
    for spec in TYPES
    for names in (spec.fields, *(rule.fields for rule in spec.sections))
    for name in names
)


def doc_type(world: str, rel: str) -> tuple[str, str, str]:
    """Тип документа по пути в мире: (тип, сервис, имя файла без .md). Тип "" — путь не подходит ни под один
    шаблон. Сервис — папка сервиса или пакета; у процесса, изменения, блока и страницы системы — ""."""
    parts = rel.split("/")
    name = parts[-1].removesuffix(".md")
    for spec in TYPES:
        pattern = spec.path.split("/")
        if world not in spec.worlds or len(pattern) != len(parts):
            continue
        service = ""
        for want, got in zip(pattern, parts):
            if want in ("<сервис>", "<пакет>"):
                if got.startswith("_"):
                    break
                service = got
            elif want.startswith("<"):
                if not got.endswith(".md"):
                    break
            elif want != got:
                break
        else:
            return spec.name, service, name
    return "", "", name


def section_spec(
    type_name: str, title: str, level: int = 2, parent: str = ""
) -> SectionSpec | None:
    """Правило раздела по типу документа, заголовку, уровню и kind раздела-родителя; None — такого раздела
    в шаблоне типа нет. Постоянный заголовок важнее «своего»: «Связанные процессы» у процесса — не этап."""
    spec = TYPE.get(type_name)
    own = None
    for rule in spec.sections if spec else ():
        if rule.level != level or rule.under != parent:
            continue
        if not rule.title:
            own = own or rule
        elif title == rule.title:
            return rule
        elif rule.suffix and title.startswith(rule.title + ": "):
            return rule
    return own


def templates_dir() -> Path:
    """Папка шаблонов типов документов: templates/ рядом с папкой инструментов (architecture/templates/);
    такой папки нет — templates/ внутри папки инструментов. Все, кто читает шаблоны, берут папку отсюда."""
    tools = Path(__file__).resolve().parent
    beside = tools.parent / "templates"
    return beside if beside.is_dir() else tools / "templates"


def standard_path() -> Path:
    """Стандарт письма документов карты: STANDARD.md рядом с папкой инструментов (architecture/STANDARD.md);
    такого файла нет — STANDARD.md внутри папки инструментов."""
    tools = Path(__file__).resolve().parent
    beside = tools.parent / "STANDARD.md"
    return beside if beside.is_file() else tools / "STANDARD.md"


# ─── документ ──────────────────────────────────────────────────────────────────────────────────────


@dataclass
class Link:
    """Ссылка md: где стоит и куда ведёт."""

    # документ, в котором стоит: путь от md/ — «ASIS/orders/processes/order-create.md»
    doc: str
    # номер раздела в Doc.sections; -1 — верхняя часть документа
    sec: int
    # якорь и заголовок этого раздела; "" — якоря нет или это верхняя часть
    anchor: str
    section: str
    # «поле» | «текст» | «таблица»
    place: str
    # имя поля или колонки таблицы; у текста — ""
    field: str
    # в таблице — первая ячейка строки (у стрелки процесса — её id); иначе ""
    row: str
    # вид связи: обрабатывает | зовёт | пишет | читает | проблемы | указатель
    kind: str
    # текст ссылки и цель, как она написана: «../storage/orders.md#status»
    text: str
    raw: str
    # где цель: IN_MAP | IN_REPO | OUTSIDE
    scope: str
    # у IN_MAP: мир, если путь уходит в чужой мир (../ASIS/…); "" — мир самого документа
    to_world: str
    # IN_MAP — путь в мире: «orders/storage/orders.md»; IN_REPO — от корня репо; OUTSIDE — адрес
    to_path: str
    # якорь цели; "" — документ целиком
    to_anchor: str
    # строка в документе
    line: int
    # ставит load — найденный документ, путь от md/; "" — не найден или цель не документ карты
    found: str = ""
    # ставит load — "": цель на месте; иначе «файла нет» или «якоря нет»
    problem: str = ""


@dataclass
class CodeRef:
    """Ссылка на код из поля «Код:»."""

    path: str  # путь файла от корня репо
    name: str  # после «::»: функция, Класс.метод, постоянная; "" — файл целиком
    line: int  # строка поля в документе


@dataclass
class Field:
    name: str
    value: str  # значение в строке поля; у поля-списка — ""
    items: list[str]  # пункты списка под полем с пустым значением, без «- »
    line: int


@dataclass
class Table:
    columns: list[str]
    rows: list[dict[str, str]]  # строка: колонка → ячейка, как написана
    lines: list[int]  # номера строк документа — по одной на строку таблицы
    line: int  # строка шапки


@dataclass
class Section:
    """Раздел документа. Верхняя часть документа (до первого раздела) — тоже Section, уровня 1."""

    level: int = 1
    title: str = ""  # заголовок без якоря
    anchor: str = ""  # якорь {#…}; "" — якоря нет
    line: int = 0  # строка заголовка
    # вид раздела по таблице типов: «шаг», «колонка», «этап»…; "" — в шаблоне типа такого раздела нет
    kind: str = ""
    # номер раздела-родителя в Doc.sections (у раздела уровня 3); -1 — нет
    parent: int = -1
    fields: list[Field] = field(default_factory=list)
    # строки текста — абзацы и пункты списков вне полей — и номера этих строк в документе
    text: list[str] = field(default_factory=list)
    text_at: list[int] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    # из поля «Код:»: ссылки на код и живые источники, как написаны
    code: list[CodeRef] = field(default_factory=list)
    live: list[str] = field(default_factory=list)

    def get(self, name: str) -> Field | None:
        """Первое поле с этим именем; None — поля нет."""
        return next((f for f in self.fields if f.name == name), None)

    def value(self, name: str) -> str:
        """Значение поля строкой; "" — поля нет или это поле-список."""
        found = self.get(name)
        return found.value if found else ""


@dataclass
class Doc:
    world: str  # ASIS | TOBE
    rel: str  # путь в мире: «orders/methods/orders-create.md»
    type: str  # тип по пути — имя из TYPES; "" — путь не подходит ни под один тип
    service: str  # папка сервиса или пакета; "" — у процесса, изменения, блока
    name: str  # имя файла без .md
    title: str = ""  # заголовок «# …»
    paragraph: str = ""  # первый абзац: первая строка текста верхней части
    phrase: str = ""  # первая фраза первого абзаца — для оглавлений
    # верхняя часть — её поля, текст, таблицы; разделы всех уровней по порядку; все ссылки md по порядку
    top: Section = field(default_factory=Section)
    sections: list[Section] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)

    @property
    def path(self) -> str:
        """Ключ документа в модели: путь от md/ — «ASIS/orders/methods/orders-create.md»."""
        return f"{self.world}/{self.rel}"

    def section(self, anchor: str) -> Section | None:
        return next((s for s in self.sections if anchor and s.anchor == anchor), None)

    def anchors(self) -> set[str]:
        return {s.anchor for s in self.sections if s.anchor}


@dataclass
class Participant:
    name: str  # как пишется в стрелках: «человек», имя сервиса, имя провайдера
    kind: str  # человек | сервис | провайдер | расписание | иное
    link: Link | None  # у сервиса — ссылка на его документ


@dataclass
class Arrow:
    id: str  # постоянный id из таблицы
    number: str  # «<этап>.<номер в этапе>» по порядку таблиц: «1.2»
    stage: str  # якорь этапа
    sender: str  # кто и кому — как написано
    receiver: str
    src: int  # номера отправителя и получателя в Process.participants; -1 — нет такого
    dst: int
    what: str  # что передаётся
    how: str  # ячейка «как», как написана
    kind: str  # вид стрелки — из ARROW_KINDS
    how_links: list[Link]  # ссылки ячейки «как»
    inside: list[Link]  # ссылки ячейки «внутри» — шаги
    line: int


@dataclass
class Stage:
    number: int  # с единицы
    title: str
    anchor: str
    arrows: list[Arrow]


@dataclass
class Process:
    key: str  # ключ процесса — имя файла; тем же ключом названы его срезы
    doc: str  # документ процесса: путь от md/
    title: str
    participants: list[Participant]  # в порядке поля «Участники:»
    stages: list[Stage]

    @property
    def arrows(self) -> list[Arrow]:
        return [arrow for stage in self.stages for arrow in stage.arrows]


@dataclass
class Prop:
    """Свойство объекта — пункт раздела «Свойства»: «`имя` — что это. Задаёт: … Значения: …»."""

    name: str  # имя свойства, как в обратных кавычках
    about: str  # что это — до «Задаёт:» и «Значения:»
    sets: str  # кто задаёт — значение «Задаёт:» как написано; "" — нет
    values: str  # значение «Значения:» как написано; "" — нет
    choices: list[
        str
    ]  # перечень значений в кавычках «…» из «Значения:»; [] — не перечень
    mark: str = ""  # пометка перед пунктом: OPEN | UNAGREED; "" — нет
    line: int = 0


@dataclass
class Move:
    """Переход — пункт раздела «Переходы»: «`свойство`: «из» → «в» — действие — кто может»."""

    prop: str
    src: str  # значение «из» без кавычек
    dst: str  # значение «в» без кавычек
    action: str
    who: str
    mark: str = ""
    line: int = 0


@dataclass
class Action:
    """Действие — пункт раздела «Действия»: «глагол — `МЕТОД путь` — кто может — итог»."""

    verb: str  # глагол: создать, список, один, изменить, удалить или вложенное
    method: str  # МЕТОД запроса: «POST»
    path: str  # путь запроса: «/api/v1/picks»
    who: str
    result: str  # итог как написан: ссылка md или слово «нет»
    result_raw: str  # итог — одна ссылка md целиком: её цель как написана; иначе ""
    mark: str = ""
    line: int = 0
    link: Link | None = None  # ставит build_object: ссылка итога из Doc.links


@dataclass
class Seen:
    """Где видно — пункт раздела «Где видно»: «[экран](путь) — что видно»."""

    text: str  # текст ссылки
    raw: str  # цель ссылки как написана
    what: str  # что видно
    mark: str = ""
    line: int = 0
    link: Link | None = None  # ставит build_object: ссылка из Doc.links


@dataclass
class Obj:
    """Объект: данные сервиса и действия над ними — из документа <сервис>/objects/<ресурс>.md."""

    key: str  # имя ресурса — имя файла
    doc: str  # документ объекта: путь от md/
    title: str
    # ссылка поля «Хранилище:», если значение — одна ссылка целиком; None — «нет» или не ссылка
    storage: Link | None
    props: list[Prop]
    moves: list[Move]
    actions: list[Action]
    seen: list[Seen]
    none: list[str]  # разделы из одного слова «нет»
    # разделы, где есть строки, которые разбор не понял: их набор пунктов проверка не сверяет
    broken: list[str]


@dataclass
class Model:
    root: Path  # корень карты: в нём project/ и md/
    repo: Path  # корень репо — папка над корнем карты: от неё пути «Код:»
    services: dict = field(default_factory=dict)  # реестр project/services.yaml
    settings: dict = field(default_factory=dict)  # настройки project/settings.yaml
    # документы, процессы и объекты: путь от md/ («ASIS/orders/service.md») → объект
    docs: dict[str, Doc] = field(default_factory=dict)
    processes: dict[str, Process] = field(default_factory=dict)
    objects: dict[str, Obj] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)  # «путь · что не так»
    _views: dict[str, dict[str, Doc]] = field(default_factory=dict, repr=False)
    _refs: dict[str, dict[str, list[Link]]] = field(default_factory=dict, repr=False)


class MapError(Exception):
    """Карту нельзя загрузить: в корне нет папки md/."""


# ─── разбор текста ─────────────────────────────────────────────────────────────────────────────────

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
ANCHOR_RE = re.compile(r"\s*\{#([^}\s]*)\}$")
CODE_SPAN_RE = re.compile(r"`[^`]*`")
LINK_RE = re.compile(r"\[([^\[\]]*)\]\(([^()\s]+)\)")
ITEM_RE = re.compile(r"^[-*]\s+(.*)$")
NET_RE = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*://|mailto:)")
RULE_RE = re.compile(r"^:?-+:?$")
BOM = chr(0xFEFF)
FILL = chr(0)  # чем закрыто содержимое `кода` на время поиска ссылок и разделителей


def _mask(text: str) -> str:
    """Тот же текст той же длины, где содержимое `кода` закрыто: ссылки и разделители в коде не ищутся."""
    return CODE_SPAN_RE.sub(lambda m: "`" + FILL * (len(m.group(0)) - 2) + "`", text)


def first_phrase(text: str) -> str:
    """Первая фраза абзаца: до первой точки, за которой пробел или конец строки; точка в `коде` не режет."""
    found = re.search(r"\.[»”\")]*(?=\s|$)", _mask(text))
    return text[: found.end()].strip() if found else text.strip()


def split_dots(value: str) -> list[str]:
    """Части значения через « · »; разделитель внутри `кода` и внутри ссылки не режет."""
    masked = LINK_RE.sub(lambda m: FILL * len(m.group(0)), _mask(value))
    parts, start = [], 0
    for found in re.finditer(r"\s·\s", masked):
        parts.append(value[start : found.start()].strip())
        start = found.end()
    parts.append(value[start:].strip())
    return [part for part in parts if part]


def parse_code(value: str) -> tuple[list[tuple[str, str]], list[str], bool]:
    """Значение «Код:» → (ссылки на код [(путь, имя)], живые источники, разобрано ли целиком).
    Каждая запись — в обратных кавычках: `путь::имя`, `путь` (файл целиком) или живой источник — в нём есть
    пробелы. Разобрано целиком — вне кавычек только « · » и запись хотя бы одна."""
    refs, live = [], []
    for found in CODE_SPAN_RE.finditer(value):
        inner = found.group(0)[1:-1].strip()
        path, _, name = inner.partition("::")
        if not path or " " in inner:
            live.append(inner)
        else:
            refs.append((path, name))
    rest = CODE_SPAN_RE.sub("", value).replace("·", "").strip()
    return refs, live, not rest and bool(refs or live)


def link_target(
    world: str, rel: str, raw: str, map_dir: str = "architecture"
) -> tuple[str, str, str, str]:
    """Цель ссылки по тому, как она написана в документе rel мира world: (где, мир, путь, якорь) — поля scope,
    to_world, to_path, to_anchor ссылки. Путь считается от папки документа. map_dir — имя папки карты в репо:
    с него начинается путь файла, который лежит вне md карты."""
    if NET_RE.match(raw):
        return OUTSIDE, "", raw, ""
    path, _, anchor = raw.partition("#")
    if not path:
        return IN_MAP, "", rel, anchor
    full = posixpath.normpath(
        posixpath.join(map_dir, "md", world, posixpath.dirname(rel), path)
    )
    for other in WORLDS:
        prefix = f"{map_dir}/md/{other}/"
        if full.startswith(prefix):
            return IN_MAP, "" if other == world else other, full[len(prefix) :], anchor
    return IN_REPO, "", full, anchor


def _cells(line: str) -> list[str]:
    """Ячейки строки таблицы; «|» внутри `кода` и «\\|» не режут."""
    body = line.strip().removeprefix("|")
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    masked = _mask(body)
    cells, start = [], 0
    for i, char in enumerate(masked):
        if char == "|" and masked[i - 1 : i] != "\\":
            cells.append(body[start:i].strip())
            start = i + 1
    cells.append(body[start:].strip())
    return cells


def _table(lines: list[str], first: int) -> tuple[Table, list[str]]:
    """Таблица md из подряд идущих строк «| … |»; first — номер первой строки в документе."""
    errors = []
    columns = _cells(lines[0])
    table = Table(columns=columns, rows=[], lines=[], line=first)
    body, start = lines[1:], first + 1
    if body and all(RULE_RE.match(cell) for cell in _cells(body[0])):
        body, start = body[1:], start + 1
    else:
        errors.append(f"строка {first}: у таблицы нет строки-разделителя |---|")
    for n, line in enumerate(body, start):
        cells = _cells(line)
        if len(cells) != len(columns):
            count = f"ячеек {len(cells)}, колонок {len(columns)}"
            errors.append(f"строка {n}: в строке таблицы {count}")
        cells += [""] * (len(columns) - len(cells))
        table.rows.append(dict(zip(columns, cells)))
        table.lines.append(n)
    return table, errors


def parse_doc(
    text: str, world: str, rel: str, map_dir: str = "architecture"
) -> tuple[Doc, list[str]]:
    """Разбирает текст одного документа: мир и путь в мире дают тип, текст — всё остальное. Возвращает документ
    и ошибки разбора без пути. Файлов не читает. Строка — поле, если начинается с имени из FIELD_NAMES и
    двоеточия; пункты списка сразу под полем с пустым значением — его значения; остальное — текст раздела."""
    kind, service, name = doc_type(world, rel)
    doc = Doc(world=world, rel=rel, type=kind, service=service, name=name)
    errors: list[str] = []
    if not kind:
        errors.append("путь не подходит ни под один тип документа")
    lines = text.lstrip(BOM).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cur, sec = doc.top, -1
    listing: Field | None = None  # поле с пустым значением, под которым идёт список
    fence = 0  # строка, где открыта ограда ```; 0 — ограды нет
    started = False  # была ли уже непустая строка

    def add_links(source: str, n: int, place: str, label: str = "", row: str = ""):
        for found in LINK_RE.finditer(_mask(source)):
            raw = source[found.start(2) : found.end(2)]
            scope, to_world, to_path, to_anchor = link_target(world, rel, raw, map_dir)
            link = Link(
                doc=doc.path,
                sec=sec,
                anchor=cur.anchor if sec >= 0 else "",
                section=cur.title if sec >= 0 else "",
                place=place,
                field=label,
                row=row,
                kind=POINTER,
                text=source[found.start(1) : found.end(1)],
                raw=raw,
                scope=scope,
                to_world=to_world,
                to_path=to_path,
                to_anchor=to_anchor,
                line=n,
            )
            if place == "поле":
                link.kind = LINK_FIELDS.get(label, POINTER)
            doc.links.append(link)

    def add_text(source: str, n: int):
        cur.text.append(source)
        cur.text_at.append(n)

    i = 0
    while i < len(lines):
        line, n = lines[i], i + 1
        stripped = line.strip()
        i += 1
        if stripped.startswith("```"):
            fence = 0 if fence else n
            listing = None
            add_text(line, n)
            continue
        if fence:
            add_text(line, n)
            continue
        if not stripped:
            listing = None
            continue
        if stripped.startswith("<!--") and stripped.endswith("-->"):
            # строка-комментарий — не текст документа: так сборщик помечает собранное «руками не править»
            continue
        heading = HEADING_RE.match(stripped)
        if not started and not (heading and len(heading.group(1)) == 1):
            errors.append(f"строка {n}: первая строка — не заголовок «# …»")
        started = True
        if heading:
            listing = None
            level, title, anchor = len(heading.group(1)), heading.group(2), ""
            tail = ANCHOR_RE.search(title)
            if tail:
                anchor, title = tail.group(1), title[: tail.start()].rstrip()
            if level > 1:
                above = [k for k, s in enumerate(doc.sections) if s.level < level]
                cur = Section(level=level, title=title, anchor=anchor, line=n)
                cur.parent = above[-1] if above else -1
                doc.sections.append(cur)
                sec = len(doc.sections) - 1
            elif doc.title:
                errors.append(f"строка {n}: второй заголовок «# …»")
            else:
                doc.title = doc.top.title = title
                doc.top.line = n
            continue
        if stripped.startswith("|"):
            listing = None
            first = i - 1
            while i < len(lines) and lines[i].strip().startswith("|"):
                i += 1
            table, table_errors = _table(lines[first:i], n)
            errors += table_errors
            cur.tables.append(table)
            for cells, at in zip(table.rows, table.lines):
                row = cells[table.columns[0]]
                for column in table.columns:
                    add_links(cells[column], at, "таблица", column, row)
            continue
        item = ITEM_RE.match(stripped)
        if item and listing is not None:
            listing.items.append(item.group(1))
            add_links(item.group(1), n, "поле", listing.name)
            continue
        head, colon, value = stripped.partition(":")
        if not item and colon and head in FIELD_NAMES and value[:1] in ("", " "):
            value = value.strip()
            listing = Field(name=head, value=value, items=[], line=n)
            cur.fields.append(listing)
            add_links(value, n, "поле", head)
            if value:
                listing = None
            continue
        listing = None
        add_text(stripped, n)
        add_links(stripped, n, "текст")
        if not item and sec < 0 and not doc.paragraph:
            doc.paragraph = stripped
            doc.phrase = first_phrase(stripped)

    if fence:
        errors.append(f"строка {fence}: ограда ``` не закрыта")
    if not doc.title:
        errors.append("нет заголовка «# …»")
    seen: set[str] = set()
    for part in doc.sections:
        parent_kind = doc.sections[part.parent].kind if part.parent >= 0 else ""
        rule = section_spec(kind, part.title, part.level, parent_kind)
        part.kind = rule.kind if rule else ""
        if part.anchor in seen:
            errors.append(f"строка {part.line}: якорь {{#{part.anchor}}} повторяется")
        if part.anchor:
            seen.add(part.anchor)
    for part in (doc.top, *doc.sections):
        for code in part.fields:
            if code.name != "Код":
                continue
            refs, live, whole = parse_code(" · ".join([code.value, *code.items]))
            part.code += [CodeRef(path, ref, code.line) for path, ref in refs]
            part.live += live
            if not whole:
                errors.append(
                    f"строка {code.line}: «Код:» не разобран — нужны записи"
                    " в обратных кавычках через « · »: `путь::имя`"
                )
    return doc, errors


def build_process(doc: Doc) -> tuple[Process, list[str]]:
    """Процесс из разобранного документа процесса: участники из «Участники:», этапы — разделы вида «этап»,
    стрелки — строки таблиц этапов с номерами «<этап>.<номер>». Возвращает процесс и ошибки разбора без пути.
    Участника стрелки нет в «Участники:» — не ошибка разбора: у стрелки src или dst равен -1."""
    errors: list[str] = []
    participants: list[Participant] = []
    listed = doc.top.get("Участники")
    linked = {ln.text: ln for ln in doc.links if ln.field == "Участники"}
    # участники — через « · » в строке поля или списком под ним
    written = [*split_dots(listed.value), *listed.items] if listed else []
    for part in written:
        found = LINK_RE.search(_mask(part))
        if found:
            text = part[found.start(1) : found.end(1)]
            participants.append(Participant(text, "сервис", linked.get(text)))
        elif part.startswith("провайдер:"):
            provider = part.partition(":")[2].strip()
            participants.append(Participant(provider, "провайдер", None))
        elif part in ("человек", "расписание"):
            participants.append(Participant(part, part, None))
        else:
            participants.append(Participant(part, "иное", None))
    names = [p.name for p in participants]
    stages: list[Stage] = []
    for part in doc.sections:
        if part.kind != "этап":
            continue
        stage = Stage(len(stages) + 1, part.title, part.anchor, [])
        stages.append(stage)
        table = next((t for t in part.tables if "id" in t.columns), None)
        if table is None:
            continue
        missing = [c for c in ARROW_COLUMNS if c not in table.columns]
        if missing:
            lost = ", ".join(missing)
            errors.append(f"строка {table.line}: в таблице стрелок нет колонок: {lost}")
        for cells, line in zip(table.rows, table.lines):
            pair = cells.get("кто → кому", "")
            sender, arrow, receiver = (x.strip() for x in pair.partition("→"))
            if not arrow and "кто → кому" in table.columns:
                errors.append(
                    f"строка {line}: у стрелки «{cells['id']}» в «кто → кому» нет «→»"
                )
            in_row = [
                ln for ln in doc.links if ln.line == line and ln.place == "таблица"
            ]
            stage.arrows.append(
                Arrow(
                    id=cells["id"],
                    number=f"{stage.number}.{len(stage.arrows) + 1}",
                    stage=part.anchor,
                    sender=sender,
                    receiver=receiver,
                    src=names.index(sender) if sender in names else -1,
                    dst=names.index(receiver) if receiver in names else -1,
                    what=cells.get("что", ""),
                    how=cells.get("как", ""),
                    kind=cells.get("вид", ""),
                    how_links=[ln for ln in in_row if ln.field == "как"],
                    inside=[ln for ln in in_row if ln.field == "внутри"],
                    line=line,
                )
            )
    return Process(doc.name, doc.path, doc.title, participants, stages), errors


# ─── объект ────────────────────────────────────────────────────────────────────────────────────────
# Разбор пунктов документа объекта. Функции parse_* берут текст одного пункта без «- » и не знают, где он
# стоит: так их зовёт и сборщик — для строк «было → станет». Что пункт значит для карты (итог — документ
# метода, переход — по перечню), сверяет проверка.

# Пять стандартных действий: всегда есть, первыми и в этом порядке; дальше — вложенные.
ACTIONS = ("создать", "список", "один", "изменить", "удалить")
# Разделы объекта по порядку шаблона и слово, которым пишется «этого нет».
OBJECT_PARTS = ("Свойства", "Переходы", "Действия", "Где видно")
NOTHING = "нет"
# Запрос действия: `МЕТОД /путь`; место заготовки `<МЕТОД>` тоже разбирается — его называет проверка заготовок.
REQUEST_RE = re.compile(
    r"^`(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|<[^<>`]+>) (/[^`\s]*)`$"
)
PROP_RE = re.compile(r"^`([^`]+)` — (.+)$")
MOVE_RE = re.compile(r"^`([^`]+)`: «([^«»]*)» → «([^«»]*)» — (.+)$")
CHOICE_RE = re.compile(r"«([^«»]*)»")
PROP_SETS, PROP_VALUES = "Задаёт:", "Значения:"


def _lead_mark(text: str) -> tuple[str, str]:
    """Пометка в начале пункта — «(открыто) …», «(не согласовано) …»: (пометка, пункт без неё)."""
    found = re.match(rf"\(({OPEN}|{UNAGREED})\)\s+", text)
    return (found.group(1), text[found.end() :]) if found else ("", text)


def _dashes(text: str) -> list[tuple[int, int]]:
    """Границы частей текста через « — »; разделитель внутри `кода` и внутри ссылки не режет."""
    masked = LINK_RE.sub(lambda m: FILL * len(m.group(0)), _mask(text))
    spans, start = [], 0
    for found in re.finditer(" — ", masked):
        spans.append((start, found.start()))
        start = found.end()
    spans.append((start, len(text)))
    return spans


def _whole_link(text: str) -> tuple[str, str] | None:
    """Текст — одна ссылка md целиком: (текст ссылки, цель); иначе None."""
    found = LINK_RE.fullmatch(_mask(text.strip()))
    if not found:
        return None
    text = text.strip()
    return text[found.start(1) : found.end(1)], text[found.start(2) : found.end(2)]


def parse_prop(text: str) -> Prop | None:
    """Пункт свойства → Prop; None — пункт не по шаблону. «Задаёт:» и «Значения:» — до следующего из них
    или до конца пункта; точка в конце значения отбрасывается."""
    mark, body = _lead_mark(text)
    found = PROP_RE.match(body)
    if not found:
        return None
    name, rest = found.group(1), found.group(2)
    masked = _mask(rest)
    at = {word: masked.find(word) for word in (PROP_SETS, PROP_VALUES)}
    starts = sorted(pos for pos in at.values() if pos >= 0)
    about_end = starts[0] if starts else len(rest)

    def value(word: str) -> str:
        pos = at[word]
        if pos < 0:
            return ""
        end = next((s for s in starts if s > pos), len(rest))
        return rest[pos + len(word) : end].strip().removesuffix(".").strip()

    values = value(PROP_VALUES)
    return Prop(
        name=name,
        about=rest[:about_end].strip(),
        sets=value(PROP_SETS),
        values=values,
        choices=CHOICE_RE.findall(values),
        mark=mark,
    )


def parse_move(text: str) -> Move | None:
    """Пункт перехода → Move; None — пункт не по шаблону: нет действия или того, кто может."""
    mark, body = _lead_mark(text)
    found = MOVE_RE.match(body)
    if not found:
        return None
    tail = found.group(4)
    spans = _dashes(tail)
    if len(spans) < 2:
        return None
    action = tail[spans[0][0] : spans[0][1]].strip()
    who = tail[spans[1][0] :].strip()
    if not action or not who:
        return None
    return Move(found.group(1), found.group(2), found.group(3), action, who, mark)


def parse_action(text: str) -> Action | None:
    """Пункт действия → Action; None — пункт не по шаблону. Части — через « — »: глагол, запрос в обратных
    кавычках, кто может; итог — всё, что дальше: в нём « — » может встречаться."""
    mark, body = _lead_mark(text)
    spans = _dashes(body)
    if len(spans) < 4:
        return None
    verb, request, who = (body[a:b].strip() for a, b in spans[:3])
    found = REQUEST_RE.match(request)
    result = body[spans[3][0] :].strip()
    if not verb or not found or not who or not result:
        return None
    whole = _whole_link(result)
    return Action(
        verb=verb,
        method=found.group(1),
        path=found.group(2),
        who=who,
        result=result,
        result_raw=whole[1] if whole else "",
        mark=mark,
    )


def parse_seen(text: str) -> Seen | None:
    """Пункт «Где видно» → Seen; None — пункт не начинается ссылкой или после неё нет « — что видно»."""
    mark, body = _lead_mark(text)
    found = LINK_RE.match(_mask(body))
    if not found or not body[found.end() :].startswith(" — "):
        return None
    what = body[found.end() + 3 :].strip()
    if not what:
        return None
    link_text = body[found.start(1) : found.end(1)]
    return Seen(link_text, body[found.start(2) : found.end(2)], what, mark)


# Раздел объекта → разбор его пункта и как пункт должен выглядеть — для строки ошибки разбора.
OBJECT_ITEMS = {
    "Свойства": (parse_prop, "«- `имя` — что это. Задаёт: … Значения: …»"),
    "Переходы": (parse_move, "«- `свойство`: «из» → «в» — действие — кто может»"),
    "Действия": (parse_action, "«- глагол — `МЕТОД /путь` — кто может — итог»"),
    "Где видно": (parse_seen, "«- [экран](../pages/<экран>.md) — что видно»"),
}


def build_object(doc: Doc) -> tuple[Obj, list[str]]:
    """Объект из разобранного документа объекта: хранилище, свойства, переходы, действия, где видно. Ссылки
    итогов и экранов — из Doc.links той же строки. Возвращает объект и ошибки разбора без пути: строка
    раздела, которая не пункт, и пункт, который не по шаблону. Смысл пунктов — дело проверки."""
    errors: list[str] = []
    value = doc.top.value("Хранилище")
    storage = None
    if _whole_link(value):
        storage = next(
            (ln for ln in doc.links if ln.sec < 0 and ln.field == "Хранилище"), None
        )
    item = Obj(doc.name, doc.path, doc.title, storage, [], [], [], [], [], [])
    lists = {
        "Свойства": item.props,
        "Переходы": item.moves,
        "Действия": item.actions,
        "Где видно": item.seen,
    }
    for index, part in enumerate(doc.sections):
        if part.kind not in OBJECT_ITEMS:
            continue
        if part.text == [NOTHING]:
            item.none.append(part.kind)
            continue
        parse, shape = OBJECT_ITEMS[part.kind]
        for text, n in zip(part.text, part.text_at):
            found = ITEM_RE.match(text)
            one = parse(found.group(1)) if found else None
            if one is None:
                if not found:
                    errors.append(
                        f"строка {n}: в разделе «{part.kind}» — только пункты «- …»"
                        f" или одно слово «{NOTHING}»"
                    )
                else:
                    errors.append(f"строка {n}: пункт не разобран — нужно {shape}")
                if part.kind not in item.broken:
                    item.broken.append(part.kind)
                continue
            one.line = n
            raw = getattr(one, "result_raw", None) or getattr(one, "raw", "")
            if raw:
                one.link = next(
                    (
                        ln
                        for ln in reversed(doc.links)
                        if ln.sec == index and ln.line == n and ln.raw == raw
                    ),
                    None,
                )
            lists[part.kind].append(one)
    return item, errors


# ─── загрузка ──────────────────────────────────────────────────────────────────────────────────────


def _path_order(rel: str) -> list[str]:
    """Порядок путей один на любой системе: по частям пути, без регистра."""
    return [part.casefold() for part in rel.split("/")]


def _yaml(root: Path, rel: str, errors: list[str]) -> dict:
    path = root / rel
    if not path.is_file():
        errors.append(f"{rel} · файла нет")
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        errors.append(f"{rel} · не читается: {' '.join(str(error).split())}")
        return {}
    if data is None:
        return {}
    if not isinstance(data, dict):
        errors.append(f"{rel} · ожидается словарь «ключ: значение»")
        return {}
    return data


def load(root: str | Path) -> Model:
    """Загружает карту: реестр и настройки из project/, все md под md/ASIS и md/TOBE; сверяет ссылки с целями.
    Нет папки md/ — MapError. Битый файл — строка в Model.errors, остальные загружаются."""
    root = Path(root).resolve()
    if not (root / "md").is_dir():
        raise MapError(
            f"в корне карты {root} нет папки md/ — документов карты здесь нет"
        )
    model = Model(root=root, repo=root.parent)
    model.services = _yaml(root, "project/services.yaml", model.errors)
    model.settings = _yaml(root, "project/settings.yaml", model.errors)
    for world in WORLDS:
        base = root / "md" / world
        found = base.rglob("*.md") if base.is_dir() else ()
        rels = [p.relative_to(base).as_posix() for p in found if p.is_file()]
        for rel in sorted(rels, key=_path_order):
            where = f"md/{world}/{rel}"
            try:
                text = (base / rel).read_bytes().decode("utf-8-sig")
            except (OSError, UnicodeDecodeError) as error:
                model.errors.append(f"{where} · не читается: {error}")
                continue
            doc, errors = parse_doc(text, world, rel, root.name)
            model.docs[doc.path] = doc
            if doc.type == "процесс":
                model.processes[doc.path], more = build_process(doc)
                errors += more
            elif doc.type == "объект":
                model.objects[doc.path], more = build_object(doc)
                errors += more
            model.errors += [f"{where} · {error}" for error in errors]
    texts: dict[Path, str] = {}
    for doc in model.docs.values():
        for link in doc.links:
            _verify(model, link, texts)
    return model


def _order(link: Link, world: str = "") -> tuple[str, ...]:
    """В каких мирах и в каком порядке искать цель ссылки на документ карты."""
    if link.to_world:
        return (link.to_world,)
    here = world or link.doc.split("/", 1)[0]
    return ("TOBE", "ASIS") if here == "TOBE" else ("ASIS",)


def target(model: Model, link: Link, world: str = "") -> Doc | None:
    """Документ карты, на который ведёт ссылка; None — такого документа нет или цель вне карты. Мир назван
    в пути ссылки явно — ищется только в нём. Иначе ссылка из «как будет» ищет цель сначала в TOBE, потом
    в ASIS по тому же пути, а ссылка из «как есть» — только в ASIS. world — смотреть из этого мира,
    а не из мира документа: так несменившийся документ «как есть» читается в мире «как будет»."""
    if link.scope != IN_MAP:
        return None
    for where in _order(link, world):
        doc = model.docs.get(f"{where}/{link.to_path}")
        if doc is not None:
            return doc
    return None


def _verify(model: Model, link: Link, texts: dict[Path, str]) -> None:
    """Сверяет ссылку с целью: файл есть, якорь есть в файле. Итог — в link.found и link.problem.
    У файла md вне карты якорь — запись {#якорь} в любом месте текста: так помечены пункты требований."""
    if link.scope == OUTSIDE:
        return
    if link.scope == IN_MAP:
        doc = target(model, link)
        if doc is not None:
            link.found = doc.path
            if link.to_anchor and link.to_anchor not in doc.anchors():
                link.problem = "якоря нет"
            return
        # цель лежит в md карты, но это не документ: папка или файл другого вида
        folders = [model.root / "md" / world for world in _order(link)]
        if not any((folder / link.to_path).exists() for folder in folders):
            link.problem = "файла нет"
        return
    path = model.repo / link.to_path
    if link.to_path.startswith("../") or not path.exists():
        link.problem = "файла нет"
    elif link.to_anchor and path.suffix == ".md":
        if path not in texts:
            texts[path] = path.read_bytes().decode("utf-8-sig", errors="replace")
        if f"{{#{link.to_anchor}}}" not in texts[path]:
            link.problem = "якоря нет"


# ─── запросы ───────────────────────────────────────────────────────────────────────────────────────
# У каждого запроса world — мир, из которого смотрим: ASIS — «как есть»; TOBE — «как будет» целиком:
# документы md/TOBE, а где документа там нет — документ «как есть», кроме уходящих. Документ называется путём
# в мире («orders/storage/orders.md»), раздел — якорем: в обоих мирах одинаково.


def view(model: Model, world: str = "ASIS") -> dict[str, Doc]:
    """Документы мира: путь в мире → документ."""
    if world not in model._views:
        docs = {d.rel: d for d in model.docs.values() if d.world == "ASIS"}
        if world == "TOBE":
            for link in gone(model):
                docs.pop(link.to_path, None)
            docs.update({d.rel: d for d in model.docs.values() if d.world == "TOBE"})
        ordered = sorted(docs.items(), key=lambda item: _path_order(item[0]))
        model._views[world] = dict(ordered)
    return model._views[world]


def links(model: Model, world: str = "ASIS") -> list[Link]:
    """Все ссылки md документов мира, кроме страниц, собранных сборщиком (система, оглавление)."""
    return [
        link
        for doc in view(model, world).values()
        if not (doc.type and TYPE[doc.type].generated)
        for link in doc.links
    ]


def code_refs(model: Model, world: str = "ASIS") -> list[tuple[Doc, Section, CodeRef]]:
    """Все ссылки на код из полей «Код:» документов мира: (документ, раздел или верхняя часть, ссылка)."""
    return [
        (doc, part, ref)
        for doc in view(model, world).values()
        for part in (doc.top, *doc.sections)
        for ref in part.code
    ]


def refs(
    model: Model, rel: str, anchor: str | None = None, world: str = "ASIS"
) -> list[Link]:
    """Кто ссылается на документ rel: вид связи — link.kind, место — link.doc, link.anchor, link.place,
    link.field. anchor=None — все ссылки на документ и его разделы; "" — только на документ целиком;
    «status» — только на этот раздел."""
    if world not in model._refs:
        index: dict[str, list[Link]] = {}
        for link in links(model, world):
            if link.scope == IN_MAP:
                index.setdefault(link.to_path, []).append(link)
        model._refs[world] = index
    found = model._refs[world].get(rel, [])
    return [link for link in found if anchor is None or link.to_anchor == anchor]


def users(
    model: Model, rel: str, anchor: str = "", world: str = "ASIS"
) -> dict[str, list[Link]]:
    """Кто пишет и кто читает хранилище или настройку: {«пишет»: […], «читает»: […]} — ссылки полей «Пишет:»
    и «Читает:» шагов срезов, фоновых работ и методов без шагов. Без anchor — все ссылки на файл и на любую
    его колонку. С anchor — ссылки на эту колонку и ссылки на файл целиком (у них to_anchor == ""): кто пишет
    строку целиком, задевает и каждую колонку."""
    out: dict[str, list[Link]] = {"пишет": [], "читает": []}
    for link in refs(model, rel, None, world):
        if link.kind in out and (not anchor or link.to_anchor in ("", anchor)):
            out[link.kind].append(link)
    return out


def handlers(model: Model, rel: str, world: str = "ASIS") -> list[Link]:
    """Шаги, которые обрабатывают точку входа — метод, экран, функцию: ссылки полей «Обрабатывает:»."""
    return [ln for ln in refs(model, rel, None, world) if ln.kind == "обрабатывает"]


@dataclass
class Call:
    link: Link  # ссылка поля «Зовёт:»: кто зовёт — link.doc, link.anchor
    via: (
        str  # документ связи, через раздел которого идёт вызов: путь в мире; "" — прямо
    )
    via_anchor: str  # якорь раздела связи


def callers(model: Model, rel: str, world: str = "ASIS") -> list[Call]:
    """Кто зовёт точку входа. По сети — через связь: у раздела документа связи поле «Метод:» ведёт на документ
    метода, а шаг ставит в «Зовёт:» ссылку на этот раздел. Функцию общего пакета зовут прямо — ссылкой
    «Зовёт:» на её документ."""
    out: list[Call] = []
    for link in refs(model, rel, None, world):
        if link.kind == "зовёт":
            out.append(Call(link, "", ""))
        elif link.field == "Метод" and link.place == "поле" and link.anchor:
            via = link.doc.split("/", 1)[1]
            out += [
                Call(call, via, link.anchor)
                for call in refs(model, via, link.anchor, world)
                if call.kind == "зовёт"
            ]
    return out


def process(model: Model, key: str, world: str = "ASIS") -> Process | None:
    """Процесс по ключу (имени файла): участники по порядку, этапы, стрелки с номерами."""
    doc = view(model, world).get(f"_processes/{key}.md")
    return model.processes.get(doc.path) if doc else None


def processes(model: Model, world: str = "ASIS") -> list[Process]:
    found = view(model, world).values()
    return [model.processes[doc.path] for doc in found if doc.path in model.processes]


@dataclass
class Participation:
    process: str  # ключ процесса
    title: str  # название процесса
    arrows: list[Arrow]  # стрелки, в чьих «как» или «внутри» стоит документ или раздел
    steps: list[Link]  # ссылки шагов этого процесса на документ: участие через шаг


def doc_processes(
    model: Model, rel: str, anchor: str | None = None, world: str = "ASIS"
) -> list[Participation]:
    """В каких процессах участвует документ (с anchor — его раздел): стрелки, в чьих «как» или «внутри» он
    или его разделы стоят, и шаги процесса, которые на него ссылаются. Шаги процесса — разделы его срезов
    (срез назван ключом процесса) и то, что стоит во «внутри» его стрелок. Срез участвует в своём процессе
    и без стрелок. Объект участвует через методы своих действий (object_processes)."""

    def hit(link: Link) -> bool:
        if link.scope != IN_MAP or link.to_path != rel:
            return False
        return anchor is None or link.to_anchor == anchor

    own = view(model, world).get(rel)
    if own is not None and own.type == "объект":
        return object_processes(model, own, world)
    incoming = refs(model, rel, anchor, world)
    out: list[Participation] = []
    for proc in processes(model, world):
        arrows = []
        inside: set[tuple[str, str]] = set()
        for arrow in proc.arrows:
            inside |= {(ln.to_path, ln.to_anchor) for ln in arrow.inside}
            if any(hit(ln) for ln in arrow.how_links + arrow.inside):
                arrows.append(arrow)
        steps = []
        for link in incoming:
            doc = model.docs[link.doc]
            in_slice = doc.type == "срез" and doc.name == proc.key and link.sec >= 0
            if doc.rel != rel and (in_slice or (doc.rel, link.anchor) in inside):
                steps.append(link)
        is_slice = own is not None and own.type == "срез" and own.name == proc.key
        if arrows or steps or (is_slice and anchor is None):
            out.append(Participation(proc.key, proc.title, arrows, steps))
    return out


def objects(model: Model, world: str = "ASIS") -> list[Obj]:
    """Объекты мира по порядку путей."""
    found = view(model, world).values()
    return [model.objects[doc.path] for doc in found if doc.path in model.objects]


def object_methods(model: Model, doc: Doc, world: str = "ASIS") -> list[Doc]:
    """Документы методов, на которые ведут итоги действий объекта, — по порядку действий, без повторов.
    Итог «нет», битая ссылка и ссылка не на метод не дают ничего."""
    item = model.objects.get(doc.path)
    out: dict[str, Doc] = {}
    for action in item.actions if item else []:
        aim = target(model, action.link, world) if action.link else None
        if aim is not None and aim.type == "метод":
            out.setdefault(aim.path, aim)
    return list(out.values())


def object_processes(
    model: Model, doc: Doc, world: str = "ASIS"
) -> list[Participation]:
    """В каких процессах участвует объект — по методам его действий: участие каждого метода (стрелки, в чьих
    «как» он стоит, и шаги, которые его обрабатывают), сведённое по процессам. Процессы — в порядке
    processes(), стрелки — в порядке процесса."""
    merged: dict[str, Participation] = {}
    for method in object_methods(model, doc, world):
        for one in doc_processes(model, method.rel, None, world):
            have = merged.setdefault(
                one.process, Participation(one.process, one.title, [], [])
            )
            have.arrows += [a for a in one.arrows if a not in have.arrows]
            have.steps += [s for s in one.steps if s not in have.steps]
    out = []
    for proc in processes(model, world):
        one = merged.get(proc.key)
        if one is not None:
            order = [arrow.id for arrow in proc.arrows]
            one.arrows.sort(key=lambda arrow: order.index(arrow.id))
            out.append(one)
    return out


def service_docs(
    model: Model, service: str, world: str = "ASIS"
) -> dict[str, list[Doc]]:
    """Документы сервиса по типам: тип → документы; типы — в порядке TYPES."""
    mine = [doc for doc in view(model, world).values() if doc.service == service]
    out = {spec.name: [doc for doc in mine if doc.type == spec.name] for spec in TYPES}
    return {name: found for name, found in out.items() if found}


def source(model: Model, link: Link) -> tuple[Doc, Section | None]:
    """Где стоит ссылка: документ и раздел; раздел None — верхняя часть документа."""
    doc = model.docs[link.doc]
    return doc, doc.sections[link.sec] if link.sec >= 0 else None


def who(model: Model, link: Link) -> str:
    """Кто ссылается — словами: «шаг «Списывает деньги» · срез «orders · Создание заказа»»."""
    doc, part = source(model, link)
    name = f"{doc.type or 'документ'} «{doc.title}»"
    return f"{part.kind or 'раздел'} «{part.title}» · {name}" if part else name


def where(link: Link) -> str:
    """Место ссылки в документе — словами."""
    if link.place == "поле":
        return f"поле «{link.field}»"
    if link.place == "таблица":
        return f"таблица, строка «{link.row}», колонка «{link.field}»"
    return "текст"


# ─── «как будет» ───────────────────────────────────────────────────────────────────────────────────


def tobe_kind(model: Model, doc: Doc) -> str:
    """Что документ «как будет» делает с «как есть»: «новый» — такого пути в ASIS нет; «меняет» — есть.
    "" — у документа «как есть», у изменения и блока работ, у страниц, собранных сборщиком."""
    if doc.world != "TOBE" or doc.type in ("", "изменение", "блок работ"):
        return ""
    if TYPE[doc.type].generated:
        return ""
    return "меняет" if f"ASIS/{doc.rel}" in model.docs else "новый"


def gone(model: Model) -> list[Link]:
    """Уходящие документы «как есть»: ссылки раздела «Уходят» в md/TOBE/change.md; путь в мире — to_path."""
    change = model.docs.get("TOBE/change.md")
    found = change.links if change else []
    return [ln for ln in found if ln.section == "Уходят" and ln.scope == IN_MAP]


@dataclass
class Block:
    id: str  # имя файла: «b1»
    doc: str  # документ блока: путь от md/; все его поля — Model.docs[doc].top.fields
    title: str
    where: str  # поле «Где:»
    # «Документы:» — документы «как будет», которые блок делает правдой
    docs: list[Link]
    # «Уходят:» — документы «как есть», чей код блок удаляет
    gone: list[Link]
    # «После:» — id блоков, которые должны быть сделаны раньше
    after: list[str]
    done: bool  # есть поле «Сделано:»
    done_text: str  # его значение
    # волна по «После:»: 1 — блок никого не ждёт; 0 — не определена: в «После:» круг
    wave: int = 0


def blocks(model: Model) -> list[Block]:
    """Блоки работ изменения — md/TOBE/blocks/*.md — по порядку номеров, с волнами."""
    out: dict[str, Block] = {}
    for doc in model.docs.values():
        if doc.type != "блок работ":
            continue
        parts = (doc.top, *doc.sections)
        done = next((f for p in parts for f in p.fields if f.name == "Сделано"), None)
        top = [ln for ln in doc.links if ln.sec < 0 and ln.place == "поле"]
        after = [ln.to_path for ln in top if ln.field == "После"]
        out[doc.name] = Block(
            id=doc.name,
            doc=doc.path,
            title=doc.title,
            where=doc.top.value("Где"),
            docs=[ln for ln in top if ln.field == "Документы"],
            gone=[ln for ln in top if ln.field == "Уходят"],
            after=[posixpath.basename(path).removesuffix(".md") for path in after],
            done=done is not None,
            done_text=done.value if done else "",
        )

    def wave(block: Block, trail: tuple[str, ...]) -> int:
        if block.wave or block.id in trail:
            return block.wave
        before = [wave(out[b], (*trail, block.id)) for b in block.after if b in out]
        block.wave = 0 if 0 in before else 1 + max(before, default=0)
        return block.wave

    def number(block: Block) -> tuple[int, str]:
        digits = re.sub(r"\D", "", block.id)
        return int(digits) if digits else 0, block.id

    for block in out.values():
        wave(block, ())
    return sorted(out.values(), key=number)


# ─── требования изменения ──────────────────────────────────────────────────────────────────────────
# Решения изменения живут в его требованиях — задаче бэклога: папке <тема>/ с README.md, объектами objects/
# и другими md. Поле «Требования:» файла изменения ведёт на её README.md. Пункт без пометки согласован;
# (открыто) — вопрос решающему; (не согласовано) — предложение сессии, на которое решающий ещё не ответил. Какие
# файлы входят в требования и какие строки считаются пометкой, записано только здесь: «где мы», проверка,
# страница изменения и бэклог видят один и тот же список.

OPEN, UNAGREED = "открыто", "не согласовано"
# Сама пометка; сразу после «, * и ` — слово о пометке.
MARK_RE = re.compile(rf"(?<![«*`])\(({OPEN}|{UNAGREED})\)")
QUOTE_RE = re.compile(r"«[^«»]*»")
TASK_README = "README.md"  # задача бэклога: <тема>/README.md
# Старый вид задачи — файл promt-<тема>.md рядом с папкой: больше не читается, «Требования:» на него — ошибка.
OLD_PROMT_RE = re.compile(r"promt-.+\.md")


@dataclass(frozen=True)
class Mark:
    """Строка требований с пометкой (открыто) или (не согласовано): пункт ждёт решающего."""

    file: str  # файл требований: путь от корня репо; "" — разбирали текст без файла
    line: int  # номер строки в файле, с единицы
    mark: str  # OPEN или UNAGREED; в строке обе — OPEN
    text: str  # строка как написана, без пробелов по краям
    plain: str  # она же без самих пометок


def text_marks(text: str, file: str = "") -> list[Mark]:
    """Строки текста требований с пометкой (открыто) или (не согласовано) — по одной записи на строку.
    Строки внутри оград ``` не смотрятся. Пометка в «кавычках», в `обратных кавычках` и **жирная** — слово
    о пометке, а не пометка. В строке обе пометки — «открыто»: вопрос держит сильнее предложения."""
    lines = text.lstrip(BOM).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[Mark] = []
    fence = False
    for n, line in enumerate(lines, 1):
        if line.strip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        masked, before = _mask(line), ""
        while masked != before:  # кавычки в кавычках закрываются изнутри наружу
            before = masked
            masked = QUOTE_RE.sub(lambda m: FILL * len(m.group(0)), masked)
        found = list(MARK_RE.finditer(masked))
        if not found:
            continue
        marks = {m.group(1) for m in found}
        ends = [0, *(edge for m in found for edge in m.span()), len(line)]
        rest = "".join(line[a:b] for a, b in zip(ends[::2], ends[1::2]))
        out.append(
            Mark(
                file=file,
                line=n,
                mark=OPEN if OPEN in marks else UNAGREED,
                text=line.strip(),
                plain=" ".join(rest.split()),
            )
        )
    return out


def requirement_files(target: Path) -> list[Path]:
    """Набор файлов требований по тому, на что ведёт поле «Требования:». README.md задачи или её папка —
    README.md первым, за ним все остальные md папки с подпапками по пути: объекты objects/, CHECK.md, заметки —
    тоже требования. Другой md — он один. Не md (макеты, картинки) в набор не входят; чего нет на диске,
    того нет и в наборе."""
    folder = target.parent if target.name == TASK_README else target
    if not folder.is_dir():
        return [target] if target.is_file() else []
    found = [p for p in folder.rglob("*.md") if p.is_file()]
    return sorted(
        found,
        key=lambda p: (
            p != folder / TASK_README,
            _path_order(p.relative_to(folder).as_posix()),
        ),
    )


def change_requirements(model: Model) -> tuple[list[Path], list[str]]:
    """Требования идущего изменения: (файлы набора, что не нашлось — строками). Набор — по каждой ссылке поля
    «Требования:» в md/TOBE/change.md (requirement_files); ссылка на старый promt-<тема>.md — в «что не нашлось».
    Изменения нет — ([], [])."""
    change = model.docs.get("TOBE/change.md")
    if change is None:
        return [], []
    asked = [
        ln
        for ln in change.links
        if ln.sec < 0 and ln.place == "поле" and ln.field == "Требования"
    ]
    files: list[Path] = []
    lost: list[str] = []
    if not asked:
        lost.append("в change.md нет поля «Требования:» со ссылкой md")
    for link in asked:
        if link.scope != IN_REPO or link.to_path.startswith("../"):
            lost.append(f"«Требования:» ведёт не на файл репо: {link.raw}")
            continue
        if OLD_PROMT_RE.fullmatch(Path(link.to_path).name):
            lost.append(
                f"«Требования:» ведёт на старый вид задачи {link.to_path}: задача — папка"
                " <тема>/ с README.md (backlog.py migrate)"
            )
            continue
        found = requirement_files(model.repo / link.to_path)
        if not (model.repo / link.to_path).exists():
            lost.append(f"файла требований нет: {link.to_path}")
        files += found
    return list(dict.fromkeys(files)), lost


def requirement_marks(files: list[Path], repo: Path) -> list[Mark]:
    """Пометки (открыто) и (не согласовано) по всему набору требований — по правилам text_marks; у каждой —
    файл путём от корня репо. Набор даёт change_requirements (идущее изменение) или requirement_files (задача
    бэклога). Файл, который не читается, пропускается."""
    out: list[Mark] = []
    for path in files:
        try:
            text = path.read_bytes().decode("utf-8-sig", errors="replace")
        except OSError:
            continue
        inside = path.is_relative_to(repo)
        name = path.relative_to(repo).as_posix() if inside else path.as_posix()
        out += text_marks(text, name)
    return out


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def default_root() -> Path:
    """Корень карты репо: ближайшая папка над этим файлом, в которой есть project/settings.yaml."""
    here = Path(__file__).resolve()
    for folder in here.parents:
        if (folder / "project" / "settings.yaml").is_file():
            return folder
    return here.parents[2]


def find_doc(model: Model, spec: str) -> tuple[Doc | None, str]:
    """Документ и якорь по строке команды «путь md[#якорь]»: путь от корня карты (md/ASIS/…), от папки md
    (ASIS/…, TOBE/…) или внутри мира (orders/… — тогда «как есть»)."""
    path, _, anchor = spec.replace("\\", "/").partition("#")
    inside = re.search(r"(?:^|/)md/((?:ASIS|TOBE)/.+)$", path)
    if inside:
        key = inside.group(1)
    elif path.startswith(("ASIS/", "TOBE/")):
        key = path
    else:
        key = "ASIS/" + path.removeprefix("./")
    return model.docs.get(key), anchor


def dump(model: Model, doc: Doc) -> dict:
    """Разобранный документ словарём для JSON; у процесса — ещё участники, этапы и стрелки, у объекта —
    свойства, переходы, действия и где видно, у документа «как будет» — новый он или меняет «как есть»."""
    out = {"path": doc.path, **asdict(doc)}
    if doc.path in model.processes:
        out["process"] = asdict(model.processes[doc.path])
    if doc.path in model.objects:
        out["object"] = asdict(model.objects[doc.path])
    if doc.world == "TOBE":
        out["tobe"] = tobe_kind(model, doc)
    return out


def _line(model: Model, link: Link, to: bool = False) -> str:
    place = f"{link.doc}{'#' + link.anchor if link.anchor else ''}:{link.line}"
    aim = f" → #{link.to_anchor}" if to and link.to_anchor else ""
    return f"  {link.kind} · {who(model, link)} · {place} · {where(link)}{aim}"


def _cmd_list(model: Model) -> int:
    for world in WORLDS:
        docs = [d for d in model.docs.values() if d.world == world]
        print(f"{world} — документов {len(docs)}")
        for name in [spec.name for spec in TYPES] + [""]:
            found = [d for d in docs if d.type == name]
            if not found:
                continue
            print(f"  {name or 'тип не определён'} — {len(found)}")
            for doc in found:
                print(f"    {doc.rel} · {doc.title}")
    print(f"ошибок разбора: {len(model.errors)}")
    for error in model.errors:
        print(f"  {error}")
    return 1 if model.errors else 0


def _cmd_refs(model: Model, spec: str) -> int:
    doc, anchor = find_doc(model, spec)
    if doc is None:
        print(f"mapdoc: документа нет в карте: {spec}", file=sys.stderr)
        return 1
    if anchor and anchor not in doc.anchors():
        print(f"mapdoc: якоря #{anchor} нет в {doc.path}", file=sys.stderr)
        return 1
    part = doc.section(anchor)
    name = f"{doc.type} «{doc.title}»"
    if part:
        name = f"{part.kind or 'раздел'} «{part.title}» · {name}"
    print(f"{doc.path}{'#' + anchor if anchor else ''} · {name}")
    found = refs(model, doc.rel, anchor or None, doc.world)
    print(f"ссылаются: {len(found)}")
    for link in found:
        print(_line(model, link, to=not anchor))
    if anchor:
        whole = refs(model, doc.rel, "", doc.world)
        print(f"ссылаются на документ целиком: {len(whole)}")
        for link in whole:
            print(_line(model, link))
    calls = [call for call in callers(model, doc.rel, doc.world) if call.via]
    if calls and not anchor:
        print(f"зовут через связь: {len(calls)}")
        for call in calls:
            print(f"{_line(model, call.link)} · через {call.via}#{call.via_anchor}")
    taking = doc_processes(model, doc.rel, anchor or None, doc.world)
    print(f"в процессах: {len(taking)}")
    for one in taking:
        numbers = ", ".join(f"{a.number} {a.id}" for a in one.arrows) or "нет"
        steps = f"; ссылок из шагов: {len(one.steps)}" if one.steps else ""
        print(f"  «{one.title}» ({one.process}) · стрелки: {numbers}{steps}")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="mapdoc.py",
        description="Модель документов карты: отладочные команды. Подробности — в шапке файла.",
    )
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--dump", metavar="MD", help="разобранный документ в JSON")
    what.add_argument(
        "--refs", metavar="MD[#якорь]", help="кто ссылается на документ или раздел"
    )
    what.add_argument("--list", action="store_true", help="документы по типам с числом")
    args = parser.parse_args(argv)
    try:
        model = load(args.root or default_root())
    except MapError as error:
        print(f"mapdoc: {error}", file=sys.stderr)
        return 2
    if args.list:
        return _cmd_list(model)
    if args.refs:
        return _cmd_refs(model, args.refs)
    doc, _ = find_doc(model, args.dump)
    if doc is None:
        print(f"mapdoc: документа нет в карте: {args.dump}", file=sys.stderr)
        return 1
    print(json.dumps(dump(model, doc), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
