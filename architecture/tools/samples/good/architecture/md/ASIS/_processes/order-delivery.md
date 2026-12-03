# Доставка оплаченного заказа

Оплаченный заказ собирают на складе и отправляют покупателю. delivery по расписанию берёт оплаченные заказы и передаёт их складу; кладовщик на экране сборки отмечает заказ собранным; покупатель получает письмо о том, что заказ отправлен.

Кто запускает: расписание: раз в [RUN_EVERY](../delivery/settings.md#run_every) запускает проход delivery
Чем кончается: отправление записано со статусом `sent`, задание на сборку — `picked`; покупатель получил письмо «заказ отправлен»
Работает ли сейчас: да; проверено вживую 2026-10-03 — стрелки `order`, `pick`, `done`, `mail`
Участники: расписание · [delivery](../delivery/service.md) · [orders](../orders/service.md) · [stock](../stock/service.md) · [catalog](../catalog/service.md) · провайдер: почтовый сервис · человек · [web](../web/service.md)
Группа: Доставка

## Взять заказ в работу {#take}

| id | кто → кому | что | как | вид | внутри |
|---|---|---|---|---|---|
| tick | расписание → delivery | запуск прохода доставки | [RUN_EVERY](../delivery/settings.md#run_every) | внутри сервиса | [delivery: Берёт оплаченные заказы](../delivery/processes/order-delivery.md#take) |
| order | delivery → orders | номер оплаченного заказа | [GET /api/v1/orders/{order_id}](../orders/methods/orders-get.md) | запрос | [delivery: Берёт оплаченные заказы](../delivery/processes/order-delivery.md#take) |
| pick | delivery → stock | номер заказа и его позиции | [POST /api/v1/picks](../stock/methods/picks-create.md) | запрос | [delivery: Передаёт заказ на сборку](../delivery/processes/order-delivery.md#ask-pick) · [stock: Считает вес посылки](../stock/processes/order-delivery.md#weigh) |
| weight | stock → catalog | номер товара из заказа | [GET /api/v1/products/{product_id}/size](../catalog/methods/products-size.md) | запрос | [stock: Считает вес посылки](../stock/processes/order-delivery.md#weigh) |
| task | stock → stock | задание на сборку со статусом `new` | [picks](../stock/storage/picks.md) | база | [stock: Заводит задание](../stock/processes/order-delivery.md#task) |

## Собрать на складе {#picking}

| id | кто → кому | что | как | вид | внутри |
|---|---|---|---|---|---|
| list | web → stock | какие задания ждут сборки | [GET /api/v1/picks](../stock/methods/picks-list.md) | запрос | [web: Показывает задания](../web/processes/order-delivery.md#load) |
| tasks | web → человек | задания на сборку | [/picking](../web/pages/picking.md) | человек | [web: Показывает задания](../web/processes/order-delivery.md#load) |
| picked | человек → web | «Собрано» | [/picking](../web/pages/picking.md), кнопка «Собрано» | человек | [web: Отмечает задание собранным](../web/processes/order-delivery.md#mark) |
| done | web → stock | номер собранного задания | [POST /api/v1/picks/{pick_id}/done](../stock/methods/picks-done.md) | запрос | [web: Отмечает задание собранным](../web/processes/order-delivery.md#mark) · [stock: Отмечает задание собранным](../stock/processes/order-delivery.md#done) |

## Отправить {#ship}

Идёт в первом запуске расписания после сборки: в каждом запуске delivery и берёт новые заказы, и спрашивает, что уже собрано.

| id | кто → кому | что | как | вид | внутри |
|---|---|---|---|---|---|
| ready | delivery → stock | какие задания собраны | [GET /api/v1/picks](../stock/methods/picks-list.md) | запрос | [delivery: Узнаёт, какие заказы собраны](../delivery/processes/order-delivery.md#ready) |
| mail | delivery → почтовый сервис | письмо «заказ отправлен» | [POST /v1/messages](../delivery/links/mail.md#messages) | внешний провайдер | [delivery: Пишет покупателю и отмечает отправку](../delivery/processes/order-delivery.md#send) |
| sent | delivery → delivery | статус `sent` и время отправки | [shipments.status](../delivery/storage/shipments.md#status) · [shipments.sent_at](../delivery/storage/shipments.md#sent_at) | база | [delivery: Пишет покупателю и отмечает отправку](../delivery/processes/order-delivery.md#send) |

## Связанные процессы

- оплаченный заказ даёт [«Создание заказа»](order-create.md): там orders записывает заказ и списывает за него деньги
