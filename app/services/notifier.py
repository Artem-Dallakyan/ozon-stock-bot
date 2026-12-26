"""
Логика уведомлений (Notifier) + антиспам через alert_state.

Правила:
  - stock < threshold и is_alerted == 0  → уведомить (ALERT), is_alerted=1
  - stock < threshold и is_alerted == 1  → если прошло >= 24ч с последнего алерта → повторить (REMINDER)
  - stock >= threshold и is_alerted == 1 → уведомить о восстановлении (RECOVERED), is_alerted=0
  - stock >= threshold и is_alerted == 0 → ничего не делать
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from loguru import logger

from app.db.repository import AlertStateRepository

# Через сколько часов повторять напоминание, если товар всё ещё ниже порога
REMINDER_INTERVAL_HOURS = 24


@dataclass
class Alert:
    """Одно уведомление, которое надо отправить."""
    product_id: int
    sku: str
    name: str
    stock: int
    threshold: int
    kind: str = "alert"  # "alert" | "reminder" | "recovered"


class Notifier:
    def __init__(self, conn):
        self.conn = conn
        self.alert_repo = AlertStateRepository(conn)

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _is_reminder_due(self, last_alert_at: Optional[str], now: datetime) -> bool:
        """Пора ли повторять напоминание (прошло >= REMINDER_INTERVAL_HOURS)."""
        if not last_alert_at:
            return False
        try:
            last = datetime.fromisoformat(last_alert_at)
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
        except ValueError:
            return False
        return now - last >= timedelta(hours=REMINDER_INTERVAL_HOURS)

    def process(self, product: dict, stock: int) -> Optional[Alert]:
        """
        Обработать один товар. Возвращает Alert (alert/reminder/recovered) или None.
        product — запись из таблицы products (id, sku, name, threshold).
        """
        threshold = product["threshold"]
        state = self.alert_repo.get_by_product(product["id"])
        is_alerted = bool(state["is_alerted"]) if state else False
        last_alert_at = state["last_alert_at"] if state else None
        now = self._now()

        if stock < threshold:
            if not is_alerted:
                # Переход в «мало» — первый алерт
                self.alert_repo.upsert(
                    product_id=product["id"],
                    last_stock=stock,
                    is_alerted=True,
                    last_alert_at=now.isoformat(),
                )
                logger.info(f"ALERT: {product['sku']} stock={stock} < threshold={threshold}")
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=stock,
                    threshold=threshold,
                    kind="alert",
                )
            else:
                # Уже уведомляли — проверяем, не пора ли напомнить
                if self._is_reminder_due(last_alert_at, now):
                    self.alert_repo.upsert(
                        product_id=product["id"],
                        last_stock=stock,
                        is_alerted=True,
                        last_alert_at=now.isoformat(),
                    )
                    logger.info(f"REMINDER: {product['sku']} stock={stock} < threshold={threshold}")
                    return Alert(
                        product_id=product["id"],
                        sku=product["sku"],
                        name=product["name"] or product["sku"],
                        stock=stock,
                        threshold=threshold,
                        kind="reminder",
                    )
                # Иначе просто обновляем last_stock, ничего не шлём
                self.alert_repo.upsert(
                    product_id=product["id"],
                    last_stock=stock,
                    is_alerted=True,
                    last_alert_at=last_alert_at,
                )
                return None
        else:
            # stock >= threshold
            if is_alerted:
                # Товар восстановился — шлём уведомление и сбрасываем флаг
                self.alert_repo.upsert(
                    product_id=product["id"],
                    last_stock=stock,
                    is_alerted=False,
                    last_alert_at=None,
                )
                logger.info(f"RECOVERED: {product['sku']} stock={stock} >= threshold={threshold}")
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=stock,
                    threshold=threshold,
                    kind="recovered",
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