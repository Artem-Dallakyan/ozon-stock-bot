"""Точка входа: запуск бота + планировщика (с ретраями при обрыве Telegram)."""
import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from loguru import logger

from app.bot.handlers import router as bot_router
from app.config import settings
from app.db.repository import init_db
from app.scheduler import create_scheduler, poll_once

# Прокси для доступа к Telegram.
# Если не нужен (зарубежный VPS) — поставь None.
PROXY_URL = "socks5://127.0.0.1:1080"

# Сколько раз пробовать переподключиться при обрыве
MAX_POLL_RETRIES = 5
# Пауза между попытками (сек)
POLL_RETRY_DELAY = 5


async def main() -> None:
    # 1. Создаём таблицы, если их ещё нет
    init_db()

    # 2. Бот и диспетчер
    session = AiohttpSession(proxy=PROXY_URL) if PROXY_URL else AiohttpSession()
    bot = Bot(token=settings.bot_token, session=session)
    dp = Dispatcher()
    dp.include_router(bot_router)

    # 3. Планировщик
    scheduler = create_scheduler(bot)
    scheduler.start()

    # 4. Первый опрос — сразу при старте
    logger.info("Первый опрос Ozon...")
    await poll_once(bot)

    # 5. Дальше — по расписанию, с ретраями при обрыве
    logger.info(f"Бот запущен. Опрос каждые {settings.poll_interval_minutes} мин.")
    try:
        for attempt in range(1, MAX_POLL_RETRIES + 1):
            try:
                await dp.start_polling(bot)
                break  # вышли штатно (Ctrl+C или stop_polling)
            except Exception as e:
                logger.warning(f"Polling упал (попытка {attempt}/{MAX_POLL_RETRIES}): {e}")
                if attempt < MAX_POLL_RETRIES:
                    await asyncio.sleep(POLL_RETRY_DELAY)
                else:
                    logger.error("Все попытки polling исчерпаны, выходим.")
    finally:
        scheduler.shutdown()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
