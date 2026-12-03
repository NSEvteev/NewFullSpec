"""Доставка ветки изменения в main: проверка ветки, PR, merge и main без переключения на старый код.

Зачем. Где сервисы берут код с диска, git switch на старый локальный main подменяет файлы старой версией: живой
сервис подхватывает старый код. А неотправленные коммиты main уезжают в PR и склеиваются при squash. Порядок
команд здесь один и проверен, поэтому ни шага не пропустить.

Кто зовёт. Скилл /dev-deliver, основная сессия — после переноса «как будет» в «как есть» (change.py land):
перенос — последний коммит ветки, PR открывается уже с ним. Из корня репо, стоя на ветке изменения change/<имя>:

  python architecture/tools/devMerge.py check
      ветка готова к PR: git fetch и чтение, файлы не меняет
  python architecture/tools/devMerge.py pr --title "<заголовок>" --body-file <файл> [--dry-run]
      push, PR, коммиты PR = коммиты ветки; печатает номер
  python architecture/tools/devMerge.py merge <номер> [--dry-run]
      squash-merge, main = origin/main, слитую ветку удалить
  python architecture/tools/devMerge.py --selftest
      самопроверка на своих временных репо
  … --root <корень карты>   другая карта: папка с project/ и md/; корень репо — папка над ней; без флага —
                            карта репо
--dry-run печатает, что будет сделано, и ничего не меняет.

Что требует check: стою на ветке вида change/<имя>; неотправленных коммитов в main нет; в ветке есть коммиты;
перенос сделан — в md/TOBE/ нет change.md (where.py); check.py — 0 ошибок; build.py --check — собранное свежо;
рабочая папка чистая (git status пуст). Называет всё, что не так, разом.

Порядок merge: gh pr merge --squash --match-head-commit <голова> (пройдёт, только если на GitHub та же голова,
что проверяли); PR должен стать MERGED; git fetch; git branch -f main origin/main; git switch main. Слитая ветка
удаляется, только если её содержимое совпало с origin/main; не совпало — пришли чужие более новые коммиты: скрипт
называет их и ветку оставляет. --delete-branch у gh не ставится: gh сначала переключается на старый локальный
main.

Что читает и пишет. Читает карту через where.py (сделан ли перенос), вывод соседних check.py и build.py --check,
git и gh. Пишет только git и GitHub: md не трогает.

Коды выхода: 0 — сделано или готово; 1 — стоп: причина в выводе, main не тронут; 2 — ошибка вызова.

Чего не делает. Не решает, что делать с чужими коммитами в ветке: называет их, решает тот, кто решает. Тело PR
не пишет. Не переносит «как будет» и не собирает страницы: только проверяет, что это сделано.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapdoc  # noqa: E402
import where  # noqa: E402

TOOLS = Path(__file__).resolve().parent
TOOL = where.TOOL  # команды в подсказках — полным путём от корня репо
SHOWN = 10  # сколько строк чужого вывода показывать в причине «стоп»
Run = Callable[..., tuple[int, str]]


def shell(cmd: list[str], cwd: Path) -> tuple[int, str]:
    res = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    return res.returncode, (res.stdout + res.stderr).strip()


class Delivery:
    def __init__(
        self,
        repo: Path,
        gh: Run | None = None,
        say: Callable[[str], None] = print,
    ):
        self.repo = repo
        self.gh_run = gh or (lambda *a: shell(["gh", *a], repo))
        self.say = say

    def git(self, *args: str) -> tuple[int, str]:
        return shell(["git", *args], self.repo)

    def out(self, *args: str) -> str:
        return self.git(*args)[1].strip()

    def tool(self, name: str, *args: str) -> tuple[int, str]:
        """Соседний инструмент карты: (код выхода, вывод)."""
        return shell([sys.executable, str(TOOLS / name), *args], self.repo)

    def landed(self, root: Path) -> bool:
        """Перенос сделан: md/TOBE/change.md нет. Состояние читает where.py."""
        try:
            state = where.read(root)
        except (mapdoc.MapError, where.StateError) as error:
            self.say(f"стоп: состояние изменения не прочитать — {error}")
            return False
        if state.change is not None:
            self.say(
                f"стоп: перенос не сделан — идёт шаг «{state.step}» изменения"
                f" «{state.title}», md/TOBE/change.md на месте: сначала"
                f" {TOOL}change.py land --yes и коммит"
            )
            return False
        self.say("перенос: сделан — md/TOBE/change.md нет")
        return True

    def map_is_clean(self, root: Path) -> bool:
        """Карта проверена и собрана: check.py — 0 ошибок, build.py --check — собранное свежо."""
        ok = True
        code, text = self.tool("check.py", "--root", str(root))
        lines = [line for line in text.splitlines() if line.strip()]
        if code:
            shown = "\n".join(lines[:SHOWN])
            self.say(f"стоп: check.py нашёл ошибки (код {code}):\n{shown}")
            ok = False
        else:
            # итог ошибок — строка «ошибок: N»; после неё check.py печатает предупреждения о словах
            last = lines[-1] if lines else "ошибок: 0"
            total = next((x for x in lines if x.startswith("ошибок: ")), last)
            self.say(f"check.py: {total}")
        code, text = self.tool("build.py", "--root", str(root), "--check")
        lines = [line for line in text.splitlines() if line.strip()]
        if code:
            shown = "\n".join(lines[-SHOWN:])
            self.say(
                f"стоп: собранное устарело или не собирается (build.py --check, код"
                f" {code}) — собрать: {TOOL}build.py и закоммитить:\n{shown}"
            )
            ok = False
        else:
            self.say(f"{lines[-1] if lines else 'build --check: собранное свежо'}")
        return ok

    def check(self, root: Path) -> bool:
        """Ветка готова к PR: стою на ветке изменения, неотправленных в main нет, коммиты названы, перенос
        сделан, карта проверена и собрана, рабочая папка чистая."""
        self.git("fetch", "origin", "--quiet")
        branch, ok = self.out("branch", "--show-current"), True
        self.say(f"ветка: {branch or 'отдельный коммит'}")
        if not branch.startswith("change/"):
            self.say("стоп: нужно стоять на ветке изменения change/<имя>")
            ok = False
        unsent = self.out("rev-list", "--count", "origin/main..main")
        self.say(f"неотправленных в main: {unsent}")
        if unsent != "0":
            self.say(
                "стоп: они уедут в PR и склеятся при squash — разобрать: "
                + self.out("log", "--oneline", "origin/main..main")
            )
            ok = False
        log = self.out(
            "log", "--format=%h %an %ad %s", "--date=short", "origin/main..HEAD"
        )
        self.say(
            "коммиты ветки — в списке только коммиты изменения:\n" + (log or "нет")
        )
        if not log:
            self.say("стоп: в ветке нет коммитов")
            ok = False
        ok = self.landed(root) and ok
        ok = self.map_is_clean(root) and ok
        dirty = [
            line for line in self.out("status", "--porcelain").splitlines() if line
        ]
        if dirty:
            shown = "\n".join(dirty[:SHOWN])
            self.say(
                f"стоп: рабочая папка не чистая — файлов {len(dirty)}: закоммитить"
                f" или убрать:\n{shown}"
            )
            ok = False
        else:
            self.say("рабочая папка: чистая")
        return ok

    def pr(self, title: str, body_file: str, dry: bool) -> int | None:
        """Push, PR, сверка коммитов PR с коммитами ветки. Номер PR или None."""
        branch = self.out("branch", "--show-current")
        if branch == "main":
            self.say("стоп: стою на main")
            return None
        if not Path(body_file).is_file():
            self.say(f"стоп: файла тела PR {body_file} нет")
            return None
        if dry:
            self.say(f"сделаю: git push -u origin {branch}")
            self.say(
                f"сделаю: gh pr create --base main --head {branch} --title «{title}»"
                f" --body-file {body_file}"
            )
            return 0
        code, text = self.git("push", "-u", "origin", branch)
        if code:
            self.say(f"стоп: push не вышел: {text[:300]}")
            return None
        code, text = self.gh_run(
            "pr",
            "create",
            "--base",
            "main",
            "--head",
            branch,
            "--title",
            title,
            "--body-file",
            body_file,
        )
        if code:
            self.say(f"стоп: PR не создан: {text[:300]}")
            return None
        found = re.search(r"/pull/(\d+)", text)
        if not found:
            self.say(f"стоп: номер PR не найден в ответе: {text[:300]}")
            return None
        num = int(found.group(1))
        code, text = self.gh_run("pr", "view", str(num), "--json", "commits")
        have = [c["oid"] for c in json.loads(text)["commits"]] if code == 0 else []
        want = self.out("log", "--reverse", "--format=%H", "origin/main..HEAD").split()
        if have != want:
            self.say(
                f"стоп: коммиты PR #{num} не совпали с коммитами ветки: в PR"
                f" {len(have)}, в ветке {len(want)}"
            )
            return None
        self.say(
            f"PR #{num}: коммитов {len(have)}, совпали с веткой. Дальше — проверки PR"
            f" и {TOOL}devMerge.py merge {num}"
        )
        return num

    def merge(self, num: int, dry: bool) -> bool:
        """Squash-merge и main без переключения на старый код."""
        branch = self.out("branch", "--show-current")
        if branch == "main" or not branch:
            self.say(
                "стоп: нужно стоять на ветке изменения, а не на"
                f" {branch or 'отдельном коммите'}"
            )
            return False
        head = self.out("rev-parse", "HEAD")
        if dry:
            self.say(
                f"сделаю: gh pr merge {num} --squash --match-head-commit {head[:9]}"
            )
            self.say(
                "сделаю: git fetch origin; git branch -f main origin/main; git switch main"
            )
            self.say(
                f"сделаю: ветку {branch} удалить, если её содержимое совпало"
                " с origin/main"
            )
            return True
        code, text = self.gh_run(
            "pr", "merge", str(num), "--squash", "--match-head-commit", head
        )
        if code:
            self.say(f"стоп: merge не вышел, main не тронут: {text[:300]}")
            return False
        code, text = self.gh_run("pr", "view", str(num), "--json", "state,mergeCommit")
        state = json.loads(text) if code == 0 else {}
        if state.get("state") != "MERGED":
            self.say(
                f"стоп: PR #{num} не слит ({state.get('state') or text[:120]}),"
                " main не тронут"
            )
            return False
        commit = (state.get("mergeCommit") or {}).get("oid", "?")[:9]
        self.say(f"PR #{num} MERGED: {commit}")
        self.git("fetch", "origin")
        same = self.git("diff", "--quiet", "HEAD", "origin/main")[0] == 0
        if not same:
            self.say(
                "в origin/main пришли ещё и чужие более новые коммиты — назвать"
                " решающему:\n" + self.out("diff", "--stat", "HEAD", "origin/main")
            )
        code, text = self.git("branch", "-f", "main", "origin/main")
        if code:
            self.say(f"стоп: main не передвинут: {text[:300]}")
            return False
        code, text = self.git("switch", "main")
        if code:
            self.say(f"стоп: на main не перешёл: {text[:300]}")
            return False
        self.say(self.out("status", "-sb").splitlines()[0])
        if same:
            self.git("branch", "-D", branch)
            code, text = self.git("push", "origin", "--delete", branch)
            gone = "" if code == 0 else f" здесь; на GitHub — нет: {text[:200]}"
            self.say(f"ветка {branch} удалена{gone}")
        else:
            self.say(
                f"ветка {branch} оставлена: её содержимое не совпало с origin/main"
            )
        return True


# Маленькая карта для самопроверки: один сервис без кода и один его документ.
SELF_MAP = {
    "architecture/project/settings.yaml": "name: Проба\n",
    "architecture/project/services.yaml": "svc: {kind: service, code: false}\n",
    "architecture/md/ASIS/svc/service.md": "# svc\n\nСервис для самопроверки.\n",
    "architecture/md/TOBE/.gitkeep": "",
}
SELF_CHANGE = (
    "# Проба\n\nЧто меняем.\n\nВетка: `change/x`\n"
    "Требования: [a.txt](../../../a.txt)\n\n## Решения\n"
)


def selftest() -> int:
    """Свои временные репо и подставной gh: чистый путь проходит, каждая порча останавливается."""
    bad: list[str] = []

    def check_that(cond: bool, what: str) -> None:
        if not cond:
            bad.append(what)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = Path(tmp).resolve()

        def git(cwd: Path, *args: str) -> str:
            code, text = shell(
                ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd
            )
            if code:
                raise RuntimeError(f"git {args}: {text}")
            return text.strip()

        def put(work: Path, rel: str, text: str) -> None:
            path = work / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")

        def commit(work: Path, message: str) -> None:
            git(work, "add", "-A")
            git(work, "commit", "-qm", message)

        def repos(name: str) -> tuple[Path, Path]:
            """Голый origin и клон с веткой change/x: в ней один коммит, карта проверена и собрана."""
            root = base / name
            root.mkdir()
            git(root, "init", "--bare", "-q", "-b", "main", "origin.git")
            git(root, "clone", "-q", "origin.git", "work")
            work = root / "work"
            git(work, "config", "user.name", "t")
            git(work, "config", "user.email", "t@t")
            git(work, "config", "core.autocrlf", "false")
            git(work, "switch", "-q", "-c", "main")
            put(work, "a.txt", "один\n")
            for rel, text in SELF_MAP.items():
                put(work, rel, text)
            code, text = shell(
                [sys.executable, str(TOOLS / "build.py"), "--root", "architecture"],
                work,
            )
            if code:
                raise RuntimeError(f"build.py на карте самопроверки: {text}")
            commit(work, "первый")
            git(work, "push", "-q", "-u", "origin", "main")
            git(work, "switch", "-q", "-c", "change/x")
            put(work, "a.txt", "два\n")
            commit(work, "изменение")
            git(work, "push", "-q", "-u", "origin", "change/x")
            return root, work

        def fake_gh(root: Path, merges: bool = True, extra: bool = False) -> Run:
            """gh, который сливает ветку squash-ем в origin; extra — там же появляется чужой новый коммит."""

            def run(*args: str) -> tuple[int, str]:
                if args[:2] == ("pr", "merge"):
                    if merges:
                        other = root / "other"
                        git(root, "clone", "-q", "origin.git", "other")
                        git(other, "merge", "-q", "--squash", "origin/change/x")
                        git(other, "-c", "user.name=t", "commit", "-qm", "слито (#7)")
                        if extra:
                            put(other, "b.txt", "чужое\n")
                            git(other, "add", "b.txt")
                            git(other, "commit", "-qm", "чужой коммит")
                        git(other, "push", "-q", "origin", "main")
                    return 0, ""
                if args[:2] == ("pr", "view") and "state,mergeCommit" in args:
                    state = "MERGED" if merges else "OPEN"
                    answer = {"state": state, "mergeCommit": {"oid": "abc123456789"}}
                    return 0, json.dumps(answer)
                return 1, "неизвестный вызов"

            return run

        said: list[str] = []

        def ready(work: Path) -> bool:
            said.clear()
            return Delivery(work, say=said.append).check(work / "architecture")

        def stopped(work: Path, word: str) -> bool:
            """check отказал и назвал причину словом word."""
            return not ready(work) and any(
                line.startswith("стоп:") and word in line for line in said
            )

        def quiet(_: str) -> None:
            return None

        root, work = repos("ok")
        check_that(ready(work), f"check: чистая ветка не прошла: {said}")
        before = git(work, "rev-parse", "main")
        check_that(
            Delivery(work, fake_gh(root), quiet).merge(7, True),
            "merge --dry-run: отказ",
        )
        check_that(
            git(work, "rev-parse", "main") == before, "merge --dry-run: main тронут"
        )
        check_that(
            Delivery(work, fake_gh(root), quiet).merge(7, False),
            "merge: чистый путь не прошёл",
        )
        check_that(
            git(work, "branch", "--show-current") == "main",
            "merge: не перешёл на main",
        )
        check_that(
            git(work, "rev-parse", "main") == git(work, "rev-parse", "origin/main"),
            "merge: main ≠ origin/main",
        )
        check_that(
            "change/x" not in git(work, "branch", "--list", "change/x"),
            "merge: ветка не удалена",
        )
        check_that(
            "change/x" not in git(work, "ls-remote", "--heads", "origin", "change/x"),
            "merge: ветка на origin не удалена",
        )

        body = base / "тело.md"
        body.write_text("тело\n", encoding="utf-8")
        root, work = repos("prdry")
        check_that(
            Delivery(work, say=quiet).pr("заголовок", str(body), True) == 0,
            "pr --dry-run: чистый путь",
        )
        check_that(
            Delivery(work, say=quiet).pr("заголовок", "нет-файла.md", True) is None,
            "pr: нет файла тела — не пойман",
        )
        git(work, "switch", "-q", "main")
        check_that(
            Delivery(work, say=quiet).pr("заголовок", str(body), True) is None,
            "pr --dry-run на main — не пойман",
        )

        root, work = repos("unsent")
        git(work, "switch", "-q", "main")
        put(work, "c.txt", "своё\n")
        commit(work, "неотправленный")
        git(work, "switch", "-q", "change/x")
        check_that(
            stopped(work, "squash"),
            f"check: неотправленный коммит main не пойман: {said}",
        )

        root, work = repos("onmain")
        git(work, "switch", "-q", "main")
        check_that(
            stopped(work, "change/<имя>"), f"check: стою на main — не пойман: {said}"
        )
        check_that(
            not Delivery(work, fake_gh(root), quiet).merge(7, False),
            "merge: стою на main — не пойман",
        )

        # порчи карты — на одном репо по очереди: каждая добавляет свою причину «стоп»
        root, work = repos("spoils")
        put(work, "d.txt", "забыто\n")
        check_that(
            stopped(work, "рабочая папка не чистая")
            and sum(line.startswith("стоп:") for line in said) == 1,
            f"check: незакоммиченный файл не пойман: {said}",
        )
        (work / "d.txt").unlink()
        put(work, "architecture/md/ASIS/svc/service.md", "# svc\n\nДругой текст.\n")
        commit(work, "md без сборки")
        check_that(
            stopped(work, "собранное устарело")
            and sum(line.startswith("стоп:") for line in said) == 1,
            f"check: несобранные страницы не пойманы: {said}",
        )
        put(work, "architecture/md/ASIS/svc/service.md", "# svc\n\n[нет](nothing.md)\n")
        commit(work, "битая ссылка")
        check_that(
            stopped(work, "check.py нашёл ошибки"),
            f"check: ошибка карты не поймана: {said}",
        )
        put(work, "architecture/md/TOBE/change.md", SELF_CHANGE)
        commit(work, "изменение не перенесено")
        check_that(
            stopped(work, "перенос не сделан"),
            f"check: change.md на месте — не пойман: {said}",
        )

        root, work = repos("notmerged")
        before = git(work, "rev-parse", "main")
        check_that(
            not Delivery(work, fake_gh(root, merges=False), quiet).merge(7, False),
            "merge: PR не слит — не пойман",
        )
        check_that(
            git(work, "rev-parse", "main") == before, "merge: PR не слит, а main тронут"
        )
        check_that(
            git(work, "branch", "--show-current") == "change/x",
            "merge: PR не слит, а ветка сменилась",
        )

        root, work = repos("foreign")
        check_that(
            Delivery(work, fake_gh(root, extra=True), quiet).merge(7, False),
            "merge: чужой коммит — отказ",
        )
        check_that(
            bool(git(work, "branch", "--list", "change/x")),
            "merge: чужой коммит, а ветка удалена",
        )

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
        prog="devMerge.py",
        description="Доставка ветки изменения в main. Подробности — в шапке файла.",
    )
    parser.add_argument("what", nargs="?", choices=("check", "pr", "merge"))
    parser.add_argument("num", nargs="?", type=int, help="номер PR — у merge")
    parser.add_argument("--title", help="заголовок PR")
    parser.add_argument("--body-file", help="файл с телом PR")
    parser.add_argument("--dry-run", action="store_true", help="только показать")
    parser.add_argument(
        "--root", help="корень карты: папка с project/ и md/; без флага — карта репо"
    )
    parser.add_argument("--selftest", action="store_true")
    a = parser.parse_args(argv)
    if a.selftest:
        return selftest()
    root = Path(a.root).resolve() if a.root else mapdoc.default_root()
    delivery = Delivery(root.parent)
    if a.what == "check":
        return 0 if delivery.check(root) else 1
    if a.what == "pr":
        if not a.title or not a.body_file:
            print("ошибка: у pr нужны --title и --body-file", file=sys.stderr)
            return 2
        return 0 if delivery.pr(a.title, a.body_file, a.dry_run) is not None else 1
    if a.what == "merge":
        if a.num is None:
            print("ошибка: у merge нужен номер PR", file=sys.stderr)
            return 2
        return 0 if delivery.merge(a.num, a.dry_run) else 1
    print("ошибка: check, pr, merge или --selftest", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
