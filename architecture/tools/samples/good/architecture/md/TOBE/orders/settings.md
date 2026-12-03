# Настройки orders

## Настройки

### DATABASE_URL {#database_url}

Адрес своей базы Postgres.

### PAYMENTS_API_KEY {#payments_api_key}

Ключ платёжного шлюза. Есть только у orders.

### PAYMENTS_URL {#payments_url}

Адрес платёжного шлюза.

## Зашито в коде

### MAX_ITEMS {#max_items}

Значение: 50 позиций
Наибольшее число позиций в одном заказе: больше шлюз не принимает.
Код: `src/orders/orders/service.py::MAX_ITEMS`

### PAYMENTS_RETRIES {#payments_retries}

Значение: 3 попытки
Сколько всего попыток списать сумму заказа при его создании, считая первую, сразу одна за другой. Ключ повтора у всех попыток один — номер заказа, поэтому шлюз не спишет дважды. Число — решение владельца 2026-10-19.
Код: `src/orders/orders/payments.py::PAYMENTS_RETRIES`

### _PAYMENTS_TIMEOUT {#_payments_timeout}

Значение: 10 секунд
Сколько ждать ответа шлюза. Основание — замер 2026-10-01: шлюз отвечает за 2–4 с.
Код: `src/orders/orders/payments.py::_PAYMENTS_TIMEOUT`

### _SETTLE_AFTER {#_settle_after}

Значение: 40 секунд
С какого возраста заказ берёт доводка оплаты. К этому времени создание заказа заведомо закончило свои попытки — [PAYMENTS_RETRIES](settings.md#payments_retries) по [_PAYMENTS_TIMEOUT](settings.md#_payments_timeout), — поэтому доводка с ним не пересекается.
Код: `src/orders/orders/startup.py::_SETTLE_AFTER`

### _SETTLE_EVERY {#_settle_every}

Значение: 10 секунд
Через сколько после конца прошлого прохода работа [«Доводит оплату»](jobs/settle.md) начинает следующий. Число — решение владельца 2026-10-19.
Код: `src/orders/orders/startup.py::_SETTLE_EVERY`

### STALE {#stale}

Значение: 1 час
С какого возраста «новый» заказ считается брошенным; число стоит в запросе закрытия. До этого же возраста заказ берёт доводка оплаты: час — с запасом меньше суток, которые шлюз помнит ключ повтора.
Код: `src/orders/orders/startup.py::STALE`
