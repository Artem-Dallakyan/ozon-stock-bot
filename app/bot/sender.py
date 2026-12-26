"""Отправка уведомлений в Telegram."""
from aiogram import Bot
from loguru import logger

from app.bot.messages import format_alert


async def send_alerts(bot: Bot, chat_id: int, alerts: list) -> int:
    """
    Отправить список алертов в указанный чат.
    Возвращает количество отправленных сообщений.
    """
    sent = 0
    for alert in alerts:
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=format_alert(alert),
                parse_mode="HTML",
            )
            sent += 1
        except Exception as e:
            logger.error(f"Не удалось отправить алерт {alert.sku} в чат {chat_id}: {e}")
    return sent
