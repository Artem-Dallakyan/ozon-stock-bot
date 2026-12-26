-- Схема БД для Ozon Stock Bot
-- SQLite. Все таблицы с комментариями.

-- Продавцы/магазины. Сейчас одна запись (папин магазин),
-- но структура готова к multi-user.
CREATE TABLE IF NOT EXISTS shops (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL,              -- "Папин магазин"
    ozon_client_id      TEXT,                       -- Client-Id из ЛК Ozon
    ozon_api_key        TEXT,                       -- Api-Key (зашифрован через Fernet)
    api_key_expires_at  TEXT,                       -- дата истечения ключа (ISO), пока NULL
    owner_tg_id         INTEGER,                    -- кому слать уведомления
    is_active           INTEGER NOT NULL DEFAULT 1, -- включён ли мониторинг
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Товары, привязанные к магазину.
CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id     INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    sku         TEXT NOT NULL,                      -- Ozon SKU
    name        TEXT,                               -- название товара
    threshold   INTEGER NOT NULL DEFAULT 5,         -- порог уведомления (остаток < threshold)
    is_active   INTEGER NOT NULL DEFAULT 1,         -- отслеживать ли товар
    UNIQUE(shop_id, sku)
);

-- Состояние уведомлений (антиспам).
-- Одна строка на товар: помним, какой был остаток и слали ли уже алерт.
CREATE TABLE IF NOT EXISTS alert_state (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id    INTEGER NOT NULL UNIQUE REFERENCES products(id) ON DELETE CASCADE,
    last_stock    INTEGER,                          -- последний известный остаток
    is_alerted    INTEGER NOT NULL DEFAULT 0,       -- 1 = уже уведомили о низком остатке
    last_alert_at TEXT                              -- когда последний раз слали (ISO)
);

-- Пользователи Telegram (для multi-user потом; сейчас не используется).
CREATE TABLE IF NOT EXISTS users (
    tg_id       INTEGER PRIMARY KEY,
    username    TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Индексы для частых запросов
CREATE INDEX IF NOT EXISTS idx_products_shop ON products(shop_id);
CREATE INDEX IF NOT EXISTS idx_alert_product ON alert_state(product_id);
