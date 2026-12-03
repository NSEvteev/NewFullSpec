# GET /api/v1/products/{product_id}/size

Отдаёт вес одной штуки товара и размер его коробки.

Группа: Товары
Ошибки:
- 404 `PRODUCT_NOT_FOUND` — товара с таким номером нет
Доступ: без входа
Читает: [products](../storage/products.md)
