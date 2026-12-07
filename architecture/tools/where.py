"""Где мы в изменении: идёт ли оно, какой шаг из четырёх, что с блоками, какие вопросы ждут решающего, что дальше.

Зачем. Шаг изменения узнаётся по файлам, а не по памяти сессии: есть ли md/TOBE/change.md, есть ли документы
«как будет» и блоки работ, стоит ли «Описание утверждено:», у каких блоков стоит «Сделано:». Ворота — места,
где шаг начинается только при условии: --gate отвечает кодом выхода и называет причину.

Кто зовёт. Скилл /dev — в начале сессии и на «продолжи»; скиллы шагов — ворота перед началом; change.py — как
библиотеку (read, gate, broken_after, git): те же ворота держат его команды start, approve и land. Из корня репо:

  python architecture/tools/where.py
      изменение, ветка, шаг, блоки, вопросы к решающему, что дальше
  python architecture/tools/where.py --gate start [--task <тема>]
      можно начинать изменение: изменения нет (или старт уже идёт); с git — не стоим на ветке change/…,
      оставшейся от перенесённого, но не слитого изменения; незакоммиченное только называется. С --task —
      ещё и задача бэклога готова к /dev: та же проверка, что backlog.py ready <тема>; не готова — ворота
      закрыты, причины — строками под ответом. Без --task готовность не проверяется — в ответе так и сказано:
      на шаге «старт» её уже проверил change.py start, а вопросы, которые /dev-start пишет в требования,
      ворота старта не закрывают
  python architecture/tools/where.py --gate ready
      описание готово к «да»: документы и блоки есть, в требованиях нет (открыто) и (не согласовано),
      в md/TOBE нет ошибок разбора и ссылок md без цели, перенос не оставит без цели ни одной ссылки md —
      в том числе в документах «как есть», которых изменение не трогает
  python architecture/tools/where.py --gate approved
      код можно начинать: в change.md стоит «Описание утверждено: <дата> · <коммит> · «<слова>»»
      и с тех пор в требованиях не появилось (открыто) и (не согласовано)
  python architecture/tools/where.py --gate blocks-done
      у каждого блока работ стоит «Сделано:»
  … --root <корень карты>   другая карта: папка с project/ и md/; без флага — карта репо
  … --no-git                не звать git вовсе: признаки только из файлов (проверочные карты, тесты)

Шаг — по признакам, первый подошедший:
  md/TOBE/change.md нет                  — «Изменения нет»
  документов «как будет» и блоков нет    — старт: вопросы к решающему списком
  нет «Описание утверждено:»             — описание: сколько пунктов (открыто) и (не согласовано) держат «да»
  есть блок без «Сделано:»               — блоки: какие сделаны, какой следующий по «После:», какие можно
                                           делать одновременно
  все блоки сделаны                      — сдача: перенос ещё не сделан (change.md на месте); пройдено ли
                                           ревью — поле «Ревью: <дата> · <итог>» в change.md
После переноса (change.py land) change.md нет — снова «Изменения нет»; с git, пока стоим на ветке change/…, —
ещё строка «перенос сделан, ветка не слита», и «Дальше:» ведёт на PR и слияние. Блоки читаются из рабочей папки.

Строка «Дальше:» называет скилл шага и команду полным путём: изменения нет — /dev <задача>; старт — /dev-start,
а когда его работа сделана — /dev-describe; описание — /dev-describe; блоки — /dev-block <bN> и change.py
block-done; сдача — /dev-deliver; перенос сделан, ветка не слита — /dev-deliver (PR и слияние).

Вопросы к решающему — строки требований изменения с пометкой (открыто) или (не согласовано). Требования — задача
бэклога: README.md по полю «Требования:» в change.md и все md её папки, объекты objects/ тоже; какие файлы входят
и что считается пометкой, решает mapdoc.py (change_requirements, requirement_marks): пометка в «кавычках»,
в `обратных кавычках` и **жирная** — слово о пометке, а не пометка. Полную проверку «как будет» делает check.py:
ворота её не зовут.

Что читает. Карту через mapdoc.py (change.md, блоки, документы md/TOBE), файлы требований, настройки проекта
(decider — как назвать решающего); --gate start --task — задачу бэклога через backlog.py (ready); с git — имя
текущей ветки и список незакоммиченных файлов. Ничего не пишет.

Коды выхода: где мы — 0; --gate — 0 открыты, 1 закрыты и причина; 2 — неверный вызов (--task не с --gate
start), в корне карты нет md/ или состояние, в котором шаг не узнать: в md/TOBE лежат документы, а change.md нет.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backlog  # noqa: E402
import mapdoc  # noqa: E402

CHANGE = "TOBE/change.md"  # документ изменения: ключ в модели
STEPS = ("старт", "описание", "блоки", "сдача")
NO_CHANGE = "нет"  # шаг, когда изменения нет
GATES = ("start", "ready", "approved", "blocks-done")
# Скилл шага: его называет строка «Дальше:».
SKILL = {
    "старт": "/dev-start",
    "описание": "/dev-describe",
    "блоки": "/dev-block",
    "сдача": "/dev-deliver",
}
# Команды в подсказках — полным путём от корня репо.
TOOL = "python architecture/tools/"
OPEN, UNAGREED = mapdoc.OPEN, mapdoc.UNAGREED  # пометки пунктов требований
ITEM_ANCHOR_RE = re.compile(r"\s*\{#([^}\s]+)\}")
LIST_MARK_RE = re.compile(r"^(?:[-*+]|\d+\.)\s+")
APPROVED_RE = re.compile(r"^\d{4}-\d{2}-\d{2} · `?[0-9a-f]{7,40}`? · «.+»$")
# Маленькое изменение — один сервис, один-два блока: больше — предупреждение.
SMALL, SMALL_SERVICES, SMALL_BLOCKS = "маленькое", 1, 2
TEXT_LIMIT = 90  # сколько знаков пункта требований показывать в списке вопросов


class StateError(Exception):
    """Состояние, в котором шаг узнать нельзя: код выхода 2."""


@dataclass
class Question:
    """Пункт требований, который ждёт решающего."""

    file: str  # файл требований: путь от корня репо
    line: int
    mark: str  # «открыто» или «не согласовано»; в строке обе — «открыто»
    anchor: str  # якорь пункта {#…} из той же строки; "" — якоря нет
    text: str  # начало пункта без пометки и якоря


@dataclass
class State:
    """Всё, по чему узнаётся шаг: читает read(), ничего не меняет."""

    model: mapdoc.Model
    change: mapdoc.Doc | None  # md/TOBE/change.md; None — изменения нет
    # документы «как будет»: всё в md/TOBE, кроме change.md, блоков и собранного сборщиком
    docs: list[mapdoc.Doc] = field(default_factory=list)
    blocks: list[mapdoc.Block] = field(default_factory=list)
    questions: list[Question] = field(default_factory=list)
    # почему требования не прочитаны; пусто — прочитаны
    unread: list[str] = field(default_factory=list)
    step: str = NO_CHANGE

    def value(self, name: str) -> str:
        """Поле верхней части change.md без обратных кавычек; "" — поля или изменения нет."""
        return self.change.top.value(name).strip("` ") if self.change else ""

    @property
    def title(self) -> str:
        return self.change.title if self.change else ""

    @property
    def branch(self) -> str:
        return self.value("Ветка")

    @property
    def approved(self) -> str:
        """Значение «Описание утверждено:» как написано; "" — строки нет."""
        return (
            self.change.top.value("Описание утверждено").strip() if self.change else ""
        )

    @property
    def decider(self) -> str:
        """Кому вопросы — в дательном падеже, из настроек проекта."""
        who = self.model.settings.get("decider")
        return (who.get("to") if isinstance(who, dict) else "") or "решающему"


# ─── чтение ────────────────────────────────────────────────────────────────────────────────────────


def git(repo: Path, *args: str, timeout: int = 10) -> tuple[bool, str]:
    """Вызов git в корне репо: (вышло ли, вывод или текст ошибки). Единственное место, где зовётся git."""
    try:
        res = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    out = res.stdout if res.returncode == 0 else res.stderr
    return res.returncode == 0, out.strip()


def question(mark: mapdoc.Mark) -> Question:
    """Вопрос к решающему из строки требований с пометкой: якорь пункта и начало его текста."""
    anchor = ITEM_ANCHOR_RE.search(mark.text)
    short = ITEM_ANCHOR_RE.sub("", mark.plain).strip()
    short = " ".join(LIST_MARK_RE.sub("", short).split())
    if len(short) > TEXT_LIMIT:
        short = short[:TEXT_LIMIT].rstrip() + "…"
    return Question(
        file=mark.file,
        line=mark.line,
        mark=mark.mark,
        anchor=anchor.group(1) if anchor else "",
        text=short,
    )


def read(root: str | Path) -> State:
    """Состояние изменения по карте с корнем root. Нет папки md/ — mapdoc.MapError; документы в md/TOBE
    без change.md — StateError."""
    model = mapdoc.load(root)
    state = State(model=model, change=model.docs.get(CHANGE))
    state.blocks = mapdoc.blocks(model)
    for doc in model.docs.values():
        made = bool(doc.type) and mapdoc.TYPE[doc.type].generated
        own = doc.type in ("изменение", "блок работ")
        if doc.world == "TOBE" and not made and not own:
            state.docs.append(doc)
    if state.change is None:
        if state.docs or state.blocks:
            first = (state.docs or [model.docs[state.blocks[0].doc]])[0]
            raise StateError(
                "в md/TOBE лежат документы, а md/TOBE/change.md нет — «как будет» без"
                f" изменения: md/{first.path}"
            )
        return state
    files, state.unread = mapdoc.change_requirements(model)
    marks = mapdoc.requirement_marks(files, model.repo)
    state.questions = [question(mark) for mark in marks]
    if not state.docs and not state.blocks:
        state.step = "старт"
    elif not state.approved:
        state.step = "описание"
    elif not state.blocks or any(not block.done for block in state.blocks):
        state.step = "блоки"
    else:
        state.step = "сдача"
    return state


# ─── блоки ─────────────────────────────────────────────────────────────────────────────────────────


def ready_blocks(blocks: list[mapdoc.Block]) -> list[mapdoc.Block]:
    """Блоки, которые можно делать сейчас, все одновременно: не сделаны, а блоки из их «После:» сделаны."""
    done = {block.id for block in blocks if block.done}
    return [b for b in blocks if not b.done and all(a in done for a in b.after)]


def stuck_blocks(blocks: list[mapdoc.Block]) -> list[str]:
    """Блоки, которые не дождутся никогда: «После:» ведёт на блок, которого нет, или по кругу."""
    known = {block.id for block in blocks}
    out = []
    for block in blocks:
        lost = [a for a in block.after if a not in known]
        if lost:
            out.append(f"{block.id}: «После:» ведёт на блок, которого нет, — {lost[0]}")
        elif block.wave == 0:
            out.append(f"{block.id}: «После:» идёт по кругу")
    return out


def block_lines(blocks: list[mapdoc.Block]) -> list[str]:
    """Строка на блок: волна, состояние, чего ждёт, название."""
    now = {block.id for block in ready_blocks(blocks)}
    out = []
    for block in blocks:
        if block.done:
            state = f"сделан {block.done_text.split(' · ')[0]}".rstrip()
        elif block.id in now:
            state = "можно делать"
        else:
            state = "ждёт"
        after = f" · после {', '.join(block.after)}" if block.after else ""
        wave = f"волна {block.wave}" if block.wave else "волна не определена"
        out.append(f"  {block.id} · {wave} · {state}{after} · {block.title}")
    return out


# ─── ворота ────────────────────────────────────────────────────────────────────────────────────────


def marks_text(questions: list[Question]) -> str:
    """«(открыто) — 1, (не согласовано) — 2»: сколько пунктов каждой пометки."""
    count = {mark: sum(q.mark == mark for q in questions) for mark in (OPEN, UNAGREED)}
    return ", ".join(f"({mark}) — {n}" for mark, n in count.items())


def broken_after(model: mapdoc.Model) -> list[str]:
    """Ссылки md, которые после переноса останутся без цели: считаются так, как будто документы md/TOBE уже
    лежат в md/ASIS, а уходящих нет. Называет и документ «как есть», который изменение не трогает, а ссылка
    его ведёт на уходящий документ или на якорь, которого в новом виде нет. Ссылка документа «как есть»,
    сломанная и до изменения, не называется: её изменение не чинит."""
    post = {
        rel: doc
        for rel, doc in mapdoc.view(model, "TOBE").items()
        if doc.type not in ("изменение", "блок работ")
    }
    going = {link.to_path for link in mapdoc.gone(model)}
    folders = [model.root / "md" / world for world in mapdoc.WORLDS]
    out = []
    for rel, doc in post.items():
        if doc.type and mapdoc.TYPE[doc.type].generated:
            continue  # собранное пересоберёт сборщик
        for link in doc.links:
            if doc.world == "ASIS" and link.problem:
                continue
            scope, world, path, anchor = mapdoc.link_target(
                "ASIS", rel, link.raw, model.root.name
            )
            problem = ""
            if scope == mapdoc.IN_REPO:
                problem = link.problem  # файл вне карты: путь к нему перенос не меняет
            elif scope == mapdoc.IN_MAP and world:
                problem = "ведёт в md/TOBE, а там после переноса пусто"
            elif scope == mapdoc.IN_MAP and path in going:
                problem = "документ уходит"
            elif scope == mapdoc.IN_MAP and path not in post:
                if not any((folder / path).exists() for folder in folders):
                    problem = "файла нет"
            elif scope == mapdoc.IN_MAP and anchor:
                if anchor not in post[path].anchors():
                    problem = "якоря нет"
            if problem:
                out.append(f"md/{doc.path}:{link.line} · ссылка {link.raw} — {problem}")
    return out


def tobe_errors(state: State) -> list[str]:
    """Что не так в «как будет» и видно без проверки check.py: ошибки разбора документов md/TOBE, ссылки md
    из change.md и блоков без цели, ссылки, которые останутся без цели после переноса."""
    out = [e for e in state.model.errors if e.startswith("md/TOBE/")]
    for doc in state.model.docs.values():
        if doc.world == "TOBE" and doc.type in ("изменение", "блок работ"):
            for link in doc.links:
                if link.problem:
                    place = f"md/{doc.path}:{link.line}"
                    out.append(f"{place} · ссылка {link.raw} — {link.problem}")
    return out + [f"после переноса без цели: {x}" for x in broken_after(state.model)]


def task_ready(state: State, task: str) -> tuple[bool, str]:
    """Готова ли задача бэклога task к /dev — та же проверка, что backlog.py ready: (да или нет, строка
    ответа и под ней причины по строке на каждую)."""
    try:
        reasons = backlog.ready(state.model.root, task)
    except backlog.Fail as error:
        reasons = [str(error)]
    if not reasons:
        return True, f"задача {task} готова к /dev"
    head = (
        f"задача {task} не готова к /dev — причин {len(reasons)}; довести: /backlog"
        f" ({TOOL}backlog.py ready {task})"
    )
    return False, "\n".join([head, *(f"  {line}" for line in reasons)])


def gate_start(state: State, use_git: bool, task: str = "") -> tuple[bool, str]:
    ok, notes = True, []
    if state.step == NO_CHANGE:
        notes.append("изменения нет")
    elif state.step == "старт":
        notes.append("старт уже идёт: change.md есть, документов и блоков ещё нет")
    else:
        ok = False
        notes.append(
            f"идёт шаг «{state.step}» изменения «{state.title}» — одно изменение за раз"
        )
    if use_git:
        got, branch = git(state.model.repo, "branch", "--show-current")
        if not got:
            notes.append(f"git не ответил: ветку не узнать ({branch[:80]})")
        elif state.step == NO_CHANGE and branch.startswith("change/"):
            ok = False
            notes.append(
                f"стою на ветке {branch}, а «как будет» пусто: прошлое изменение"
                " перенесено — слить его ветку и перейти на основную, потом новое"
            )
        else:
            notes.append(f"ветка {branch or 'не названа'}")
        got, dirty = git(state.model.repo, "status", "--porcelain")
        if got:
            names = [x.split(None, 1)[-1] for x in dirty.splitlines() if x.strip()]
            some = f": {', '.join(names[:5])}" if names else ""
            notes.append(f"незакоммичено файлов: {len(names)}{some}")
    if not task:
        if state.step == NO_CHANGE:
            notes.append(
                "готовность задачи к /dev не проверена: задача не названа (--task <тема>)"
            )
        return ok, "; ".join(notes)
    ready, said = task_ready(state, task)
    head, _, reasons = said.partition("\n")
    notes.append(head)
    return ok and ready, "; ".join(notes) + (f"\n{reasons}" if reasons else "")


def gate(
    state: State, name: str, use_git: bool = False, task: str = ""
) -> tuple[bool, str]:
    """Открыты ли ворота name и почему: (да или нет, причина одной строкой; у start с задачей task, которая
    не готова к /dev, — ещё строки причин под ней)."""
    if name == "start":
        return gate_start(state, use_git, task)
    if name not in GATES:
        raise StateError(f"нет ворот «{name}»: {', '.join(GATES)}")
    if state.change is None:
        return False, "изменения нет: md/TOBE/change.md нет"
    held = f"вопросы к {state.decider}: {marks_text(state.questions)}"
    if name == "ready":
        if not state.docs and not state.blocks:
            return False, "описания ещё нет: ни документов «как будет», ни блоков"
        if not state.blocks:
            return False, "блоков работ нет: без блока код не начать"
        if state.unread:
            return False, f"требования не прочитать: {'; '.join(state.unread)}"
        if state.questions:
            return False, f"«да» держат {held}"
        errors = tobe_errors(state)
        if errors:
            return False, f"в «как будет» ошибок: {len(errors)}; первая — {errors[0]}"
        return True, "описание готово к «да»"
    if name == "approved":
        if not state.approved:
            return False, "в change.md нет строки «Описание утверждено:»"
        if not APPROVED_RE.match(state.approved):
            return False, (
                f"«Описание утверждено: {state.approved}» — нужно"
                " «<дата> · <коммит> · «<слова решающего>»»"
            )
        if state.unread:
            return False, f"требования не прочитать: {'; '.join(state.unread)}"
        if state.questions:
            return False, f"после «да» в требованиях появилось без «да» — {held}"
        return True, f"описание утверждено: {state.approved}"
    if not state.blocks:
        return False, "блоков работ нет"
    left = [block.id for block in state.blocks if not block.done]
    if left:
        return False, f"не сделаны: {', '.join(left)}"
    return True, f"все блоки сделаны: {len(state.blocks)}"


# ─── где мы ────────────────────────────────────────────────────────────────────────────────────────


def question_lines(questions: list[Question]) -> list[str]:
    out = []
    for q in questions:
        anchor = f" #{q.anchor}" if q.anchor else ""
        out.append(f"  ({q.mark}) {q.file}:{q.line}{anchor} — {q.text}")
    return out


def unfilled(state: State) -> list[str]:
    """Что в change.md осталось местом из шаблона."""
    change = state.change
    out = []
    if not change.paragraph or change.paragraph.startswith("<"):
        out.append("первый абзац — что меняем и зачем")
    decisions = [ln for ln in change.links if ln.section == "Решения"]
    if not decisions:
        out.append("«Решения» — ссылки на пункты требований")
    return out


def warnings(state: State, use_git: bool) -> list[str]:
    out = [f"требования не прочитать: {text}" for text in state.unread]
    if use_git and state.branch:
        got, branch = git(state.model.repo, "branch", "--show-current")
        if not got:
            out.append(f"git не ответил: текущую ветку не узнать ({branch[:80]})")
        elif branch != state.branch:
            now = branch or "отдельном коммите"
            out.append(f"стою на {now}, а ветка изменения — {state.branch}")
    if state.approved and state.questions:
        out.append(
            "после «да» в требованиях появилось без «да»: "
            f"{marks_text(state.questions)} — ворота approved закрыты"
        )
    errors = [e for e in state.model.errors if e.startswith("md/TOBE/")]
    if errors:
        out.append(f"в md/TOBE ошибок разбора: {len(errors)}; первая — {errors[0]}")
    out += [f"блок {text}" for text in stuck_blocks(state.blocks)]
    services = {doc.service for doc in state.docs if doc.service}
    if state.value("Размер").lower() == SMALL:
        if len(services) > SMALL_SERVICES or len(state.blocks) > SMALL_BLOCKS:
            out.append(
                f"«Размер: {SMALL}», а сервисов {len(services)}, блоков"
                f" {len(state.blocks)} — больше маленького: снять поле или оставить"
                " словом решающего"
            )
    return out


def review(state: State) -> tuple[str, str]:
    """Поле «Ревью: <дата> · <итог>» в change.md: (дата, итог одной фразой); ("", "") — поля нет."""
    value = state.change.top.value("Ревью").strip() if state.change else ""
    when, _, result = value.partition(" · ")
    return when.strip(), result.strip()


def next_line(state: State) -> str:
    """Строка «Дальше:» шага: скилл и, где есть, команда полным путём."""
    step, skill, decider = state.step, SKILL[state.step], state.decider
    opened = [q for q in state.questions if q.mark == OPEN]
    change = f"{TOOL}change.py"
    if step == "старт":
        if unfilled(state):
            return f"{skill} — заполнить change.md: {'; '.join(unfilled(state))}"
        if opened:
            return f"{skill} — открытые вопросы к {decider}: ждём ответа"
        return (
            f"{SKILL['описание']} — описывать: документ «как есть» в «как будет» —"
            f" {change} tobe <путь>, новый — {change} new <тип> <сервис> <имя>,"
            f' блок — {change} block <N> "<название>"'
        )
    if step == "описание":
        if state.questions:
            return f"{skill} — вопросы к {decider} держат «да»: ждём ответа"
        return (
            f"{skill} — дописать, проверить ({TOOL}check.py, {TOOL}where.py --gate"
            f" ready), показать {decider} и получить «да»: {change} approve"
            ' --commit <хеш> --words "<слова>"'
        )
    if step == "блоки":
        if state.questions:
            return (
                f"{SKILL['описание']} — дописать описание, показать {decider} новое"
                " и получить «да»; блоки — после"
            )
        now = ready_blocks(state.blocks)
        if not state.blocks:
            return f'{SKILL["описание"]} — блоков нет: {change} block <N> "<название>"'
        if not now:
            return f"{SKILL['описание']} — поправить «После:» блоков: делать нечего"
        ids = ", ".join(block.id for block in now)
        return f"{skill} {ids}"
    land = (
        f"перенос последним коммитом ветки: {change} land, затем {change} land"
        " --yes; после — PR и слияние"
    )
    if review(state)[0]:
        return f"{skill} — {land}"
    return (
        f"{skill} — ревью ветки и строка «Ревью: <дата> · <итог>» в change.md;"
        f" затем {land}"
    )


def report(state: State, use_git: bool = False) -> list[str]:
    """«Где мы» строками для печати."""
    if state.step == NO_CHANGE:
        out = ["Изменения нет: md/TOBE/change.md нет"]
        landed = ""  # ветка изменения, которое перенесено, но ещё не слито
        if use_git:
            got, branch = git(state.model.repo, "branch", "--show-current")
            if got and branch.startswith("change/"):
                landed = branch
                out.append(
                    f"Ветка: {branch} — «как будет» пусто: перенос сделан, ветка"
                    " не слита"
                )
        if landed:
            out.append(
                f"Дальше: {SKILL['сдача']} — PR и слияние ветки {landed}:"
                f" {TOOL}devMerge.py check, затем pr и merge; слита — новое изменение"
                " начинать с основной ветки"
            )
        else:
            out.append(
                "Дальше: /dev <задача словами> — что брать, выбирает тот, кто решает"
            )
        return out
    step, blocks = state.step, state.blocks
    at = STEPS.index(step)
    marks = [
        f"{name} ✓" if k < at else f"{name} ←" if k == at else name
        for k, name in enumerate(STEPS)
    ]
    out = [f"Изменение: «{state.title}»", f"Ветка: {state.branch or 'не названа'}"]
    if state.value("Размер"):
        out.append(f"Размер: {state.value('Размер')}")
    out.append(f"Шаг: {step} — {at + 1} из {len(STEPS)}: {' · '.join(marks)}")
    out.append(
        f"Описание: утверждено {state.approved}"
        if state.approved
        else "Описание: не утверждено"
    )
    kinds = [mapdoc.tobe_kind(state.model, doc) for doc in state.docs]
    gone = len(mapdoc.gone(state.model))
    out.append(
        f"Документы «как будет»: {len(state.docs)} — новых {kinds.count('новый')},"
        f" меняются {kinds.count('меняет')}; уходят {gone}"
    )
    done = [block.id for block in blocks if block.done]
    if blocks:
        out.append(f"Блоки: сделано {len(done)} из {len(blocks)}")
        out += block_lines(blocks)
    else:
        out.append("Блоки: нет")
    if step == "блоки" and blocks:
        now = ready_blocks(blocks)
        ids = [block.id for block in now]
        wait = [b.id for b in blocks if not b.done and b.id not in ids]
        out.append(f"Сделаны: {', '.join(done) or 'нет'}")
        out.append(
            f"Следующий: {now[0].id} — {now[0].title}" if now else "Следующий: нет"
        )
        if len(now) > 1:
            out.append(f"Можно делать одновременно: {', '.join(ids)}")
        elif now:
            out.append(f"Можно делать одновременно: только {ids[0]}")
        if wait:
            out.append(f"Ждут своих «После:»: {', '.join(wait)}")
    if step == "сдача":
        left = len(state.docs)
        out.append(
            f"Перенос в «как есть»: не сделан — в md/TOBE документов {left},"
            f" уходят {gone} ({TOOL}change.py land)"
        )
        when, result = review(state)
        if when:
            out.append(f"Ревью: пройдено {when}{' — ' + result if result else ''}")
        else:
            out.append("Ревью: ещё не было")
    if step == "описание":
        held = (
            marks_text(state.questions) if state.questions else "ничего — вопросов нет"
        )
        out.append(f"«Да» держат: {held}")
    if state.questions:
        out.append(f"Вопросы к {state.decider}: {len(state.questions)}")
        out += question_lines(state.questions)
    else:
        out.append(f"Вопросы к {state.decider}: нет")
    out.append(f"Дальше: {next_line(state)}")
    out += [f"предупреждение: {text}" for text in warnings(state, use_git)]
    return out


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="where.py",
        description="Где мы в изменении и ворота шагов. Подробности — в шапке файла.",
    )
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    parser.add_argument("--gate", choices=GATES, help="открыты ли ворота шага")
    parser.add_argument(
        "--task",
        metavar="ТЕМА",
        default="",
        help="с --gate start: ещё и задача бэклога готова к /dev",
    )
    parser.add_argument("--no-git", action="store_true", help="не звать git вовсе")
    args = parser.parse_args(argv)
    if args.task and args.gate != "start":
        print("where: --task — только с --gate start", file=sys.stderr)
        return 2
    try:
        state = read(args.root or mapdoc.default_root())
        if args.gate:
            ok, why = gate(state, args.gate, not args.no_git, args.task)
            print(f"ворота {args.gate}: {'открыты' if ok else 'закрыты'} — {why}")
            return 0 if ok else 1
        print("\n".join(report(state, not args.no_git)))
    except (mapdoc.MapError, StateError) as error:
        print(f"where: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
