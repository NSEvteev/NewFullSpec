# orders → платёжный шлюз

Оплата заказа. Ключ шлюза есть только у orders: другие сервисы магазина к шлюзу не ходят.

Кого: провайдер: платёжный шлюз
Подпись: оплата
Адрес: [PAYMENTS_URL](../settings.md#payments_url)
Вход: ключ [PAYMENTS_API_KEY](../settings.md#payments_api_key) в заголовке `Authorization`
Ожидание: ждёт ответа до [_PAYMENTS_TIMEOUT](../settings.md#_payments_timeout); повторов нет
При отказе: метод [POST /api/v1/orders](../methods/orders-create.md) отвечает 502 `PAYMENT_FAILED`; заказ остаётся «новым»
Проблемы: [Оплата не повторяется](../problems/no-retry.md)
Код: `src/orders/orders/payments.py::charge`

## POST /v1/charges {#charges}

Списать сумму заказа: в запросе — номер заказа и сумма, в ответе — номер списания.
Код: `src/orders/orders/payments.py::charge`
