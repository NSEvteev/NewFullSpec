# Закрывает брошенные заказы

При старте сервиса заказы, которые были «новыми» дольше, чем [STALE](../settings.md#stale), получают статус `failed`: оплата по ним уже не придёт.

Когда: при старте
Читает: [STALE](../settings.md#stale)
Пишет: [orders.status](../storage/orders.md#status)
Проблемы: [Оплата не повторяется](../problems/no-retry.md)
Код: `src/orders/orders/startup.py::on_startup`
