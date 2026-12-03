"""Клиент платёжного шлюза: просит списать деньги за заказ и повторяет просьбу, если шлюз не ответил."""

import httpx

from orders.config import settings

_PAYMENTS_TIMEOUT = 10  # секунд: замер 2026-10-01 — шлюз отвечает за 2–4 с
PAYMENTS_RETRIES = (
    3  # попыток подряд с одним ключом повтора: решение владельца 2026-10-19
)


class PaymentError(Exception):
    """Шлюз отказал: ответ 4xx."""


class PaymentSilentError(Exception):
    """Шлюз не ответил ни на одну попытку: деньги могли списаться."""


async def charge(order_id: str, amount: float, attempts: int = PAYMENTS_RETRIES) -> str:
    """Просит шлюз списать сумму заказа. Ключ повтора — номер заказа: получив его снова, шлюз не спишет дважды."""
    for _ in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=_PAYMENTS_TIMEOUT) as client:
                resp = await client.post(
                    f"{settings.PAYMENTS_URL}/v1/charges",
                    headers={
                        "Authorization": f"Bearer {settings.PAYMENTS_API_KEY}",
                        "Idempotency-Key": order_id,
                    },
                    json={"order_id": order_id, "amount": amount},
                )
        except httpx.TransportError:
            continue  # не ответил: истекло ожидание, не соединились, соединение оборвалось
        if resp.status_code >= 500:
            continue  # не ответил: 5xx
        if resp.status_code >= 400:
            raise PaymentError(f"шлюз отказал: {resp.status_code}")
        return resp.json()["charge_id"]
    raise PaymentSilentError(order_id)
