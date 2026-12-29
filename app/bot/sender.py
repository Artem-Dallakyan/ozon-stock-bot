"""Отправка уведомлений в Telegram (группировка алертов в одно сообщение)."""
from aiogram import Bot
from loguru import logger

from app.bot.messages import format_alerts_grouped, format_alert


async def send_alerts(bot: Bot, chat_id: int, alerts: list) -> int:
    """
    Отправить алерты в чат.
    - Алерты (kind='alert') группируются в одно сообщение.
    - Reminder и recovered отправляются отдельными сообщениями (их обычно мало).
    Возвращает количество отправленных сообщений.
    """
    if not alerts:
        return 0

    grouped = [a for a in alerts if a.kind == "alert"]
    singles = [a for a in alerts if a.kind != "alert"]
    sent = 0

    if grouped:
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=format_alerts_grouped(grouped),
                parse_mode="HTML",
            )
            sent += 1
        except Exception as e:
            logger.error(f"Не удалось отправить группу алертов в чат {chat_id}: {e}")

    for a in singles:
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=format_alert(a),
                parse_mode="HTML",
            )
            sent += 1
        except Exception as e:
            logger.error(f"Не удалось отправить алерт {a.sku} в чат {chat_id}: {e}")

    return sent
