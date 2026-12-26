"""Тесты на антиспам Notifier (без Telegram, только БД)."""
import sqlite3
from pathlib import Path

import pytest

from app.db.repository import AlertStateRepository, ProductRepository, ShopRepository
from app.services.notifier import Notifier


@pytest.fixture
def conn(tmp_path):
    """Отдельная БД в tmp — чтобы не трогать рабочую."""
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    schema = (Path(__file__).parent.parent / "app" / "db" / "schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema)
    yield conn
    conn.close()


def test_alert_created_on_threshold_crossing(conn):
    shop_id = ShopRepository(conn).create("Test", "1", "enc", 123)
    product_id = ProductRepository(conn).upsert(shop_id, "SKU1", "Товар 1", threshold=5)
    product = ProductRepository(conn).get_by_shop(shop_id)[0]

    notifier = Notifier(conn)
    alert = notifier.process(product, stock=3)
    assert alert is not None
    assert alert.stock == 3

    state = AlertStateRepository(conn).get_by_product(product_id)
    assert state["is_alerted"] == 1


def test_no_alert_when_still_below(conn):
    shop_id = ShopRepository(conn).create("Test", "1", "enc", 123)
    ProductRepository(conn).upsert(shop_id, "SKU1", "Товар 1", threshold=5)
    product = ProductRepository(conn).get_by_shop(shop_id)[0]

    notifier = Notifier(conn)
    notifier.process(product, stock=3)
    alert2 = notifier.process(product, stock=2)
    assert alert2 is None


def test_alert_reset_on_recovery(conn):
    shop_id = ShopRepository(conn).create("Test", "1", "enc", 123)
    ProductRepository(conn).upsert(shop_id, "SKU1", "Товар 1", threshold=5)
    product = ProductRepository(conn).get_by_shop(shop_id)[0]

    notifier = Notifier(conn)
    notifier.process(product, stock=3)
    notifier.process(product, stock=10)

    state = AlertStateRepository(conn).get_by_product(product["id"])
    assert state["is_alerted"] == 0


def test_alert_again_after_recovery(conn):
    shop_id = ShopRepository(conn).create("Test", "1", "enc", 123)
    ProductRepository(conn).upsert(shop_id, "SKU1", "Товар 1", threshold=5)
    product = ProductRepository(conn).get_by_shop(shop_id)[0]

    notifier = Notifier(conn)
    notifier.process(product, stock=3)
    notifier.process(product, stock=10)
    alert = notifier.process(product, stock=1)
    assert alert is not None
