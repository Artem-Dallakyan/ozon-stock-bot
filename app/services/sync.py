"""
Синхронизация товаров из Ozon в БД.

При каждом опросе берём список товаров из Ozon и делаем upsert
в таблицу products (по shop_id + sku). Так в БД всегда актуальный
список товаров, и пороги (threshold) можно менять через бота.
"""
from loguru import logger

from app.db.repository import ProductRepository


def sync_products(conn, shop_id: int, stock_items: list) -> int:
    """
    Синхронизировать товары из Ozon в таблицу products.

    stock_items — список StockItem из OzonStockProvider.get_stock_items().
    Возвращает количество обработанных товаров.
    """
    repo = ProductRepository(conn)
    count = 0

    for item in stock_items:
        # В качестве sku используем offer_id (артикул продавца) —
        # он уникален в рамках магазина и стабилен.
        repo.upsert(
            shop_id=shop_id,
            sku=item.offer_id,
            name=item.name or item.offer_id,  # если названия нет — хотя бы артикул
            threshold=14,                       # порог по умолчанию
        )
        count += 1

    logger.info(f"Синхронизировано товаров в БД: {count} (shop_id={shop_id})")
    return count
