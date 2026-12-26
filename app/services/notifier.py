"""
Логика уведомлений (Notifier) + антиспам через alert_state.

Правила:
  - stock < threshold и is_alerted == 0  → уведомить, поставить is_alerted=1
  - stock < threshold и is_alerted == 1  → не уведомлять (уже сообщили)
  - stock >= threshold и is_alerted == 1 → сбросить is_alerted=0 (товар восстановился)
  - stock >= threshold и is_alerted == 0 → ничего не делать
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from loguru import logger

from app.db.repository import AlertStateRepository


@dataclass
class Alert:
    """Одно уведомление, которое надо отправить."""
    product_id: int
    sku: str
    name: str
    stock: int
    threshold: int


class Notifier:
    def __init__(self, conn):
        self.conn = conn
        self.alert_repo = AlertStateRepository(conn)

    def process(self, product: dict, stock: int) -> Optional[Alert]:
        """
        Обработать один товар. Возвращает Alert, если надо уведомить, иначе None.
        product — запись из таблицы products (id, sku, name, threshold).
        """
        threshold = product["threshold"]
        state = self.alert_repo.get_by_product(product["id"])
        is_alerted = bool(state["is_alerted"]) if state else False

        if stock < threshold:
            if not is_alerted:
                # Переход в «мало» — уведомляем
                now = datetime.now(timezone.utc).isoformat()
                self.alert_repo.upsert(
                    product_id=product["id"],
                    last_stock=stock,
                    is_alerted=True,
                    last_alert_at=now,
                )
                logger.info(f"ALERT: {product['sku']} stock={stock} < threshold={threshold}")
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=stock,
                    threshold=threshold,
                )
            else:
                # Уже уведомляли — просто обновляем last_stock
                self.alert_repo.upsert(
                    product_id=product["id"],
                    last_stock=stock,
                    is_alerted=True,
                    last_alert_at=state["last_alert_at"],
                )
                return None
        else:
            # stock >= threshold
            if is_alerted:
                # Товар восстановился — сбрасываем флаг
                logger.info(f"RESET: {product['sku']} stock={stock} >= threshold={threshold}, сброс alert")
                self.alert_repo.upsert(
                    product_id=product["id"],
                    last_stock=stock,
                    is_alerted=False,
                    last_alert_at=None,
                )
            else:
                # Всё нормально — обновляем last_stock
                self.alert_repo.upsert(
                    product_id=product["id"],
                    last_stock=stock,
                    is_alerted=False,
                    last_alert_at=None,
                )
            return None
