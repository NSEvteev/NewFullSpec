# Доводит оплату

Заказы, на которые шлюз не ответил при создании, orders доводит сам: снова просит шлюз списать ту же сумму с тем же ключом повтора, пока заказ не станет `paid` или `failed`. Работа нужна, потому что после ответа 202 заказ кто-то должен довести; идёт, пока работает сервис.

Когда: при старте, дальше раз в [_SETTLE_EVERY](../settings.md#_settle_every) после конца прошлого прохода
Код: `src/orders/orders/startup.py::settle_loop`

## Отбирает заказы {#select}

Берёт заказы со статусом `new` старше [_SETTLE_AFTER](../settings.md#_settle_after) и не старше [STALE](../settings.md#stale). Моложе — создание заказа ещё может пробовать шлюз; старше — заказ закроет работа [«Закрывает брошенные заказы»](close-stale.md).
Читает: [_SETTLE_AFTER](../settings.md#_settle_after) · [STALE](../settings.md#stale) · [orders.status](../storage/orders.md#status)
Код: `src/orders/orders/startup.py::settle_once`

## Просит шлюз списать ещё раз {#retry}

По одному заказу, одной попыткой на заказ за проход, просит шлюз списать сумму из заказа с ключом повтора — номером заказа. Если шлюз уже списал, он не спишет второй раз, а ответит как на первую попытку. Ответил — ставит заказу `paid` и время оплаты; отказал — `failed`; снова не ответил — заказ ждёт следующего прохода. Статус меняется, только если заказ всё ещё `new`.
Пишет: [orders.status](../storage/orders.md#status) · [orders.paid_at](../storage/orders.md#paid_at)
Зовёт: [POST /v1/charges](../links/payments.md#charges)
Код: `src/orders/orders/startup.py::settle_once` · `src/orders/orders/payments.py::charge`
