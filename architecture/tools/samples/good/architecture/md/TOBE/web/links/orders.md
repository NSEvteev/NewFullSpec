# web → orders

Оформление заказа покупателя и статус заказа, пока его оплата проверяется.

Кого: [orders](../../orders/service.md)
Подпись: заказ
Вход: без входа
Ожидание: ждёт ответа, предела нет; повторов нет
При отказе: показывает покупателю текст ошибки; корзина остаётся
Код: `src/web/src/api.ts::createOrder` · `src/web/src/api.ts::getOrder`

## POST /api/v1/orders {#orders-create}

Метод: [POST /api/v1/orders](../../orders/methods/orders-create.md)
Ожидание: ждёт ответа, предела нет; ответ может идти, пока orders пробует шлюз, — до [PAYMENTS_RETRIES](../../orders/settings.md#payments_retries) попыток по [_PAYMENTS_TIMEOUT](../../orders/settings.md#_payments_timeout); повторов нет
При отказе: ответ 502 — показывает «оплата не прошла»; другая ошибка — её текст; корзина остаётся
Код: `src/web/src/api.ts::createOrder`

## GET /api/v1/orders/{order_id} {#orders-get}

Метод: [GET /api/v1/orders/{order_id}](../../orders/methods/orders-get.md)
При отказе: ошибку не показывает: спрашивает дальше, пока не истечёт [_POLL_FOR](../settings.md#_poll_for)
Код: `src/web/src/api.ts::getOrder`
