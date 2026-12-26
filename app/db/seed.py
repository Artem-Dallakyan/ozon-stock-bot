"""
Сидер: заполняет БД начальными данными — папиным магазином.

Берёт OZON_CLIENT_ID и OZON_API_KEY из .env (ВРЕМЕННО — потом они
будут вводиться через бота/регистрацию), шифрует Api-Key и кладёт
в таблицу shops. Также создаёт запись в users для owner_tg_id.

Запуск: python -m app.db.seed
"""
import asyncio

from app.config import settings
from app.crypto import encrypt
from app.db.repository import get_connection, init_db, ShopRepository


def seed() -> None:
    """Создать таблицы и добавить папин магазин, если его ещё нет."""
    init_db()

    with get_connection() as conn:
        shop_repo = ShopRepository(conn)

        # Если магазин уже есть — ничего не делаем (идемпотентность)
        if shop_repo.get_first() is not None:
            print("БД уже инициализирована, магазин существует. Пропускаем.")
            return

        # Берём ID папы из ALLOWED_TG_IDS (первый в списке) — временно.
        # Позже будет отдельное поле/команда.
        owner_id = None
        if settings.allowed_tg_ids.strip():
            owner_id = int(settings.allowed_tg_ids.split(",")[0].strip())

        if not settings.ozon_client_id or not settings.ozon_api_key:
            print("ОШИБКА: OZON_CLIENT_ID или OZON_API_KEY не заданы в .env")
            return

        if owner_id is None:
            print("ОШИБКА: ALLOWED_TG_IDS пуст — некому слать уведомления")
            return

        # Шифруем Api-Key перед записью в БД
        encrypted_key = encrypt(settings.ozon_api_key)

        shop_id = shop_repo.create(
            name="Папин магазин",
            ozon_client_id=settings.ozon_client_id,
            ozon_api_key=encrypted_key,
            owner_tg_id=owner_id,
        )
        print(f"Создан магазин id={shop_id}, owner_tg_id={owner_id}")
        print("Api-Key зашифрован и сохранён в БД.")


if __name__ == "__main__":
    seed()
