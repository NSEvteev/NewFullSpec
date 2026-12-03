# delivery → orders

Оплаченный заказ, чтобы передать его на сборку и знать, кому потом писать.

Кого: [orders](../../orders/service.md)
Подпись: оплаченный заказ
Адрес: [ORDERS_URL](../settings.md#orders_url)
Вход: без входа
Ожидание: ждёт ответа до [_HTTP_TIMEOUT](../settings.md#_http_timeout); повторов нет
При отказе: заказ в этом запуске пропускается; следующий запуск возьмёт его снова

## GET /api/v1/orders/{order_id} {#orders-get}

Метод: [GET /api/v1/orders/{order_id}](../../orders/methods/orders-get.md)
