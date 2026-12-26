"""
Проверка одного магазина: получить остатки → синхронизировать товары → Notifier.

Возвращает список Alert (что нужно отправить в Telegram).
"""
from loguru import logger

from app.db.repository import ProductRepository
from app.services.notifier import Notifier
from app.services.ozon_provider import OzonStockProvider
from app.services.sync import sync_products


async def check_shop(conn, shop: dict) -> list:
    """
    Полный цикл проверки магазина.
    Возвращает список Alert'ов, которые нужно отправить.
    """
    provider = OzonStockProvider(shop)
    stock_items = await provider.get_stock_items()

    if not stock_items:
        logger.info(f"Магазин {shop['id']}: товаров нет")
        return []

    # Синхронизируем товары в БД (upsert по offer_id)
    sync_products(conn, shop["id"], stock_items)

    # Загружаем товары из БД (с порогами)
    product_repo = ProductRepository(conn)
    products = product_repo.get_by_shop(shop["id"])
    by_sku = {p["sku"]: p for p in products}

    # Проходим по остаткам, применяем Notifier
    notifier = Notifier(conn)
    alerts = []
    for item in stock_items:
        product = by_sku.get(item.offer_id)
        if not product:
            continue
        alert = notifier.process(product, item.stock)
        if alert:
            alerts.append(alert)

    logger.info(f"Магазин {shop['id']}: проверено {len(stock_items)} товаров, алертов: {len(alerts)}")
    return alerts
