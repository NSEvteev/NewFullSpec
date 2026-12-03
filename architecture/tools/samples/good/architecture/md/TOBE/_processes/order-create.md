# Создание заказа

Покупатель оформляет корзину на экране заказов; orders записывает заказ и списывает за него деньги через платёжный шлюз, покупатель видит заказ оплаченным. Если шлюз не ответил, orders доводит оплату сам, а экран ждёт и показывает, чем она кончилась.

Кто запускает: покупатель на экране [/orders](../web/pages/orders.md): кнопка «Оформить»
Чем кончается: заказ записан со статусом `paid`; покупатель видит номер заказа, корзина пуста. Шлюз отказал — заказ `failed`, покупатель видит «оплата не прошла», корзина цела. Шлюз не ответил ни на одну попытку — заказ остаётся `new`, пока orders не доведёт оплату; покупатель видит «оплата проверяется»
Работает ли сейчас: да; проверено вживую 2026-10-01 — стрелки `submit`, `row`, `charge`
Участники: человек · [web](../web/service.md) · [orders](../orders/service.md) · провайдер: платёжный шлюз
Группа: Заказы

## Оформить заказ {#checkout}

| id | кто → кому | что | как | вид | внутри |
|---|---|---|---|---|---|
| click | человек → web | «Оформить» | [/orders](../web/pages/orders.md), кнопка «Оформить» | человек | [web: Отправляет заказ](../web/processes/order-create.md#submit) |
| submit | web → orders | почта покупателя и позиции | [POST /api/v1/orders](../orders/methods/orders-create.md) | запрос | [web: Отправляет заказ](../web/processes/order-create.md#submit) · [orders: Принимает заказ](../orders/processes/order-create.md#accept) |
| row | orders → orders | заказ со статусом `new` | [orders](../orders/storage/orders.md) | база | [orders: Записывает заказ](../orders/processes/order-create.md#row) |

## Оплатить {#pay}

| id | кто → кому | что | как | вид | внутри |
|---|---|---|---|---|---|
| charge | orders → платёжный шлюз | списать сумму заказа с ключом повтора | [POST /v1/charges](../orders/links/payments.md#charges) | внешний провайдер | [orders: Списывает деньги](../orders/processes/order-create.md#charge) |
| paid | orders → orders | статус `paid` и время оплаты; отказ — `failed` | [orders.status](../orders/storage/orders.md#status) · [orders.paid_at](../orders/storage/orders.md#paid_at) | база | [orders: Списывает деньги](../orders/processes/order-create.md#charge) |
| show | web → человек | номер заказа и статус оплаты | [/orders](../web/pages/orders.md) | человек | [web: Показывает итог](../web/processes/order-create.md#show) |

## Дождаться оплаты {#wait}

Этап идёт, только если шлюз не ответил ни на одну попытку: заказ остался `new`, покупатель видит «оплата проверяется».

| id | кто → кому | что | как | вид | внутри |
|---|---|---|---|---|---|
| settle | orders → платёжный шлюз | списать ту же сумму с тем же ключом | [POST /v1/charges](../orders/links/payments.md#charges) | внешний провайдер | [orders: Просит шлюз списать ещё раз](../orders/jobs/settle.md#retry) |
| settled | orders → orders | статус `paid` или `failed` | [orders.status](../orders/storage/orders.md#status) · [orders.paid_at](../orders/storage/orders.md#paid_at) | база | [orders: Просит шлюз списать ещё раз](../orders/jobs/settle.md#retry) |
| poll | web → orders | номер заказа | [GET /api/v1/orders/{order_id}](../orders/methods/orders-get.md) | запрос | [web: Ждёт оплату](../web/processes/order-create.md#poll) |
| status | web → человек | «оплачен» или «оплата не прошла» | [/orders](../web/pages/orders.md) | человек | [web: Показывает итог](../web/processes/order-create.md#show) |

## Связанные процессы

- оплаченный заказ забирает [«Доставка оплаченного заказа»](order-delivery.md): собирает его на складе и отправляет
