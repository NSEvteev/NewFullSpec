# web → orders

Оформление заказа покупателя.

Кого: [orders](../../orders/service.md)
Подпись: заказ
Вход: без входа
Ожидание: ждёт ответа, предела нет; повторов нет
При отказе: показывает покупателю текст ошибки; корзина остаётся
Код: `src/web/src/api.ts::createOrder`

## POST /api/v1/orders {#orders-create}

Метод: [POST /api/v1/orders](../../orders/methods/orders-create.md)
Код: `src/web/src/api.ts::createOrder`
