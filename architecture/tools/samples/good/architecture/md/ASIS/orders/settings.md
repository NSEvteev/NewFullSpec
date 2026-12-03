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

### _PAYMENTS_TIMEOUT {#_payments_timeout}

Значение: 10 секунд
Сколько ждать ответа шлюза. Основание — замер 2026-10-01: шлюз отвечает за 2–4 с.
Код: `src/orders/orders/payments.py::_PAYMENTS_TIMEOUT`

### STALE {#stale}

Значение: 1 час
С какого возраста «новый» заказ считается брошенным; число стоит в запросе закрытия.
Код: `src/orders/orders/startup.py::STALE`
