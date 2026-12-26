"""Форматирование сообщений для Telegram."""


def format_alert(alert) -> str:
    """Сформировать текст уведомления по одному алерту."""
    return (
        "⚠️ <b>Товар заканчивается!</b>\n\n"
        f"<b>{alert.name}</b>\n"
        f"Артикул: <code>{alert.sku}</code>\n"
        f"Остаток: <b>{alert.stock}</b> шт. (порог: {alert.threshold})\n\n"
        "Пополните запас, чтобы не потерять позиции в выдаче."
    )
