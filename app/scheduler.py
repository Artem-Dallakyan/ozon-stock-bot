"""Планировщик: периодический опрос Ozon и отправка уведомлений."""
from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

from app.bot.sender import send_alerts
from app.config import settings
from app.db.repository import get_connection, ShopRepository
from app.services.checker import check_shop


async def poll_once(bot: Bot) -> None:
    """Один цикл опроса: пройти по всем активным магазинам и отправить алерты."""
    conn = get_connection()
    try:
        shop_repo = ShopRepository(conn)
        shops = shop_repo.get_all_active()
        for shop in shops:
            try:
                alerts = await check_shop(conn, shop)
                if alerts and shop["owner_tg_id"]:
                    sent = await send_alerts(bot, shop["owner_tg_id"], alerts)
                    logger.info(f"Магазин {shop['id']}: отправлено {sent} алертов")
            except Exception as e:
                logger.exception(f"Ошибка при проверке магазина {shop['id']}: {e}")
    finally:
        conn.close()


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    """Создать и настроить планировщик (но не запускать)."""
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        poll_once,
        "interval",
        minutes=settings.poll_interval_minutes,
        args=[bot],
        id="poll_ozon",
        replace_existing=True,
        next_run_time=None,  # первый запуск — сразу после старта (см. main.py)
    )
    return scheduler
