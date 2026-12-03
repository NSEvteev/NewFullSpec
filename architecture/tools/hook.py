"""Хуки Claude Code для карты: что нельзя править руками, md карты — только через Edit и Write, после правки
md — его проверка.

Зачем. Собранное (страницы html, оглавления md) и машинное (факты кода, контрольные суммы) пишут только скрипты:
правка руками исчезнет при следующей сборке или соврёт. md карты правится только Edit и Write, чтобы после каждой
правки сработала проверка этого md. Хук держит оба правила, а после правки показывает пишущему ошибки его
документа и документов, которые на него ссылаются.

Кто зовёт. Claude Code — по записям в .claude/settings.json:
  PreToolUse  Edit|Write|MultiEdit   python architecture/tools/hook.py pre-edit
  PreToolUse  Bash|PowerShell        python architecture/tools/hook.py pre-shell
  PostToolUse Edit|Write|MultiEdit   python architecture/tools/hook.py post-edit
Хук получает на вход JSON Claude Code (tool_name, tool_input, cwd) и читает его как UTF-8.

Что такое «md карты». Корень карты — папка с project/settings.yaml; хук ищет её, поднимаясь от файла. md карты —
md под <корень карты>/md/. Остальные md рядом — PROCESS.md, STANDARD.md, CLAUDE.md, шаблоны templates/, папки
tools/ и standards/ — не md карты. Проверочные карты под tools/**/samples/ — такие же карты: у каждой свой
корень, правила те же. Файл не под картой — хук молчит.

Что запрещено.
  До Edit и Write: всё под <корень карты>/html/ — страницы собирает build.py; собранные оглавления
  md/ASIS/index.md и md/ASIS/<сервис>/index.md (и любой md карты, первая строка которого — пометка сборщика
  «<!-- собрано build.py … руками не править -->»); .facts.json — факты кода вынимает extract.py; md/.sums.json —
  суммы пишет check.py --accept.
  До Bash и PowerShell: писать, удалять и переносить md карты мимо Edit и Write — перенаправление > и >> в md,
  tee, sed -i, mv, rm, cp, git checkout -- <md>, git restore <md>; в PowerShell — Set-Content, Add-Content,
  Out-File, Remove-Item, Move-Item, Copy-Item, New-Item, их сокращения и [IO.File]::Write…. Каждая часть составной
  команды (после &&, ||, ;, |) — отдельно. Скрипты карты — build.py, change.py, check.py, extract.py, live.py,
  backlog.py — разрешены, если стоят отдельной частью команды: удалить документ — change.py rm, перенести
  «как будет» в «как есть» — change.py land.
  Встроенный Python (python -c, python - <<EOF) — запись в md карты: write_text, write_bytes, open(…) с режимом
  w, a, x или +, unlink, rename, os.remove/replace/rename, shutil.move/copy/rmtree. Куда пишет, хук видит
  по тексту: путь в вызове, а у имени — по его присваиванию и циклу for (до трёх шагов). Нельзя: цель — md
  карты; цель — папка md карты, сам корень карты или маска в них (цикл for f in Path("…/md/TOBE").rglob(…)
  и запись в f, rmtree папки); цель не видна (sys.argv, input), а в тексте команды есть хоть один путь md карты —
  даже только для чтения. Можно: запись в $S, os.environ, tempfile; файл с другим расширением, хоть и под
  картой (отчёт .txt); md, которые не md карты (PROCESS.md, шаблоны, папки tools/ и standards/); чтение карты.

Что делает после Edit и Write.
  md карты — check.py --doc <этот md> на его карте (check.py лежит рядом с хуком): есть ошибки — код выхода 2
  с их текстом (так их видит Claude); ошибок нет — код 0 и молчание. Строки «сумма» (текст кода изменился или
  сумма не записана) — не ошибка правки, а список сверки документа с кодом: правку они не останавливают,
  хук называет их число и напоминает про check.py --accept. Строки «как-будет» (документ ещё не вписан в блок
  работ и подобное) — недоделанное описание изменения, а не ошибка документа: правку они тоже не останавливают,
  хук их называет; до «да» их держат check.py и ворота ready. Строки «слово» (слово из списка настроек проекта) —
  предупреждения: хук их называет, правку они не останавливают.
  md под md/ASIS/, когда идёт изменение (есть md/TOBE/change.md) и у документа есть новая версия в md/TOBE/, —
  не запрет, а строка-напоминание в дополнительном контексте: «у документа есть версия „как будет“: <путь> —
  правь и её».
  project/*.yaml — напоминание «собери страницы: python architecture/tools/build.py».

Коды выхода: 0 — можно / проверено; 2 — нельзя (до) или в md ошибки (после); ошибку разбора входа хук
не глотает — тоже 2 с сообщением.

Что читает: вход Claude Code, наличие project/settings.yaml и md/TOBE/…, первую строку md; после правки md —
вывод check.py. Ничего не пишет.

Чего не видит. Скрипт, сохранённый через Write и запущенный потом, может записать md — хук этого не заметит;
сторож на этот случай — проверка при коммите (check.py --staged, build.py --check).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
CHECK = TOOLS / "check.py"  # проверка одного документа: рядом с хуком
BUILD = "python architecture/tools/build.py"
# Начало пометки, которую build.py ставит первой строкой собранного оглавления md (build.MARK).
BUILT_MARK = "<!-- собрано build.py"
BUILT_INDEX = re.compile(r"^md/ASIS/(?:[^/]+/)?index\.md$")
MAP_SCRIPTS = re.compile(
    r"^\s*(?:\w+=\S*\s+)*(?:python3?|py)(?:\.exe)?\s+\S*tools[/\\](?:new[/\\])?"
    r"(?:build|change|check|extract|live|backlog)\.py\b"
)
SHELL_WRITE = re.compile(
    r"(?:^|\s)(?:tee|mv|rm|cp|del|sc|ac|ri|Set-Content|Add-Content|Out-File|Remove-Item"
    r"|Move-Item|Copy-Item|New-Item)\b"
    r"|sed\s+(?:-\w*i|--in-place)|git\s+(?:checkout\s+--(?=\s)|restore\b)"
    r"|\[IO\.File\]::Write",
    re.I,
)
MD_TOKEN = re.compile(r"""["']?([^\s"'<>|;&]+\.md)\b""")
INLINE_PY = re.compile(
    r"\b(?:python3?|py)(?:\.exe)?\s+(?:-[A-Za-z]+\s+)*(?:-c\b|-(?=\s|$)|<<)", re.M
)
PY_METHOD_WRITE = re.compile(r"\.(write_text|write_bytes|unlink|rename|open)\s*\(")
PY_CALL_WRITE = re.compile(
    r"(?<![\w.])(open|io\.open|codecs\.open|os\.(?:remove|unlink|replace|rename)"
    r"|shutil\.(?:move|copy\w*|rmtree))\s*\("
)
PY_PATH = re.compile(r"[^\s\"'`(),;=<>|&\[\]{}]+")
PY_NAME = re.compile(r"[A-Za-z_]\w*")
OUTSIDE = re.compile(r"environ|getenv|tempfile|gettempdir|scratchpad|\$|%TEMP%", re.I)


def map_root(path: Path) -> Path | None:
    """Корень карты, под которым лежит путь: ближайшая папка с project/settings.yaml."""
    for folder in [path, *path.parents]:
        if (folder / "project" / "settings.yaml").is_file():
            return folder
    return None


def norm(path: str, cwd: str | None) -> Path:
    p = Path(path)
    if not p.is_absolute() and cwd:
        p = Path(cwd) / p
    try:
        return p.resolve()
    except OSError:
        return p.absolute()


def built(path: Path) -> bool:
    """Первая строка файла — пометка сборщика «собрано, руками не править»."""
    try:
        with path.open(encoding="utf-8-sig", errors="replace") as file:
            return file.readline().startswith(BUILT_MARK)
    except OSError:
        return False


def classify(p: Path) -> tuple[Path | None, str, str]:
    """(корень карты, путь от корня, вид): вид — md (md карты), generated (собранное), machine (машинное),
    other."""
    root = map_root(p.parent)
    if not root:
        return None, "", "other"
    rel = p.relative_to(root).as_posix() if p.is_relative_to(root) else ""
    if not rel:
        return None, "", "other"
    if rel.startswith("html/"):
        return root, rel, "generated"
    if p.name == ".facts.json" or rel == "md/.sums.json":
        return root, rel, "machine"
    if rel.startswith("md/") and rel.endswith(".md"):
        if BUILT_INDEX.match(rel) or built(p):
            return root, rel, "generated"
        return root, rel, "md"
    return root, rel, "other"


def deny(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 2


SUM_MARK = " · сумма · "
LATER_MARK = " · как-будет · "
WORD_MARK = " · слово · "
TOTAL_MARKS = ("ошибок:", "предупреждений:")
ACCEPT = "сверь документы с кодом и прими: python architecture/tools/check.py --accept"


def context(text: str) -> None:
    """Строка в дополнительный контекст Claude после Edit или Write."""
    out = {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": text,
        }
    }
    print(json.dumps(out, ensure_ascii=False))


def pre_edit(data: dict) -> int:
    path = (data.get("tool_input") or {}).get("file_path")
    if not path:
        return 0
    _, rel, kind = classify(norm(path, data.get("cwd")))
    if kind == "generated":
        if rel.endswith(".md"):
            return deny(
                f"{rel} — оглавление собирает build.py из документов: правь документы"
                f" сервиса и процесса, затем {BUILD}"
            )
        return deny(f"{rel} — страницы собирает build.py: правится md, затем {BUILD}")
    if kind == "machine":
        if rel.endswith(".sums.json"):
            return deny(
                f"{rel} — машинный файл: суммы кода пишет"
                " python architecture/tools/check.py --accept"
            )
        return deny(
            f"{rel} — машинный файл: факты кода вынимает"
            " python architecture/tools/extract.py <сервис>"
        )
    return 0


def _args(text: str, start: int) -> list[str]:
    """Аргументы вызова от start (за «(») до парной «)» — по запятым верхнего уровня, кавычки учтены."""
    args, cur, depth, quote, i = [], [], 0, "", start
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                cur.append(text[i : i + 2])
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif ch == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    args.append("".join(cur).strip())
    return [a for a in args if a]


def _receiver(text: str, end: int) -> str:
    """Выражение перед «.метод(», которое кончается на end: имена, точки и скобки подряд —
    Path("x").with_suffix(…)."""
    i = end
    while i > 0:
        ch = text[i - 1]
        if ch in ")]":
            depth, j = 0, i - 1
            while j >= 0:
                if text[j] in ")]":
                    depth += 1
                elif text[j] in "([":
                    depth -= 1
                    if depth == 0:
                        break
                j -= 1
            if j < 0:
                break
            i = j
        elif ch.isalnum() or ch in "_.":
            i -= 1
        else:
            break
    return text[i:end]


def _writes_mode(mode: str) -> bool:
    mode = mode.split("=", 1)[-1].strip().strip("\"'")
    return bool(re.fullmatch(r"[rwxabt+]+", mode)) and bool(re.search(r"[wax+]", mode))


def _write_targets(code: str) -> list[str]:
    """Куда пишет встроенный Python: выражения путей в вызовах записи, удаления и переноса."""
    targets: list[str] = []
    for m in PY_METHOD_WRITE.finditer(code):
        name, args = m.group(1), _args(code, m.end())
        receiver = _receiver(code, m.start())
        if not receiver or receiver in ("io", "codecs", "os"):
            continue  # io.open(…) — разберёт PY_CALL_WRITE
        if name == "open":
            mode = next(
                (a for a in args if a.startswith("mode")), args[0] if args else ""
            )
            if not _writes_mode(mode):
                continue
        targets.append(receiver)
        if name == "rename":
            targets += args[:1]
    for m in PY_CALL_WRITE.finditer(code):
        name, args = m.group(1), _args(code, m.end())
        if not args:
            continue
        if name.endswith("open"):
            second = args[1] if len(args) > 1 and "=" not in args[1] else ""
            mode = next((a for a in args if a.startswith("mode")), second)
            if _writes_mode(mode):
                targets.append(args[0])
        elif name.startswith("shutil.copy"):
            targets += args[1:2]
        elif name.endswith(("replace", "rename", "move")):
            targets += args[:2]
        else:
            targets.append(args[0])
    return targets


def _resolve(code: str, expr: str) -> str:
    """expr и правые части присваиваний и циклов for его имён — до трёх шагов: куда указывает p
    в p.write_text."""
    out, todo, seen = [expr], [expr], set()
    for _ in range(3):
        found = []
        for e in todo:
            for name in PY_NAME.findall(e):
                if name in seen:
                    continue
                seen.add(name)
                n = re.escape(name)
                pattern = (
                    rf"(?:^|[;\n])\s*{n}\s*=(?!=)\s*([^;\n]+)"
                    rf"|\bfor\s+(?:\w+\s*,\s*)*{n}(?:\s*,\s*\w+)*\s+in\s+([^:\n]+)"
                )
                for m in re.finditer(pattern, code):
                    found.append(m.group(1) or m.group(2))
        out += found
        todo = found
    return "\n".join(out)


def _where(token: str, cwd: str | None) -> str:
    """md — путь md карты; map — папка md карты, сам корень карты или маска в них; иначе пусто."""
    mask = any(c in token for c in "*?")
    p = norm(re.split(r"[*?]", token)[0] or ".", cwd)
    if not mask and p.suffix:
        return (
            "md" if classify(p)[2] in ("md", "generated") and p.suffix == ".md" else ""
        )
    root = map_root(p)
    if not root:
        return ""
    rel = "" if p == root else p.relative_to(root).as_posix() + "/"
    return "map" if not rel or rel.startswith("md/") else ""


def _paths(text: str) -> list[str]:
    return [
        t
        for t in PY_PATH.findall(text)
        if ("/" in t or "\\" in t or t.endswith(".md")) and not t.startswith(("$", "%"))
    ]


def py_write_to_map(cmd: str, cwd: str | None) -> str | None:
    """Встроенный Python пишет md карты или в её папку — что и куда; иначе None. Правила — в шапке файла."""
    if not INLINE_PY.search(cmd):
        return None
    mentions_map = any(_where(t, cwd) for t in _paths(cmd))
    for target in _write_targets(cmd):
        if OUTSIDE.search(target):
            continue
        chain = _resolve(cmd, target)
        found = {t: _where(t, cwd) for t in _paths(chain)}
        md = [t for t, kind in found.items() if kind == "md"]
        if md:
            return f"пишет md карты {md[0]}"
        if OUTSIDE.search(chain):
            continue
        folder = [t for t, kind in found.items() if kind == "map"]
        if folder:
            return f"пишет в папку карты {folder[0]} ({target.strip()[:40]})"
        if not found and mentions_map:
            return f"пишет в {target.strip()[:40]} — куда, не видно, а скрипт трогает карту"
    return None


def pre_shell(data: dict) -> int:
    cmd = (data.get("tool_input") or {}).get("command") or ""
    cwd = data.get("cwd")
    way = (
        "правь md карты через Edit или Write; удалить документ —"
        " python architecture/tools/change.py rm <md>, перенести «как будет» —"
        " python architecture/tools/change.py land"
    )
    if what := py_write_to_map(cmd, cwd):
        return deny(
            f"встроенный Python {what} — мимо проверки md и с CRLF: {way}; читать карту"
            " и писать результат во временную папку — можно"
        )
    for part in re.split(r"&&|\|\||;|\|", cmd):
        if MAP_SCRIPTS.match(part):
            continue
        redirects = re.findall(r">{1,2}\s*(\S+\.md)", part)
        if not SHELL_WRITE.search(part) and not redirects:
            continue
        # только перенаправление (> файл) — пишется один файл: путь md в тексте, который дописывают, — не запись
        tokens = MD_TOKEN.findall(part) if SHELL_WRITE.search(part) else redirects
        for token in tokens:
            _, rel, kind = classify(norm(token, cwd))
            if kind in ("md", "generated") and rel.endswith(".md"):
                return deny(
                    f"«{part.strip()[:80]}» пишет md карты {rel} мимо Edit/Write — {way}"
                )
    return 0


def tobe_twin(root: Path, rel: str) -> str:
    """Версия «как будет» документа «как есть», если идёт изменение: путь от корня карты; иначе пусто."""
    if not rel.startswith("md/ASIS/"):
        return ""
    twin = "md/TOBE/" + rel.removeprefix("md/ASIS/")
    going = (root / "md" / "TOBE" / "change.md").is_file()
    return twin if going and (root / twin).is_file() else ""


def post_edit(data: dict) -> int:
    path = (data.get("tool_input") or {}).get("file_path")
    if not path:
        return 0
    root, rel, kind = classify(norm(path, data.get("cwd")))
    if root is None:
        return 0
    if rel.startswith("project/") and rel.endswith((".yaml", ".yml")):
        context(f"правлены настройки карты {rel} — собери страницы: {BUILD}")
        return 0
    if kind != "md":
        return 0
    twin = tobe_twin(root, rel)
    note = f"у документа есть версия „как будет“: {twin} — правь и её" if twin else ""
    res = subprocess.run(
        # check.py рядом с хуком: у проверочной карты своей папки инструментов нет
        [sys.executable, str(CHECK), "--root", str(root), "--doc", rel],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    lines = [x for x in res.stdout.splitlines() if x.strip()]
    # «сумма» — не ошибка правки, а список сверки документа с кодом: его закрывает check.py --accept
    sums = [x for x in lines if SUM_MARK in x]
    # «как-будет» — не ошибка самого документа, а недоделанное описание изменения (документ ещё не вписан
    # в блок работ): пока описание пишется, это ожидаемо; до «да» его держат check.py и ворота ready
    later = [x for x in lines if LATER_MARK in x]
    # «слово» — предупреждение о языке документа, а не ошибка
    words = [x for x in lines if WORD_MARK in x]
    soft = (SUM_MARK, LATER_MARK, WORD_MARK)
    rest = [
        x
        for x in lines
        if not any(mark in x for mark in soft) and not x.startswith(TOTAL_MARKS)
    ]
    wait = f"ждут сверки с кодом: {len(sums)} — {ACCEPT}" if sums else ""
    todo = "осталось в описании изменения: " + "; ".join(later) if later else ""
    lang = "слова: " + "; ".join(words) if words else ""
    if res.returncode not in (0, 1) or rest or res.stderr.strip():
        total = f"ошибок: {len(rest)}" if rest else ""
        text = "\n".join(
            x for x in (*rest, total, res.stderr.strip(), wait, todo, lang, note) if x
        )
        print(f"{rel}: проверка документа — ошибки\n{text}", file=sys.stderr)
        return 2
    said = "; ".join(x for x in (wait, todo, lang, note) if x)
    if said:
        context(f"{rel}: {said}")
    return 0


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    # вывод — в UTF-8 до первого сообщения: иначе отказ на неразобранном входе уйдёт в кодировке консоли
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        raw = sys.stdin.buffer.read().decode("utf-8")
        data = json.loads(raw) if raw.strip() else {}
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return deny(
            f"hook.py: вход не разобран ({error}) — хук не может проверить правку"
        )
    if mode == "pre-edit":
        return pre_edit(data)
    if mode == "pre-shell":
        return pre_shell(data)
    if mode == "post-edit":
        return post_edit(data)
    return deny(f"hook.py: неизвестный режим «{mode}»: pre-edit, pre-shell, post-edit")


if __name__ == "__main__":
    sys.exit(main())
