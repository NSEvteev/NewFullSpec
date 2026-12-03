# Создание заказа

Покупатель оформляет корзину на экране заказов; orders записывает заказ и списывает за него деньги через платёжный шлюз, покупатель видит заказ оплаченным.

Кто запускает: покупатель на экране [/orders](../web/pages/orders.md): кнопка «Оформить»
Чем кончается: заказ записан со статусом `paid`; покупатель видит номер заказа, корзина пуста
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
| charge | orders → платёжный шлюз | списать сумму заказа | [POST /v1/charges](../orders/links/payments.md#charges) | внешний провайдер | [orders: Списывает деньги](../orders/processes/order-create.md#charge) |
| paid | orders → orders | статус `paid` и время оплаты | [orders.status](../orders/storage/orders.md#status) · [orders.paid_at](../orders/storage/orders.md#paid_at) | база | [orders: Списывает деньги](../orders/processes/order-create.md#charge) |
| show | web → человек | номер заказа и статус | [/orders](../web/pages/orders.md) | человек | [web: Показывает итог](../web/processes/order-create.md#show) |

## Связанные процессы

- оплаченный заказ забирает [«Доставка оплаченного заказа»](order-delivery.md): собирает его на складе и отправляет
