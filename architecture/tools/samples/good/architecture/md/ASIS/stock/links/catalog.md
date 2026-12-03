# stock → catalog

Вес товара, чтобы посчитать вес посылки.

Кого: [catalog](../../catalog/service.md)
Подпись: вес товара
Вход: без входа
Ожидание: ждёт ответа, предела нет; повторов нет
При отказе: задание не заводится: метод [POST /api/v1/picks](../methods/picks-create.md) отвечает 502 `CATALOG_FAILED`, а если catalog ответил, что товара нет, — 422 `UNKNOWN_PRODUCT`

## GET /api/v1/products/{product_id}/size {#size}

Метод: [GET /api/v1/products/{product_id}/size](../../catalog/methods/products-size.md)
