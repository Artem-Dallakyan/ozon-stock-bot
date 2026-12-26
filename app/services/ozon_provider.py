"""
Провайдер остатков Ozon (FBO).

Получает список товаров магазина и их остатки на складах FBO.
Использует официальные методы Seller API:
  - POST /v3/product/list                          — список товаров
  - POST /v3/product/info/list                     — названия товаров
  - POST /v1/product/info/stocks-by-warehouse/fbo  — остатки FBO по складам

Авторизация: заголовки Client-Id и Api-Key (без OAuth).
Лимиты: до 50 запросов/сек на Client-Id; держим паузу между запросами.
"""
import asyncio
from dataclasses import dataclass
from typing import Optional

import httpx
from loguru import logger

from app.crypto import decrypt

# Базовый URL Seller API (без завершающего слэша)
OZON_BASE_URL = "https://api-seller.ozon.ru"

# Пауза между запросами к API (сек). Ozon допускает до 50/сек,
# но безопаснее держать запас — другие интеграции могут делить лимит.
REQUEST_DELAY = 0.2


@dataclass
class StockItem:
    """Остаток одного товара (суммарно по всем складам FBO)."""
    offer_id: str          # артикул продавца
    product_id: int        # внутренний ID Ozon
    sku: Optional[int]     # SKU карточки (может отсутствовать)
    name: str              # название товара
    stock: int             # доступно к продаже (present - reserved)
    reserved: int          # зарезервировано покупателями


class OzonStockProvider:
    """
    Провайдер остатков для одного магазина.

    Принимает shop (запись из БД) — берёт оттуда ozon_client_id и
    зашифрованный ozon_api_key, расшифровывает его.
    """

    def __init__(self, shop: dict):
        self.client_id = shop["ozon_client_id"]
        self.api_key = decrypt(shop["ozon_api_key"])

    def _headers(self) -> dict:
        """Заголовки авторизации для всех запросов к Seller API."""
        return {
            "Client-Id": self.client_id,
            "Api-Key": self.api_key,
            "Content-Type": "application/json",
        }

    async def _post(self, path: str, payload: dict) -> dict:
        """POST-запрос к Seller API с обработкой ошибок и паузой."""
        url = f"{OZON_BASE_URL}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=self._headers(), json=payload)
            await asyncio.sleep(REQUEST_DELAY)

            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", "1"))
                logger.warning(f"Ozon 429 на {path}, ждём {retry_after}с")
                await asyncio.sleep(retry_after)
                response = await client.post(url, headers=self._headers(), json=payload)

            # Логируем тело ошибки — по нему видно, что именно не понравилось Ozon
            if response.status_code >= 400:
                logger.error(f"Ozon {response.status_code} на {path}: {response.text}")

            response.raise_for_status()
            return response.json()

    async def get_products(self) -> list[dict]:
        """
        Получить все товары магазина через /v3/product/list,
        затем дозаполнить названия через /v3/product/info/list.

        Возвращает список словарей с полями: offer_id, product_id, sku, name.
        """
        products: list[dict] = []
        last_id = ""

        # 1. Список товаров (offer_id, product_id, sku) — постранично
        while True:
            payload = {
                "filter": {"visibility": "ALL"},
                "last_id": last_id,
                "limit": 1000,
            }
            data = await self._post("/v3/product/list", payload)
            result = data.get("result", {})
            items = result.get("items", [])
            if not items:
                break

            for item in items:
                products.append({
                    "offer_id": item.get("offer_id", ""),
                    "product_id": item.get("product_id", 0),
                    "sku": item.get("sku"),
                    "name": "",  # заполним ниже
                })

            if len(items) < 1000:
                break
            last_id = str(result.get("last_id", ""))
            if not last_id:
                break

        if not products:
            logger.info("Получено товаров: 0")
            return []

        # 2. Названия через /v3/product/info/list (по product_id, до 1000 за раз)
        product_ids = [p["product_id"] for p in products if p["product_id"]]
        names_by_id: dict[int, str] = {}

        for i in range(0, len(product_ids), 1000):
            chunk = product_ids[i:i + 1000]
            info_data = await self._post(
                "/v3/product/info/list",
                {"product_id": [str(pid) for pid in chunk]},
            )
            for item in info_data.get("items", []):
                pid = item.get("id") or item.get("product_id")
                if pid:
                    names_by_id[int(pid)] = item.get("name", "")

        for p in products:
            p["name"] = names_by_id.get(p["product_id"], "")

        logger.info(f"Получено товаров: {len(products)}")
        return products

    async def get_fbo_stocks(self, offer_ids: list[str]) -> dict[str, StockItem]:
        """
        Получить остатки FBO для списка offer_id.

        Возвращает словарь {offer_id: StockItem} с суммарным stock по всем складам.
        """
        aggregated: dict[str, StockItem] = {}
        cursor = ""

        while True:
            payload = {
                "offer_ids": offer_ids,
                "limit": 1000,
                "cursor": cursor,
            }
            data = await self._post("/v1/product/info/stocks-by-warehouse/fbo", payload)

            items = data.get("products", [])
            if not items:
                break

            for item in items:
                offer_id = item.get("offer_id", "")
                present = int(item.get("present", 0))
                reserved = int(item.get("reserved", 0))
                free = present - reserved

                if offer_id not in aggregated:
                    aggregated[offer_id] = StockItem(
                        offer_id=offer_id,
                        product_id=item.get("product_id", 0),
                        sku=item.get("sku"),
                        name="",  # заполним из get_products
                        stock=0,
                        reserved=0,
                    )
                aggregated[offer_id].stock += free
                aggregated[offer_id].reserved += reserved

            if not data.get("has_next", False):
                break
            cursor = data.get("cursor", "")
            if not cursor:
                break

        logger.info(f"Получено остатков FBO для {len(aggregated)} товаров")
        return aggregated

    async def get_stock_items(self) -> list[StockItem]:
        """
        Полный цикл: список товаров + остатки FBO, объединённые в StockItem.
        Это основной метод, который будет вызывать Notifier/планировщик.
        """
        products = await self.get_products()
        if not products:
            return []

        offer_ids = [p["offer_id"] for p in products]
        stocks = await self.get_fbo_stocks(offer_ids)

        result: list[StockItem] = []
        for p in products:
            offer_id = p["offer_id"]
            if offer_id in stocks:
                item = stocks[offer_id]
                item.name = p["name"]
                result.append(item)
            else:
                result.append(StockItem(
                    offer_id=offer_id,
                    product_id=p["product_id"],
                    sku=p["sku"],
                    name=p["name"],
                    stock=0,
                    reserved=0,
                ))

        return result
