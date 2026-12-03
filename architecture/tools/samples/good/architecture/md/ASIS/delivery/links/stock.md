# delivery → stock

Сборка заказа на складе: передать заказ на сборку и узнать, что он собран.

Кого: [stock](../../stock/service.md)
Подпись: сборка заказа
Адрес: [STOCK_URL](../settings.md#stock_url)
Вход: без входа
Ожидание: ждёт ответа до [_HTTP_TIMEOUT](../settings.md#_http_timeout); повторов нет
При отказе: в этом запуске заказ дальше не идёт; следующий запуск попробует снова

## POST /api/v1/picks {#picks-create}

Метод: [POST /api/v1/picks](../../stock/methods/picks-create.md)

## GET /api/v1/picks {#picks-list}

Метод: [GET /api/v1/picks](../../stock/methods/picks-list.md)
При отказе: в этом запуске письма об отправке не уходят; следующий запуск спросит снова
