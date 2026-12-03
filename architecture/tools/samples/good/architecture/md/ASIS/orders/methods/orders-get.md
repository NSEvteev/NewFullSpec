# GET /api/v1/orders/{order_id}

Отдаёт заказ по номеру: сумму, статус и когда оплачен.

Группа: Заказы
Ошибки:
- 404 `ORDER_NOT_FOUND` — заказа с таким номером нет
Доступ: без входа
Вручную: человек командой `curl`, когда покупатель спрашивает о своём заказе
Читает: [orders](../storage/orders.md)
Код: `src/orders/orders/api.py::read_order` · `src/orders/orders/service.py::get_order`
