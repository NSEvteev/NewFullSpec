# web → stock

Задания на сборку для экрана кладовщика: взять список и отметить задание собранным.

Кого: [stock](../../stock/service.md)
Подпись: задания на сборку
Вход: без входа
Ожидание: ждёт ответа, предела нет; повторов нет
При отказе: показывает кладовщику текст ошибки под списком; список остаётся прежним
Код: `src/web/src/pages/PickingPage.tsx::PickingPage.load` · `src/web/src/pages/PickingPage.tsx::PickingPage.markPicked`

## GET /api/v1/picks {#picks-list}

Метод: [GET /api/v1/picks](../../stock/methods/picks-list.md)
Код: `src/web/src/pages/PickingPage.tsx::PickingPage.load`

## POST /api/v1/picks/{pick_id}/done {#picks-done}

Метод: [POST /api/v1/picks/{pick_id}/done](../../stock/methods/picks-done.md)
Код: `src/web/src/pages/PickingPage.tsx::PickingPage.markPicked`
