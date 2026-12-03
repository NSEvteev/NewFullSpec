# orders · Создание заказа

orders принимает заказ, записывает его со статусом «новый», списывает деньги через платёжный шлюз и отмечает заказ оплаченным.

## Принимает заказ {#accept}

Проверяет, что позиций не больше [MAX_ITEMS](../settings.md#max_items), и считает сумму по ценам и количеству функцией общего пакета: цены приходят в заказе.
Обрабатывает: [POST /api/v1/orders](../methods/orders-create.md)
Читает: [MAX_ITEMS](../settings.md#max_items)
Зовёт: [sum_items](../../shared-money/exports/sum-items.md)
Код: `src/orders/orders/service.py::create_order`

## Записывает заказ {#row}

Записывает заказ со статусом `new` до оплаты: если шлюз не ответит, заказ не пропадёт.
Обрабатывает: [POST /api/v1/orders](../methods/orders-create.md)
Пишет: [orders](../storage/orders.md)
Код: `src/orders/orders/service.py::create_order`

## Списывает деньги {#charge}

Просит шлюз списать сумму заказа и после ответа ставит заказу статус `paid` и время оплаты.
Обрабатывает: [POST /api/v1/orders](../methods/orders-create.md)
Пишет: [orders.status](../storage/orders.md#status) · [orders.paid_at](../storage/orders.md#paid_at)
Зовёт: [POST /v1/charges](../links/payments.md#charges)
Проблемы: [Оплата не повторяется](../problems/no-retry.md)
Код: `src/orders/orders/service.py::create_order` · `src/orders/orders/payments.py::charge`
