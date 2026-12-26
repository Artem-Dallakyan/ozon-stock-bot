"""Проверка полного цикла: Ozon → sync → Notifier (без отправки в TG)."""
import asyncio
from app.db.repository import get_connection, ShopRepository
from app.services.checker import check_shop


async def main():
    conn = get_connection()
    shop = ShopRepository(conn).get_first()
    if not shop:
        print("Магазин не найден — запусти сидер")
        return

    alerts = await check_shop(conn, shop)
    print(f"Алертов: {len(alerts)}")
    for a in alerts:
        print(f"  ⚠️ {a.name} ({a.sku}): остаток {a.stock} < порог {a.threshold}")


if __name__ == "__main__":
    asyncio.run(main())
