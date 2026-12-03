"""Бэклог: единая папка задач и требований — список, новая задача, сколько осталось решить, проверка, в работу,
удалить.

Зачем. Задача живёт сразу в трёх местах: промт, папка, раздел списка. Руками одно из них забывается, а «сколько
осталось решить» по тексту не посчитать глазами. Скрипт держит три места вместе и считает остаток по самому
промту, поэтому отдельного поля статуса, которое разойдётся с текстом, нет.

Кто зовёт. Скилл /backlog; шаг /dev-start — change.py start ставит задаче «в работе: ветка …» (здесь — take);
шаг /dev-deliver — после переноса «как будет» в «как есть» удаляет задачу (drop). Из корня репо:

  python architecture/tools/backlog.py
      нумерованный список задач с остатком
  python architecture/tools/backlog.py new <тема> "<название>" [--tobe <тема родителя>]
      промт, папка, раздел списка; --tobe — короткий promt-tobe-<тема>.md
  python architecture/tools/backlog.py status <номер|тема>
      шаги с отметками, что будет на следующих, вопросы к решающему
  python architecture/tools/backlog.py check [<номер|тема>]
      три места сходятся; новые строки без цитаты и пометки, незаполненные места, битые ссылки
  python architecture/tools/backlog.py take <номер|тема> <ветка>
      в списке — «в работе: ветка …»
  python architecture/tools/backlog.py drop <тема> [--force] [--ignore-links]
      удалить задачу: раздел списка, промт, папка; только по теме: номер сдвигается. Незакоммиченные правки —
      только с --force. Ссылки md на промт и папку задачи из других задач бэклога и из документов карты
      <корень карты>/md/ASIS и md/TOBE — называет файлом и строкой и не удаляет; удалить всё равно, оставив их
      битыми, — --ignore-links. Пока идёт изменение, на задачу ссылается md/TOBE/change.md: задача удаляется
      после переноса
  python architecture/tools/backlog.py --selftest
      самопроверка во временной папке
  … --root <корень карты>   другая карта: папка с project/ и md/; корень репо — папка над ней; без флага —
                            карта репо

Что читает. Папку бэклога (ключ backlog в project/settings.yaml карты; нет ключа — _backlog от корня репо), её
CLAUDE.md, промты и md папок задач, git diff HEAD — какие строки новые; drop — ещё документы карты через
mapdoc.py. Ссылка для drop — ссылка md [текст](путь), путь которой ведёт в промт или папку задачи; имя файла
словами или в кавычках — не ссылка: так пишут «задача сделана». Вопросы к решающему — пометки (открыто)
и (не согласовано) в промте и md папки задачи: набор файлов и пометки читает mapdoc.py (requirement_files,
requirement_marks) — так же, как where.py, check.py и сборщик страниц. Шаблоны новой задачи —
.claude/skills/backlog/templates/ репо, в котором лежит этот инструмент.

Что пишет. new, take, drop — файлы бэклога, drop ещё и индекс git; остальные команды ничего не пишут.
Не коммитит.

Шаги задачи (раздел промта заполнен, в нём нет вопросов — шаг пройден; заполнить — значит убрать
«<заполнить: …>»):
  1 Записать — «Что хотим» (у promt-tobe — «Что надо будет сделать»); 2 Кто и что — «Кто и что должен уметь»,
  «Критерии приёмки»; 3 Что потянет за собой — раздел с тем же именем; 4 Макет — раздел «Макет»; 5 Готово
  к /dev — шаги 1–4 пройдены и вопросов нет. Запись вопросы не держат: «Что хотим» с пометкой всё равно
  записано. Текущий — первый непройденный.

Коды выхода: 0 — готово (предупреждения check код не меняют); 1 — ошибка задачи или расхождение мест; 2 — ошибка
вызова.

Чего не делает. Не решает за решающего: остаток считает, пометки не снимает. Строки «без цитаты и пометки» —
подсказка для глаз, а не приговор: факт из кода в требованиях тоже попадёт в этот список.
"""

from __future__ import annotations

