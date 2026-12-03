# orders

Заказы: кто заказал, сумма, статус и когда оплачен. Номер заказа — `id`: его даёт база при записи, он же уникальный ключ.

Вид: таблица
Единицы:
- `amount` — доллары
Код: `src/orders/orders/models.py::Order`

## status {#status}

Не просто «оплачен или нет». `new` — записан, деньги ещё не списаны или шлюз ещё не ответил; `paid` — списаны; `failed` — оплата не прошла: шлюз отказал — при создании заказа или на доводке, — или заказ брошен: к старту сервиса он был «новым» дольше часа.
Код: `src/orders/orders/service.py::create_order` · `src/orders/orders/startup.py::settle_once` · `src/orders/orders/startup.py::on_startup`

## paid_at {#paid_at}

Хранится: момент в UTC
Означает: когда шлюз подтвердил списание; пусто — заказ не оплачен
Пример: оплачен в 15:00 по Москве — 12:00 UTC
Код: `src/orders/orders/service.py::create_order`
