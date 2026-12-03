# web · Создание заказа

web отправляет корзину покупателя в orders, показывает номер заказа и статус оплаты, а если оплата ещё проверяется — ждёт её и не даёт оформить заказ второй раз.

## Отправляет заказ {#submit}

По кнопке «Оформить» отправляет в orders почту покупателя и позиции корзины. С нажатия кнопка недоступна, пока заказ не оплачен и не получил отказ: второе нажатие создало бы заказ с новым номером, то есть с новым ключом повтора, и шлюз списал бы дважды.
Обрабатывает: [/orders](../pages/orders.md)
Читает: [cart](../storage/cart.md)
Зовёт: [POST /api/v1/orders](../links/orders.md#orders-create)
Код: `src/web/src/pages/OrdersPage.tsx::OrdersPage.submit` · `src/web/src/api.ts::createOrder`

## Показывает итог {#show}

По каждому ответу orders — на оформление и на вопрос о статусе — показывает номер заказа и статус. `paid` — «оплачен»: очищает корзину. `failed` и ответ 502 — «оплата не прошла»: корзина остаётся. `new` — «оплата проверяется», а когда ожидание кончилось — «оплата ещё проверяется — откройте страницу позже»: корзина остаётся. На `paid` и `failed` стирает номер заказа из памяти браузера и снова даёт нажать «Оформить». Другая ошибка оформления — её текст, корзина остаётся.
Обрабатывает: [/orders](../pages/orders.md)
Пишет: [cart](../storage/cart.md) · [pending-order](../storage/pending-order.md)
Код: `src/web/src/pages/OrdersPage.tsx::OrdersPage.show`

## Ждёт оплату {#poll}

Пока заказ `new`, запоминает его номер в памяти браузера и спрашивает у orders статус: первый раз через [_POLL_EVERY](../settings.md#_poll_every) после ответа на оформление, дальше — через столько же после прошлого ответа, не дольше [_POLL_FOR](../settings.md#_poll_for) от ответа на оформление. Статус в ответе смотрит одинаково при 201 и 202. Открытие экрана с номером в памяти браузера — показывает статус этого заказа и ждёт так же. Уход с экрана останавливает вопросы.
Обрабатывает: [/orders](../pages/orders.md)
Читает: [_POLL_EVERY](../settings.md#_poll_every) · [_POLL_FOR](../settings.md#_poll_for) · [pending-order](../storage/pending-order.md)
Пишет: [pending-order](../storage/pending-order.md)
Зовёт: [GET /api/v1/orders/{order_id}](../links/orders.md#orders-get)
Код: `src/web/src/pages/OrdersPage.tsx::OrdersPage.poll` · `src/web/src/api.ts::getOrder`