import argparse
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
THEME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
HEAD_RE = re.compile(r"^### (.+?) → \[`promt-([a-z0-9-]+)\.md`\]")
BLANK = "<заполнить"
TITLE_LIMIT = 90  # сколько знаков пункта показывать в списке вопросов
# Шаги: название, разделы промта (любой набор из списка заполнен — шаг пройден), что будет на шаге.
STEPS = (
    (
        "Записать",
        (("Что хотим",), ("Что надо будет сделать",)),
        "слова решающего дословно: промт, папка, строка в списке",
    ),
    (
        "Кто и что",
        (("Кто и что должен уметь", "Критерии приёмки"),),
        "кто пользователь, что он должен уметь, как поймём, что готово; не знаешь, что хочешь,"
        " — предложу решение целиком",
    ),
    (
        "Что потянет за собой",
        (("Что потянет за собой",),),
        "что понадобится следом: сейчас или короткой задачей на потом",
    ),
    (
        "Макет",
        (("Макет",),),
        "есть экран — макет до кода, по экрану за раз; нет экрана — пропускаем",
    ),
    ("Готово к /dev", (), "вопросы закрыты — можно брать в работу"),
)
# Разделы, где нет требований: факты и как начать. Строки из них страховка не показывает.
NOT_REQUIREMENTS = ("Что есть в системе", "Откуда начинать", "Что делали")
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
LIST_MARK_RE = re.compile(r"^(?:[-*+]|\d+\.)\s+")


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


def resolve(folder: Path, ref: str) -> dict:
    """Задача по номеру из показанного списка или по теме."""
    _, items = read_list(folder)
    if ref.isdigit():
        if not 1 <= int(ref) <= len(items):
            raise Fail(f"задачи с номером {ref} нет: в списке {len(items)}")
        return items[int(ref) - 1]
    theme = re.sub(r"^promt-|\.md$", "", ref)
    found = next((x for x in items if x["theme"] in (theme, f"tobe-{theme}")), None)
    if not found:
        raise Fail(f"задачи «{ref}» нет в списке {LIST_FILE}")
    return found


def task_files(folder: Path, theme: str) -> list[Path]:
    """Документы задачи: промт и все md её папки — тот же набор, что у требований изменения."""
    return mapdoc.requirement_files(folder / f"promt-{theme}.md")


def sections(path: Path) -> dict[str, str]:
    """Разделы промта: заголовок «## …» → текст."""
    out: dict[str, str] = {}
    head = None
    for line in read_md(path):
        if line.startswith("## "):
            head = line[3:].strip()
            out[head] = ""
        elif head:
            out[head] += line + "\n"
    return out


def filled(text: str | None) -> bool:
    return bool(text and text.strip()) and BLANK not in text


def questions(root: Path, theme: str) -> list[mapdoc.Mark]:
    """Строки задачи с пометкой (не согласовано) или (открыто): читает mapdoc — тем же правилом, что where.py."""
    files = task_files(backlog_dir(root), theme)
    return mapdoc.requirement_marks(files, root.parent)


def question_title(mark: mapdoc.Mark) -> str:
    """Название пункта с пометкой: жирное начало, а без него — начало строки без пометки."""
    plain = LIST_MARK_RE.sub("", mark.plain)
    bold = re.search(r"\*\*(.+?)\*\*", plain)
    return bold.group(1) if bold else plain[:TITLE_LIMIT]


