"""
Слой доступа к БД (репозитории).

Правило: хендлеры и сервисы НЕ пишут SQL напрямую — только через эти классы.
"""
import sqlite3
from pathlib import Path
from typing import Optional

from app.config import settings


def get_connection() -> sqlite3.Connection:
    """Открыть соединение с БД. Создаёт папку data/, если её нет."""
    db_path = Path(settings.db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Создать таблицы из schema.sql (если их ещё нет)."""
    schema_path = Path(__file__).parent / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")
    with get_connection() as conn:
        conn.executescript(schema_sql)


class ShopRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def create(self, name: str, ozon_client_id: str, ozon_api_key: str,
               owner_tg_id: int, api_key_expires_at: Optional[str] = None) -> int:
        cur = self.conn.execute(
            """INSERT INTO shops (name, ozon_client_id, ozon_api_key,
                                   owner_tg_id, api_key_expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (name, ozon_client_id, ozon_api_key, owner_tg_id, api_key_expires_at),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_by_id(self, shop_id: int) -> Optional[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM shops WHERE id = ?", (shop_id,)
        ).fetchone()

    def get_all_active(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM shops WHERE is_active = 1"
        ).fetchall()

    def get_first(self) -> Optional[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM shops ORDER BY id LIMIT 1"
        ).fetchone()


class ProductRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def upsert(self, shop_id: int, sku: str, name: Optional[str] = None,
               threshold: int = 14) -> int:
        existing = self.conn.execute(
            "SELECT id FROM products WHERE shop_id = ? AND sku = ?",
            (shop_id, sku),
        ).fetchone()
        if existing:
            if name is not None:
                self.conn.execute(
                    "UPDATE products SET name = ? WHERE id = ?",
                    (name, existing["id"]),
                )
                self.conn.commit()
            return existing["id"]
        cur = self.conn.execute(
            """INSERT INTO products (shop_id, sku, name, threshold)
               VALUES (?, ?, ?, ?)""",
            (shop_id, sku, name, threshold),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_by_shop(self, shop_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM products WHERE shop_id = ? AND is_active = 1",
            (shop_id,),
        ).fetchall()


class AlertStateRepository:
    """CRUD для alert_state. Состояние — по (product_id, cluster_name)."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def get_by_product(self, product_id: int, cluster_name: str = "") -> Optional[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM alert_state WHERE product_id = ? AND cluster_name = ?",
            (product_id, cluster_name),
        ).fetchone()

    def upsert(self, product_id: int, cluster_name: str, last_stock: int,
               is_alerted: bool, last_alert_at: Optional[str] = None) -> None:
        self.conn.execute(
            """INSERT INTO alert_state (product_id, cluster_name, last_stock, is_alerted, last_alert_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(product_id, cluster_name) DO UPDATE SET
                   last_stock = excluded.last_stock,
                   is_alerted = excluded.is_alerted,
                   last_alert_at = excluded.last_alert_at""",
            (product_id, cluster_name, last_stock, int(is_alerted), last_alert_at),
        )
        self.conn.commit()
