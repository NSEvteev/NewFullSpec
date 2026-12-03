"""Тесты symbols.py — поиска имени в файле кода и контрольной суммы его текста.

Зачем. На symbols.py стоят две проверки карты: «Код:» ведёт на существующее имя, и текст этого имени не
изменился. Разбор, который перестал находить имя или стал брать не те строки, должен быть виден сразу.

Что проверяет.
  Python: функция, класс, метод, вложенная функция, постоянная, поле класса, объявление внутри if и try,
  декораторы в тексте функции; чего именем не считает.
  TypeScript и TSX: функция, стрелочная функция и значение в const, класс с методами и полями, interface, enum,
  type, вложенные функции компонента; скобки в строках, комментариях, шаблонных строках, регулярных выражениях
  и тексте JSX разбор не сбивают.
  Сумма: не зависит от пробелов в конце строк и вида перевода строки, меняется от правки текста.
  Образец ../samples/good: каждая ссылка «Код:» документов «как есть» находится в коде образца.
  Командная строка: строки, сумма, коды выхода.

Кто пишет: вместе с правкой symbols.py. В репо тесты ничего не пишут: файлы кода — во временной папке pytest.

Как прогнать (из корня репо):  python -m pytest architecture/tools/new/tests/test_symbols.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import mapdoc  # noqa: E402
import symbols  # noqa: E402

SAMPLE = TOOLS / "samples" / "good" / "architecture"

PY = '''\
"""Модуль."""

import os

LIMIT = 50  # предел
A, B = 1, 2
name: str = "x"

if os.name == "nt":
    def windows_only():
        return 1
else:
    FALLBACK = 2

try:
    import fast
except ImportError:
    def slow():
        return 0


def plain(a, b):
    total = a + b
    return total


@decorator
@other(1)
async def decorated():
    def inner():
        def deepest():
            return 3
        return deepest
    if True:
        def in_branch():
            return 4
    return inner


class Order:
    table = "orders"
    status: str = "new"

    def save(self):
        return self.table

    class Meta:
        ordering = ["id"]

        def keys(self):
            return []
'''

TSX = """\
// @ts-nocheck — { эта скобка в комментарии
import { useState } from "react";

/* и эта } тоже */
export type CartItem = { name: string; price: number };

export interface Props {
  title: string;
  onDone: (id: string) => void;
}

export enum Status {
  New = "new",
  Paid = "paid",
}

const CART_KEY = "cart{";
const _POLL_EVERY = 2000
let counter: number = 0;
export const LABELS: Record<string, () => string> = {
  new: () => "новый }",
};

export const ask = async (id: string): Promise<{ ok: boolean }> => {
  const resp = await fetch(`/api/${id}?q=${encodeURIComponent(`a}b`)}`);
  return { ok: /^\\{ok\\}$/.test(await resp.text()) };
};

const short = (a: number) =>
  a + 1;

export function withTypes({ a, b }: { a: number; b: number }): { sum: number } {
  return { sum: a + b };
}

function over(a: string): string;
function over(a: number): number;
function over(a: any) {
  return a;
}

export default function OrdersPage({ title }: Props) {
  const [result, setResult] = useState("");

  async function submit() {
    try {
      setResult(`Заказ ${title}: ${counter}`);
    } catch (e) {
      setResult(String(e));
    }
  }

  const reset = () => {
    setResult("");
  };

  useEffect(() => {
    function tick() {
      counter += 1;
    }
    tick();
  }, []);

  return (
    <div>
      <p>Don't {result} — it's {title}</p>
      <button onClick={submit}>Оформить</button>
      <a href="http://example.com/{x">ссылка</a>
    </div>
  );
}

export class Client extends Base<{ id: string }> {
  static shared = new Client();
  private retries: number = 3;
  handlers = { open: () => {}, close: () => {} };

  constructor(
    private readonly url: string,
    timeout = 10,
  ) {
    super();
  }

  get ready(): boolean {
    return true;
  }

  async send<T>(body: T): Promise<void> {
    if (body) {
      await this.post(body);
    }
  }

  private post = async (body: unknown) => {
    return body;
  };
}

