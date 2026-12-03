# web · Доставка оплаченного заказа

web показывает кладовщику задания на сборку и передаёт в stock, что задание собрано.

## Показывает задания {#load}

При открытии экрана и после каждой отметки берёт у stock задания со статусом `new` и показывает их списком.
Обрабатывает: [/picking](../pages/picking.md)
Зовёт: [GET /api/v1/picks](../links/stock.md#picks-list)
Код: `src/web/src/pages/PickingPage.tsx::PickingPage.load`

## Отмечает задание собранным {#mark}

По кнопке «Собрано» передаёт в stock номер задания и после ответа берёт список заново: собранное задание из него уходит.
Обрабатывает: [/picking](../pages/picking.md)
Зовёт: [POST /api/v1/picks/{pick_id}/done](../links/stock.md#picks-done)
Код: `src/web/src/pages/PickingPage.tsx::PickingPage.markPicked`
