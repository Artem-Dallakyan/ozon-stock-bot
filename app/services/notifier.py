"""
Логика уведомлений (Notifier) + антиспам через alert_state.

Основной режим — по кластерам (idc_cluster < threshold_days).
Состояние хранится по (product_id, cluster_name), чтобы кластеры не мешали друг другу.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from loguru import logger

from app.db.repository import AlertStateRepository

REMINDER_INTERVAL_HOURS = 24


@dataclass
class Alert:
    product_id: int
    sku: str
    name: str
    stock: int
    threshold: int
    kind: str = "alert"
    cluster_name: str = ""
    days_left: Optional[float] = None
    ads_cluster: Optional[float] = None


class Notifier:
    def __init__(self, conn):
        self.conn = conn
        self.alert_repo = AlertStateRepository(conn)

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _is_reminder_due(self, last_alert_at: Optional[str], now: datetime) -> bool:
        if not last_alert_at:
            return False
        try:
            last = datetime.fromisoformat(last_alert_at)
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
        except ValueError:
            return False
        return now - last >= timedelta(hours=REMINDER_INTERVAL_HOURS)

    def process_cluster(self, product: dict, cs) -> Optional[Alert]:
        """Обработать один кластер товара (cs — ClusterStock)."""
        threshold = product["threshold"]  # дни
        cluster = cs.cluster_name
        state = self.alert_repo.get_by_product(product["id"], cluster)
        is_alerted = bool(state["is_alerted"]) if state else False
        last_alert_at = state["last_alert_at"] if state else None
        now = self._now()

        days = cs.idc_cluster
        if days is None:
            # Кластер без продаж (WAS_NO_SALES) — пропускаем
            return None

        if days < threshold:
            if not is_alerted:
                self.alert_repo.upsert(
                    product_id=product["id"],
                    cluster_name=cluster,
                    last_stock=cs.available_stock_count,
                    is_alerted=True,
                    last_alert_at=now.isoformat(),
                )
                logger.info(f"ALERT: {product['sku']} [{cluster}] days={days:.1f} < threshold={threshold}")
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=cs.available_stock_count,
                    threshold=threshold,
                    kind="alert",
                    cluster_name=cluster,
                    days_left=days,
                    ads_cluster=cs.ads_cluster,
                )
            elif self._is_reminder_due(last_alert_at, now):
                self.alert_repo.upsert(
                    product_id=product["id"],
                    cluster_name=cluster,
                    last_stock=cs.available_stock_count,
                    is_alerted=True,
                    last_alert_at=now.isoformat(),
                )
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=cs.available_stock_count,
                    threshold=threshold,
                    kind="reminder",
                    cluster_name=cluster,
                    days_left=days,
                    ads_cluster=cs.ads_cluster,
                )
            else:
                self.alert_repo.upsert(
                    product_id=product["id"],
                    cluster_name=cluster,
                    last_stock=cs.available_stock_count,
                    is_alerted=True,
                    last_alert_at=last_alert_at,
                )
                return None
        else:
            if is_alerted:
                self.alert_repo.upsert(
                    product_id=product["id"],
                    cluster_name=cluster,
                    last_stock=cs.available_stock_count,
                    is_alerted=False,
                    last_alert_at=None,
                )
                logger.info(f"RECOVERED: {product['sku']} [{cluster}] days={days:.1f}")
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=cs.available_stock_count,
                    threshold=threshold,
                    kind="recovered",
                    cluster_name=cluster,
                    days_left=days,
                    ads_cluster=cs.ads_cluster,
                )
            else:
                self.alert_repo.upsert(
                    product_id=product["id"],
                    cluster_name=cluster,
                    last_stock=cs.available_stock_count,
                    is_alerted=False,
                    last_alert_at=None,
                )
                return None

    def process(self, product: dict, stock: int) -> Optional[Alert]:
        """Fallback по остатку (если нет кластерных данных)."""
        threshold = product["threshold"]
        state = self.alert_repo.get_by_product(product["id"], "")
        is_alerted = bool(state["is_alerted"]) if state else False
        last_alert_at = state["last_alert_at"] if state else None
        now = self._now()

        if stock < threshold:
            if not is_alerted:
                self.alert_repo.upsert(
                    product_id=product["id"],
                    cluster_name="",
                    last_stock=stock,
                    is_alerted=True,
                    last_alert_at=now.isoformat(),
                )
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=stock,
                    threshold=threshold,
                    kind="alert",
                )
            return None
        else:
            if is_alerted:
                self.alert_repo.upsert(
                    product_id=product["id"],
                    cluster_name="",
                    last_stock=stock,
                    is_alerted=False,
                    last_alert_at=None,
                )
                return Alert(
                    product_id=product["id"],
                    sku=product["sku"],
                    name=product["name"] or product["sku"],
                    stock=stock,
                    threshold=threshold,
                    kind="recovered",
                )
            return None
