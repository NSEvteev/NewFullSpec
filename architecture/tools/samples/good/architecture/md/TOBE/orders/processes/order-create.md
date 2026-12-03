# orders · Создание заказа

orders принимает заказ, записывает его со статусом «новый», списывает деньги через платёжный шлюз и отмечает заказ оплаченным; если шлюз не ответил, заказ остаётся «новым» до доводки оплаты.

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

Просит шлюз списать сумму заказа — ту же, что записана в заказ, до центов, — с ключом повтора, номером заказа; сколько раз и когда повторяет, если шлюз не ответил, — в [связи со шлюзом](../links/payments.md). Ответил — ставит заказу статус `paid` и время оплаты; отказал — `failed`; не ответил ни на одну попытку — заказ остаётся `new`: его доведёт работа [«Доводит оплату»](../jobs/settle.md).
Обрабатывает: [POST /api/v1/orders](../methods/orders-create.md)
Читает: [PAYMENTS_RETRIES](../settings.md#payments_retries)
Пишет: [orders.status](../storage/orders.md#status) · [orders.paid_at](../storage/orders.md#paid_at)
Зовёт: [POST /v1/charges](../links/payments.md#charges)
Код: `src/orders/orders/service.py::create_order` · `src/orders/orders/payments.py::charge`