const after = 1;
"""


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def line_of(text: str, start: str, nth: int = 1) -> int:
    """Номер строки, которая начинается с start (после отступа); nth — какая по счёту."""
    seen = 0
    for number, line in enumerate(text.split("\n"), 1):
        if line.strip().startswith(start):
            seen += 1
            if seen == nth:
                return number
    raise AssertionError(start)


def span(path: Path, name: str) -> tuple[int, int] | None:
    found = symbols.find(path, name)
    return (found.start, found.end) if found else None


# ─── Python ────────────────────────────────────────────────────────────────────────────────────────


def test_python_names_and_spans(tmp_path):
    path = write(tmp_path, "mod.py", PY)
    at = lambda start, nth=1: line_of(PY, start, nth)  # noqa: E731
    assert span(path, "LIMIT") == (at("LIMIT"), at("LIMIT"))
    assert span(path, "A") == span(path, "B") == (at("A, B"), at("A, B"))
    assert span(path, "name") == (at("name:"), at("name:"))
    assert span(path, "plain") == (at("def plain"), at("return total"))
    # объявление внутри if и try стоит в том же теле
    assert span(path, "windows_only") == (at("def windows_only"), at("return 1"))
    assert span(path, "FALLBACK") == (at("FALLBACK"), at("FALLBACK"))
    assert span(path, "slow") == (at("def slow"), at("return 0"))
    # текст функции начинается с первого декоратора
    assert span(path, "decorated") == (at("@decorator"), at("return inner"))
    assert span(path, "decorated.inner") == (at("def inner"), at("return deepest"))
    assert span(path, "decorated.inner.deepest") == (
        at("def deepest"),
        at("return 3"),
    )
    assert span(path, "decorated.in_branch") == (at("def in_branch"), at("return 4"))
    assert span(path, "Order") == (at("class Order"), at("return []"))
    assert span(path, "Order.save") == (at("def save"), at("return self.table"))
    assert span(path, "Order.status") == (at("status:"), at("status:"))
    assert span(path, "Order.Meta.keys") == (at("def keys"), at("return []"))
    assert span(path, "Order.Meta.ordering") == (at("ordering"), at("ordering"))


def test_python_what_is_not_a_name(tmp_path):
    path = write(tmp_path, "mod.py", PY)
    assert symbols.find(path, "total") is None  # переменная внутри функции
    assert symbols.find(path, "plain.total") is None
    assert symbols.find(path, "inner") is None  # вложенная — только через внешнюю
    assert symbols.find(path, "save") is None
    assert symbols.find(path, "LIMIT.x") is None
    assert symbols.find(path, "os") is None  # импорт — не объявление
    assert symbols.find(path, "nope") is None
    broken = write(tmp_path, "broken.py", "def f(:\n    pass\n")
    assert symbols.find(broken, "f") is None
    assert symbols.find(broken) is not None  # целиком файл читается и без разбора
    assert symbols.names(broken) == []


def test_python_names_listing(tmp_path):
    path = write(tmp_path, "mod.py", PY)
    listed = symbols.names(path)
    assert {"LIMIT", "A", "B", "plain", "decorated.inner.deepest"} <= set(listed)
    assert {"Order.save", "Order.table", "Order.Meta.keys"} <= set(listed)
    assert "plain.total" not in listed
    assert symbols.similar(path, "plian") == ["plain"]
    assert "decorated.inner" in symbols.similar(path, "inner")
    assert symbols.similar(path, "zzzzzz") == []


# ─── TypeScript ────────────────────────────────────────────────────────────────────────────────────

HARD = """\
export const Page: React.FC<Props> = ({ title }) => {
  const onClick = useCallback(() => { go(title); }, [title]);
  return <div onClick={onClick}>{/* } */}{title && <b>it's</b>}</div>;
};

export abstract class Repo<T extends { id: string }> implements Store<T> {
  static create<U extends { id: string }>(table: string): Repo<U> {
    return new Impl<U>(table);
  }

  abstract load(id: string): Promise<T>;
}

type Shape =
  | { kind: "a" }
  | { kind: "b" };
const picked = items
  .filter((i) => i.ok)
  .map((i) => i.id)
const last = 1
"""


def test_typescript_generics_typed_arrows_and_no_semicolons(tmp_path):
    path = write(tmp_path, "hard.tsx", HARD)
    # значение с типом в объявлении; комментарий и апостроф в JSX
    assert span(path, "Page") == (1, 4)
    assert span(path, "Page.onClick") == (2, 2)
    # «{» в угловых скобках — тип, а не тело класса или метода
    assert span(path, "Repo") == (6, 12)
    assert span(path, "Repo.create") == (7, 9)
    assert span(path, "Repo.load") == (11, 11)
    # оператор на несколько строк: по знаку продолжения и по отступу
    assert span(path, "Shape") == (14, 16)
    assert span(path, "picked") == (17, 19)
    assert span(path, "last") == (20, 20)


def test_typescript_top_level(tmp_path):
    path = write(tmp_path, "page.tsx", TSX)
    at = lambda start, nth=1: line_of(TSX, start, nth)  # noqa: E731
    assert span(path, "CartItem") == (at("export type CartItem"),) * 2
    assert span(path, "Props") == (at("export interface Props"), at("}", 1))
    assert span(path, "Status") == (at("export enum Status"), at("}", 2))
    # скобка в строке и конец оператора без «;»
    assert span(path, "CART_KEY") == (at("const CART_KEY"),) * 2
    assert span(path, "_POLL_EVERY") == (at("const _POLL_EVERY"),) * 2
    assert span(path, "counter") == (at("let counter"),) * 2
    assert span(path, "LABELS") == (at("export const LABELS"), at("};", 1))
    # стрелочная функция: шаблонная строка в шаблонной строке и регулярное выражение со скобками
    assert span(path, "ask") == (at("export const ask"), at("};", 2))
    assert span(path, "short") == (at("const short"), at("a + 1;"))
    # тело — после типа-объекта в подписи
    assert span(path, "withTypes") == (
        at("export function withTypes"),
        at("return { sum") + 1,
    )
    assert span(path, "after") == (at("const after"),) * 2
    assert symbols.find(path, "submit") is None  # вложенная — только через компонент
    assert symbols.find(path, "nope") is None


def test_typescript_component_and_nested(tmp_path):
    path = write(tmp_path, "page.tsx", TSX)
    at = lambda start, nth=1: line_of(TSX, start, nth)  # noqa: E731
    first = at("export default function OrdersPage")
    last = at("export class Client") - 2
    # апостроф и скобка в тексте JSX и в строке разбор не сбивают
    assert span(path, "OrdersPage") == (first, last)
    assert span(path, "OrdersPage.submit") == (
        at("async function submit"),
        at("const reset") - 2,
    )
    assert span(path, "OrdersPage.reset") == (at("const reset"), at("const reset") + 2)
    # функция внутри вызова useEffect — тоже вложенная в компонент
    assert span(path, "OrdersPage.tick") == (at("function tick"), at("tick();") - 1)
    assert span(path, "OrdersPage.result") is None  # разбор массива — не имя
    assert symbols.find(path, "OrdersPage.submit.nope") is None


def test_typescript_class_members(tmp_path):
    path = write(tmp_path, "page.tsx", TSX)
    at = lambda start, nth=1: line_of(TSX, start, nth)  # noqa: E731
    assert span(path, "Client") == (at("export class Client"), at("const after") - 2)
    assert span(path, "Client.shared") == (at("static shared"),) * 2
    assert span(path, "Client.retries") == (at("private retries"),) * 2
    assert span(path, "Client.handlers") == (at("handlers ="),) * 2
    assert span(path, "Client.constructor") == (
        at("constructor("),
        at("super();") + 1,
    )
    assert span(path, "Client.ready") == (at("get ready"), at("get ready") + 2)
    assert span(path, "Client.send") == (at("async send"), at("async send") + 4)
    assert span(path, "Client.post") == (at("private post"), at("private post") + 2)
    # параметр конструктора и оператор внутри метода — не поля класса
    assert symbols.find(path, "Client.url") is None
    assert symbols.find(path, "Client.timeout") is None


def test_typescript_names_listing(tmp_path):
    path = write(tmp_path, "page.tsx", TSX)
    listed = set(symbols.names(path))
    assert {"CartItem", "Props", "Status", "CART_KEY", "ask", "OrdersPage"} <= listed
    assert {"OrdersPage.submit", "OrdersPage.reset", "Client.send"} <= listed
    assert "submit" not in listed
    assert "OrdersPage.submit" in symbols.similar(path, "OrdersPage.sumbit")


def test_typescript_overloads_and_plain_js(tmp_path):
    path = write(tmp_path, "page.tsx", TSX)
    first = line_of(TSX, "function over(a: string)")
    # у перегрузок берётся первое объявление
    assert span(path, "over") == (first, first)
    js = "function a() {\n  return 1\n}\nconst b = () => {\n  return a()\n}\nconst c = 3\n"
    plain = write(tmp_path, "lib.mjs", js)
    assert span(plain, "a") == (1, 3)
    assert span(plain, "b") == (4, 6)
    assert span(plain, "c") == (7, 7)


# ─── сумма и файл целиком ──────────────────────────────────────────────────────────────────────────


def test_checksum_ignores_line_ends_and_moves(tmp_path):
    body = "def f():\n    return 1\n"
    one = write(tmp_path, "one.py", body)
    two = tmp_path / "two.py"
    two.write_bytes(b"X = 0\r\n\r\n\r\ndef f():   \r\n    return 1\r\n")
    three = write(tmp_path, "three.py", "def f():\n    return 2\n")
    assert symbols.find(one, "f").sum == symbols.find(two, "f").sum
    assert symbols.find(one, "f").sum != symbols.find(three, "f").sum
    assert symbols.find(two, "f").start == 4
    assert len(symbols.find(one, "f").sum) == 16
    assert symbols.checksum("a  \n\n") == symbols.checksum("\na")


def test_whole_file_and_unknown_language(tmp_path):
    path = write(tmp_path, "mod.py", PY)
    whole = symbols.find(path)
    assert (whole.name, whole.start, whole.whole) == ("", 1, True)
    assert whole.end == len(PY.splitlines())
    assert whole.sum == symbols.checksum(PY)
    # язык неизвестен — имя искать нечем: файл целиком
    config = write(tmp_path, "app.yaml", "key: 1\nother: 2\n")
    found = symbols.find(config, "key")
    assert (found.whole, found.start, found.end) == (True, 1, 2)
    assert symbols.names(config) == []
    assert symbols.find(tmp_path / "nope.py", "f") is None
    assert symbols.find(tmp_path / "nope.py") is None
    empty = write(tmp_path, "empty.py", "")
    assert (symbols.find(empty).start, symbols.find(empty).end) == (1, 1)


# ─── образец ───────────────────────────────────────────────────────────────────────────────────────


def test_sample_code_refs_resolve():
    model = mapdoc.load(SAMPLE)
    found = mapdoc.code_refs(model)
    assert len(found) >= 40
    for doc, _, ref in found:
        symbol = symbols.find(model.repo / ref.path, ref.name)
        assert symbol is not None, (doc.rel, ref.path, ref.name)
        assert symbol.whole == (not ref.name), (doc.rel, ref.path, ref.name)
    page = model.repo / "src/web/src/pages/OrdersPage.tsx"
    assert span(page, "OrdersPage.submit") == (12, 20)
    assert span(page, "CART_KEY") == (5, 5)
    service = model.repo / "src/orders/orders/service.py"
    assert span(service, "create_order") == (12, 23)
    assert span(service, "MAX_ITEMS") == (9, 9)
    assert symbols.find(model.repo / "src/orders/orders/db.py").whole


# ─── командная строка ──────────────────────────────────────────────────────────────────────────────


def test_cli(capsys):
    root = ["--root", str(SAMPLE)]
    assert symbols.main([*root, "src/orders/orders/service.py::create_order"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "src/orders/orders/service.py::create_order"
    assert out[1] == "строки: 12–23"
    assert out[2].startswith("сумма: ") and len(out[2]) == len("сумма: ") + 16
    assert symbols.main([*root, "src/orders/orders/db.py"]) == 0
    assert "строки: 1–" in capsys.readouterr().out
    assert symbols.main([*root, "src/orders/orders/service.py::create_ordr"]) == 1
    err = capsys.readouterr().err
    assert "имени create_ordr нет" in err and "похожие: create_order" in err
    assert symbols.main([*root, "src/orders/nope.py::f"]) == 1
    assert "файла нет: src/orders/nope.py" in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        symbols.main([])
    assert stop.value.code == 2
