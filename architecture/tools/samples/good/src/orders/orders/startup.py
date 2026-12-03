"""Что сервис делает сам: закрывает брошенные заказы при старте и доводит оплату, на которую шлюз не ответил."""

import asyncio

from sqlalchemy import text

from orders import payments
from orders.db import engine

STALE = "UPDATE orders SET status = 'failed' WHERE status = 'new' AND created_at < now() - interval '1 hour'"
_SETTLE_EVERY = 10  # секунд после конца прошлого прохода: решение владельца 2026-10-19
_SETTLE_AFTER = 40  # секунд: создание заказа к этому времени закончило свои попытки

_PENDING = (
    "SELECT id, amount FROM orders WHERE status = 'new' "
    "AND created_at < now() - make_interval(secs => :after) "
    "AND created_at >= now() - interval '1 hour' ORDER BY created_at"
)
_SET_PAID = "UPDATE orders SET status = 'paid', paid_at = now() WHERE id = :id AND status = 'new'"
_SET_FAILED = "UPDATE orders SET status = 'failed' WHERE id = :id AND status = 'new'"


async def on_startup() -> None:
    async with engine.begin() as conn:
        await conn.execute(text(STALE))


async def settle_once() -> None:
    """Один проход доводки: заказы по одному, одна попытка на заказ; статус меняется, только если он всё ещё new."""
    async with engine.begin() as conn:
        rows = (await conn.execute(text(_PENDING), {"after": _SETTLE_AFTER})).all()
    for order_id, amount in rows:
        try:
            await payments.charge(str(order_id), float(amount), attempts=1)
        except payments.PaymentSilentError:
            continue  # снова не ответил: заказ ждёт следующего прохода
        except payments.PaymentError:
            query = _SET_FAILED
        else:
            query = _SET_PAID
        async with engine.begin() as conn:
            await conn.execute(text(query), {"id": order_id})


async def settle_loop() -> None:
    """Доводка, пока работает сервис: следующий проход — через _SETTLE_EVERY после конца прошлого."""
    while True:
        await settle_once()
        await asyncio.sleep(_SETTLE_EVERY)
