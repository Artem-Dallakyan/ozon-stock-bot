"""
Провайдер остатков Ozon (FBO) + аналитика по кластерам.

Методы:
  - /v3/product/list                               — список товаров
  - /v3/product/info/list                          — названия товаров
  - /v1/product/info/stocks-by-warehouse/fbo       — остатки FBO по складам (для текущего мониторинга)
  - /v1/analytics/stocks                           — остатки и дни запаса (idc) по кластерам

Авторизация: заголовки Client-Id и Api-Key.
"""
import asyncio
from dataclasses import dataclass
from typing import Optional

import httpx
from loguru import logger

from app.crypto import decrypt

OZON_BASE_URL = "https://api-seller.ozon.ru"
REQUEST_DELAY = 0.2


@dataclass
class StockItem:
    """Остаток одного товара (суммарно по всем складам FBO)."""
    offer_id: str
    product_id: int
    sku: Optional[int]
    name: str
    stock: int
    reserved: int


@dataclass
class ClusterStock:
    """Остаток товара в разрезе кластера (из /v1/analytics/stocks)."""
    sku: int
    cluster_name: str
    available_stock_count: int
    idc_cluster: float          # на сколько дней хватит остатка в кластере
    ads_cluster: float          # среднесуточные продажи в кластере


class OzonStockProvider:
    def __init__(self, shop: dict):
        self.client_id = shop["ozon_client_id"]
        self.api_key = decrypt(shop["ozon_api_key"])

    def _headers(self) -> dict:
        return {
            "Client-Id": self.client_id,
            "Api-Key": self.api_key,
            "Content-Type": "application/json",
        }

    async def _post(self, path: str, payload: dict) -> dict:
        url = f"{OZON_BASE_URL}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=self._headers(), json=payload)
            await asyncio.sleep(REQUEST_DELAY)

            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", "1"))
                logger.warning(f"Ozon 429 на {path}, ждём {retry_after}с")
                await asyncio.sleep(retry_after)
                response = await client.post(url, headers=self._headers(), json=payload)

            if response.status_code >= 400:
                logger.error(f"Ozon {response.status_code} на {path}: {response.text}")

            response.raise_for_status()
            return response.json()

    async def get_products(self) -> list[dict]:
        """Список товаров + названия."""
        products: list[dict] = []
        last_id = ""

        while True:
            payload = {"filter": {"visibility": "ALL"}, "last_id": last_id, "limit": 1000}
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
                    "name": "",
                })

            if len(items) < 1000:
                break
            last_id = str(result.get("last_id", ""))
            if not last_id:
                break

        if not products:
            logger.info("Получено товаров: 0")
            return []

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
        """Остатки FBO по складам (суммарно)."""
        aggregated: dict[str, StockItem] = {}
        cursor = ""

        while True:
            payload = {"offer_ids": offer_ids, "limit": 1000, "cursor": cursor}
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
                        name="",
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

    async def get_cluster_stocks(self, skus: list[int]) -> list[ClusterStock]:
        """
        Остатки и дни запаса (idc) в разрезе кластеров через /v1/analytics/stocks.

        Ozon возвращает список по складам (сотни строк на товар). Мы группируем
        по (sku, cluster_name): суммируем available_stock_count, берём idc_cluster
        и ads_cluster (они одинаковы в пределах кластера).
        """
        aggregated: dict[tuple[int, str], ClusterStock] = {}
        if not skus:
            return []

        for i in range(0, len(skus), 100):
            chunk = skus[i:i + 100]
            payload = {"skus": [str(s) for s in chunk]}
            data = await self._post("/v1/analytics/stocks", payload)

            items = data.get("items") or data.get("result") or []
            for item in items:
                sku = item.get("sku")
                cluster_name = item.get("cluster_name", "")
                if not sku or not cluster_name:
                    continue

                idc = item.get("idc_cluster")
                ads = item.get("ads_cluster")
                stock = int(item.get("available_stock_count", 0) or 0)

                key = (int(sku), cluster_name)
                if key not in aggregated:
                    aggregated[key] = ClusterStock(
                        sku=int(sku),
                        cluster_name=cluster_name,
                        available_stock_count=0,
                        idc_cluster=float(idc) if idc is not None else None,
                        ads_cluster=float(ads) if ads is not None else 0.0,
                    )
                aggregated[key].available_stock_count += stock

        result = list(aggregated.values())
        logger.info(f"Получено кластерных остатков: {len(result)}")
        return result

    async def get_stock_items(self) -> list[StockItem]:
        """Полный цикл: товары + остатки FBO."""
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
