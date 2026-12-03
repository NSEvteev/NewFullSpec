# web · Создание заказа

web отправляет корзину покупателя в orders и показывает итог: номер заказа и статус.

## Отправляет заказ {#submit}

По кнопке «Оформить» отправляет в orders почту покупателя и позиции корзины.
Обрабатывает: [/orders](../pages/orders.md)
Читает: [cart](../storage/cart.md)
Зовёт: [POST /api/v1/orders](../links/orders.md#orders-create)
Код: `src/web/src/pages/OrdersPage.tsx::OrdersPage.submit` · `src/web/src/api.ts::createOrder`

## Показывает итог {#show}

Показывает номер заказа и статус и очищает корзину; при ошибке показывает её текст, корзина остаётся.
Обрабатывает: [/orders](../pages/orders.md)
Пишет: [cart](../storage/cart.md)
Код: `src/web/src/pages/OrdersPage.tsx::OrdersPage.submit`