def progress(root: Path, theme: str) -> dict:
    """Какие шаги пройдены, какой текущий, сколько вопросов."""
    promt = backlog_dir(root) / f"promt-{theme}.md"
    secs = sections(promt) if promt.is_file() else {}
    asked = questions(root, theme)
    done: list[bool] = []
    for i, (_title, sets, _what) in enumerate(STEPS):
        if not sets:
            done.append(all(done) and not asked)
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
        done.append(bool(names) and answered)
    current = next((i for i, ok in enumerate(done) if not ok), None)
    return {
        "done": done,
        "current": current,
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
    title = f"«{it['title']}»"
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
    out.append("Можно остановиться на любом шаге: /dev доуточнит сам.")
    return out


def new(root: Path, theme: str, title: str, parent: str | None = None) -> list[str]:
    """Промт, папка, раздел списка. Папка есть всегда, даже пустая: git хранит её по .gitkeep."""
    repo, folder = root.parent, backlog_dir(root)
    if not THEME_RE.fullmatch(theme):
        raise Fail("тема — латиницей через дефис")
    if parent and not theme.startswith("tobe-"):
        theme = f"tobe-{theme}"
    promt, sub = folder / f"promt-{theme}.md", folder / theme
    if promt.exists():
        raise Fail(f"{promt.name} уже есть")
    if parent and not (folder / f"promt-{parent}.md").is_file():
        raise Fail(f"задачи-родителя promt-{parent}.md нет")
    folder.mkdir(parents=True, exist_ok=True)
    values = {"название": title, "тема": theme, "родитель": parent or ""}
    write(promt, template("promt-tobe.md" if parent else "promt.md", values))
    sub.mkdir(exist_ok=True)
    if not any(sub.iterdir()):
        write(sub / ".gitkeep", "")
    index = folder / LIST_FILE
    if index.is_file():
        head = index.read_text(encoding="utf-8").replace("\r\n", "\n")
    else:
        head = template("list-head.md", {})
    item = template("list-item.md", values).rstrip("\n")
    write(index, head.rstrip("\n") + "\n\n" + item + "\n")
    rel = folder.relative_to(repo).as_posix()
    return [
        f"{rel}/{promt.name}",
        f"{rel}/{theme}/",
        f"раздел в {rel}/{LIST_FILE}: заполнить через Edit",
    ]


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
    """Ссылки md на промт и папку задачи из остального бэклога и из документов карты — «как есть» и «как
    будет»: после drop они ведут в никуда. Свои файлы задачи и её раздел списка не в счёт — они уходят вместе
    с ней."""
    repo, folder = root.parent, backlog_dir(root)
    promt = (folder / f"promt-{it['theme']}.md").resolve()
    sub = (folder / it["theme"]).resolve()
    # раздел задачи в списке, номера строк с 1
    own_lines = range(it["start"] + 1, it["end"] + 1)

    def hit(dest: Path) -> bool:
        return dest == promt or dest == sub or sub in dest.parents

    out = []
    for path in sorted(folder.rglob("*.md")):
        real = path.resolve()
        if real == promt or sub in real.parents:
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
    """Удалить задачу целиком: раздел списка, промт, папка; всё сразу в индексе git, одним коммитом. Ссылки
    на неё из других задач и карты — сначала назвать: удаляет при них только ignore_links, и они остаются
    в выводе."""
    if ref.isdigit():
        raise Fail(
            "удалять только по теме: номер — строка показанного списка, он сдвигается"
        )
    repo, folder = root.parent, backlog_dir(root)
    it = resolve(folder, ref)
    promt, sub = folder / f"promt-{it['theme']}.md", folder / it["theme"]
    dirty = git(repo, "status", "--porcelain", "--", str(promt), str(sub)).stdout
    dirty = dirty.strip()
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
    git(repo, "rm", "-r", "-q", "-f", "--ignore-unmatch", str(promt), str(sub))
    git(repo, "add", "--", str(folder / LIST_FILE))
    if promt.exists():
        promt.unlink()
    if sub.exists():
        shutil.rmtree(sub)
    left = [f"остались битые ссылки ({len(links)}):", *links] if links else []
    return [f"удалено: {promt.name}, {it['theme']}/, раздел списка", *left]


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
        if BLANK in line:
            out.append(f"{rel}:{no} — не заполнено: {line.strip()[:70]}")
        for target in LINK_RE.findall(line):
            outside = target.startswith(("http:", "https:", "mailto:", "/"))
            if not outside and not (path.parent / target).exists():
                out.append(f"{rel}:{no} — ссылка ведёт в никуда: {target}")
    return out


def check(root: Path, ref: str | None) -> tuple[list[str], list[str]]:
    """Ошибки — разошлись промт, папка и список; предупреждения — страховка пометок."""
    repo, folder = root.parent, backlog_dir(root)
    _, items = read_list(folder)
    errors, warnings = [], []
    themes = [x["theme"] for x in items]
    if ref:
        themes = [resolve(folder, ref)["theme"]]
    else:
        listed = set(themes)
        for promt in sorted(folder.glob("promt-*.md")):
            if promt.stem[6:] not in listed:
                errors.append(f"{promt.name}: нет в списке {LIST_FILE}")
        subs = folder.iterdir() if folder.is_dir() else []
        for sub in sorted(x for x in subs if x.is_dir()):
            if sub.name.startswith((".", "_")):
                continue
            if not (folder / f"promt-{sub.name}.md").is_file():
                errors.append(f"{sub.name}/: папка без промта")
    for theme in themes:
        if not (folder / f"promt-{theme}.md").is_file():
            errors.append(f"{theme}: в списке есть, а promt-{theme}.md нет")
        if not (folder / theme).is_dir():
            errors.append(f"{theme}: нет папки {theme}/")
        for it in items:
            if it["theme"] == theme and any(BLANK in x for x in it["body"]):
                warnings.append(f"{LIST_FILE}, раздел {theme}: не заполнен")
        for path in task_files(folder, theme):
            warnings += loose_ends(path, repo)
            # файл проверки — команды и ожидаемые числа, а не требования
            if path.name != "CHECK.md":
                warnings += unmarked(path, repo)
    return errors, warnings


def selftest() -> int:
    """Весь путь задачи во временном репо: новая, остаток, страховка, в работу, удалить, расхождения мест."""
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
        promt = folder / "promt-demo.md"
        want(
            promt.is_file() and (folder / "demo" / ".gitkeep").is_file(),
            "new: нет промта или .gitkeep",
        )
        listed = show_list(root)
        want(
            "Показ дней" in listed[1] and listed[1].startswith("1. "),
            f"список: {listed}",
        )
        fresh = progress(root, "demo")
        want(
            fresh["current"] == 0 and not fresh["done"][4],
            f"свежая задача: шаг {fresh['current']}, готова {fresh['done'][4]}",
        )
        want(
            resolve(folder, "1")["theme"] == resolve(folder, "demo")["theme"],
            "номер и тема дали разное",
        )

        text = promt.read_text(encoding="utf-8")
        for name, body in (
            ("Что хотим", "Видеть дни рядом."),
            (
                "Кто и что должен уметь",
                "- (не согласовано) Как покупатель вижу дни.\n- (открыто) **Сколько дней**\n"
                "  - 30. Цена: мало.",
            ),
            ("Критерии приёмки", "- Дни видны, Анна: «вот так»."),
        ):
            text = re.sub(
                rf"(## {name}\n\n)<заполнить[^\n]*",
                lambda m, b=body: m.group(1) + b,
                text,
            )
        write(promt, text)
        p = progress(root, "demo")
        want(
            p["current"] == 1 and p["unagreed"] == 1 and p["open"] == 1,
            f"остаток при вопросах: {p['current']} {counts(p)}",
        )
        status = "\n".join(show_status(root, resolve(folder, "demo")))
        want(
            "шаг 2 из 5" in status
            and "⬜ 5." in status
            and "Можно остановиться" in status
            and "— (открыто) Сколько дней" in status
            and "— (не согласовано) Как покупатель вижу дни." in status,
            f"status: {status}",
        )
        # пометка в md папки задачи — тоже вопрос: требования — промт и папка
        write(
            folder / "demo" / "notes.md", "# Заметки\n\n- (открыто) Что с выходными\n"
        )
        p = progress(root, "demo")
        want(p["open"] == 2, f"пометка в папке задачи не посчитана: {counts(p)}")
        (folder / "demo" / "notes.md").unlink()
        answered = text.replace(
            "(не согласовано) Как покупатель", "Как покупатель, Анна: «вижу дни», "
        ).replace(
            "- (открыто) **Сколько дней**\n  - 30. Цена: мало.",
            "- 30 дней, выбрал «30»",
        )
        write(promt, answered)
        p = progress(root, "demo")
        want(
            p["current"] == 2 and p["unagreed"] == 0 and p["open"] == 0,
            f"остаток после ответов: {p['current']} {counts(p)}",
        )

        lines = (
            text.rstrip("\n")
            + "\n\n## Лишнее\n\n- Выдумка сессии без пометки\n- (предложено) По-старому\n"
            "- Его слова: «да»\n- Кнопка «Скачать» справа\nничего\nне нужен\n"
            "- [старое](promt-gone.md)\n"
        )
        write(promt, lines)
        warn = check(root, "demo")[1]
        want(any("Выдумка" in x for x in warn), f"страховка не поймала выдумку: {warn}")
        want(
            any("прежняя пометка" in x and "По-старому" in x for x in warn),
            f"страховка не поймала старую пометку: {warn}",
        )
        extra = (
            "вот так",
            "Его слова",
            "Сколько дней",
            "30. Цена",
            "ничего",
            "не нужен",
        )
        want(
            not any(word in x for x in warn for word in extra),
            f"лишнее в страховке: {warn}",
        )
        want(
            any("Кнопка" in x for x in warn),
            f"короткие кавычки приняты за цитату: {warn}",
        )
        want(
            any("в никуда: promt-gone.md" in x for x in warn),
            f"битая ссылка не поймана: {warn}",
        )
        want(
            any("не заполнено" in x for x in warn), f"незаполненное не показано: {warn}"
        )

        git(repo, "add", "-A")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x")
        want(
            not any("Выдумка" in x for x in check(root, "demo")[1]),
            "страховка показала строку из коммита",
        )

        new(root, "more", "Что дальше", parent="demo")
        more = folder / "promt-tobe-more.md"
        want(
            more.is_file()
            and "Что надо будет сделать" in more.read_text(encoding="utf-8"),
            "new --tobe: не короткий промт",
        )
        want(
            progress(root, "tobe-more")["current"] == 0, "короткий промт — не на шаге 1"
        )
        want(
            resolve(folder, "more")["theme"] == "tobe-more",
            "короткий промт не находится по названной теме",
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
        before = more.read_text(encoding="utf-8")
        at = len(before.split("\n")) + 1  # строка, на которую встанет первая ссылка
        write(
            more,
            before
            + "\nСм. [`promt-demo.md`](promt-demo.md#что-хотим) и [макет](demo/m.md).\n"
            "`promt-demo.md` (задача сделана) и [сайт](https://x/promt-demo.md).\n",
        )
        # своя ссылка задачи уходит вместе с ней
        write(folder / "demo" / "m.md", "[назад](../promt-demo.md)\n")
        asis = root / "md" / "ASIS" / "svc"
        asis.mkdir(parents=True)
        write(
            asis / "service.md",
            "# svc\n\nСервис. Требования — [задача](../../../../_backlog/demo/).\n"
            "И [от корня](/_backlog/promt-demo.md).\n"
            "```\n[в коде](../../../../_backlog/demo/)\n```\n",
        )
        tobe = root / "md" / "TOBE"
        tobe.mkdir(parents=True)
        write(
            tobe / "change.md",
            "# Показ дней\n\nЧто меняем.\n\nВетка: `change/demo`\n"
            "Требования: [_backlog/promt-demo.md](../../../_backlog/promt-demo.md)\n",
        )
        refs = links_to(root, resolve(folder, "demo"))
        card = f"{root.name}/md"
        want(
            len(refs) == 4
            and f"_backlog/promt-tobe-more.md:{at} — ссылка на promt-demo.md, demo/m.md"
            in refs
            and f"{card}/ASIS/svc/service.md:3 — ссылка на ../../../../_backlog/demo/"
            in refs
            and f"{card}/ASIS/svc/service.md:4 — ссылка на /_backlog/promt-demo.md"
            in refs
            and f"{card}/TOBE/change.md:6 — ссылка на ../../../_backlog/promt-demo.md"
            in refs,
            f"ссылки на задачу: {refs}",
        )
        try:
            drop(root, "demo", force=True)
            bad.append("drop удалил задачу, на которую ссылаются")
        except Fail as error:
            want(
                "--ignore-links" in str(error) and "service.md:3" in str(error),
                f"drop при ссылках: {error}",
            )
        want(
            promt.exists() and (folder / "demo").is_dir(),
            "drop при ссылках всё-таки удалил файлы",
        )
        write(promt, promt.read_text(encoding="utf-8") + "\nправка\n")
        try:
            drop(root, "demo", ignore_links=True)
            bad.append("drop потерял незакоммиченную правку")
        except Fail as error:
            want("--force" in str(error), f"drop: {error}")
        gone = drop(root, "demo", force=True, ignore_links=True)
        want(
            "остались битые ссылки (4):" in gone,
            f"drop --ignore-links не назвал оставшиеся ссылки: {gone}",
        )
        want(
            LIST_FILE not in git(repo, "diff", "--name-only").stdout,
            "drop оставил список вне индекса",
        )
        want(
            not promt.exists() and not (folder / "demo").exists(), "drop оставил файлы"
        )
        want(
            "demo" not in [x["theme"] for x in read_list(folder)[1]],
            "drop оставил раздел",
        )
        want(
            not check(root, None)[0], f"после drop расхождения: {check(root, None)[0]}"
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
        description="Бэклог: список, новая задача, остаток, проверка. Подробности —"
        " в шапке файла.",
    )
    parser.add_argument(
        "command", nargs="?", choices=("new", "status", "check", "take", "drop")
    )
    parser.add_argument("args", nargs="*")
    parser.add_argument("--tobe", metavar="РОДИТЕЛЬ", help="тема задачи-родителя")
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
    need = {"new": 2, "status": 1, "take": 2, "drop": 1}
    if a.command in need and len(a.args) != need[a.command]:
        print(f"{a.command}: нужно аргументов — {need[a.command]}", file=sys.stderr)
        return 2
    try:
        if a.command is None:
            print("\n".join(show_list(root)))
        elif a.command == "new":
            print("\n".join(new(root, a.args[0], a.args[1], a.tobe)))
        elif a.command == "status":
            print("\n".join(show_status(root, resolve(folder, a.args[0]))))
        elif a.command == "take":
            print("\n".join(take(root, a.args[0], a.args[1])))
        elif a.command == "drop":
            print("\n".join(drop(root, a.args[0], a.force, a.ignore_links)))
        else:
            errors, warnings = check(root, a.args[0] if a.args else None)
            for line in errors:
                print(f"ошибка: {line}")
            for line in warnings:
                print(f"предупреждение: {line}")
            if not errors and not warnings:
                print(
                    "Сходится: промты, папки, список; новых строк без цитаты и пометки"
                    " нет."
                )
            return 1 if errors else 0
    except Fail as error:
        print(f"ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
