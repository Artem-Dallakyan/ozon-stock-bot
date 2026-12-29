"""
Проверка магазина: остатки по кластерам + дни запаса (idc_cluster).

Алерт создаётся, если в каком-то кластере idc_cluster < threshold (дни).
"""
from loguru import logger

from app.db.repository import ProductRepository
from app.services.notifier import Alert, Notifier
from app.services.ozon_provider import OzonStockProvider
from app.services.sync import sync_products


async def check_shop(conn, shop: dict) -> list[Alert]:
    provider = OzonStockProvider(shop)
    stock_items = await provider.get_stock_items()

    if not stock_items:
        logger.info(f"Магазин {shop['id']}: товаров нет")
        return []

    sync_products(conn, shop["id"], stock_items)

    product_repo = ProductRepository(conn)
    products = product_repo.get_by_shop(shop["id"])
    by_sku = {p["sku"]: p for p in products}

    # SKU (числовые) для аналитики по кластерам
    skus = [int(item.sku) for item in stock_items if item.sku]
    cluster_stocks = await provider.get_cluster_stocks(skus)

    # Группируем кластерные остатки по SKU
    by_sku_clusters: dict[int, list] = {}
    for cs in cluster_stocks:
        by_sku_clusters.setdefault(cs.sku, []).append(cs)

    notifier = Notifier(conn)
    alerts: list[Alert] = []

    for item in stock_items:
        product = by_sku.get(item.offer_id)
        if not product:
            continue

        # Если есть кластерные данные — считаем по ним
        clusters = by_sku_clusters.get(int(item.sku)) if item.sku else None
        if clusters:
            for cs in clusters:
                # порог в днях (threshold в products теперь дни)
                alert = notifier.process_cluster(product, cs)
                if alert:
                    alerts.append(alert)
        else:
            # Если по товару нет кластерной аналитики — fallback на старую логику по остатку
            alert = notifier.process(product, item.stock)
            if alert:
                alerts.append(alert)

    logger.info(f"Магазин {shop['id']}: проверено {len(stock_items)} товаров, алертов: {len(alerts)}")
    return alerts
