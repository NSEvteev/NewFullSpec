# POST /api/v1/orders

Создаёт заказ и сразу списывает за него деньги.

Группа: Заказы
Ошибки:
- 422 `TOO_MANY_ITEMS` — позиций больше [MAX_ITEMS](../settings.md#max_items)
- 502 `PAYMENT_FAILED` — платёжный шлюз не ответил или отказал
Доступ: без входа
Код: `src/orders/orders/api.py::post_order`
