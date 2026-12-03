"""Сложение сумм: считает в центах, чтобы дробные цены не давали лишних копеек."""

from decimal import ROUND_HALF_UP, Decimal


def sum_items(items: list[dict]) -> Decimal:
    """Сумма позиций: цена на количество, округление до центов один раз — в конце."""
    total = sum(Decimal(str(i["price"])) * i["qty"] for i in items)
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
