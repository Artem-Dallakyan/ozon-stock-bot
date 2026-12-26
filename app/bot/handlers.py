"""
Хендлеры команд бота (админка через Telegram).

Команды:
  /start                       — приветствие и краткая справка
  /help                        — список команд
  /status                      — товары с остатками и порогами
  /threshold <sku> <число>     — изменить порог уведомления
"""
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from loguru import logger

from app.bot.filters import IsAllowedUser
from app.db.repository import (
    ProductRepository,
    ShopRepository,
    get_connection,
)

router = Router()
router.message.filter(IsAllowedUser())  # все команды — только для своих


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    """Приветствие. Показываем, что бот жив, и краткую справку."""
    await message.answer(
        "👋 <b>Ozon Stock Bot</b>\n\n"
        "Я слежу за остатками товаров на Ozon и предупреждаю, "
        "когда товар заканчивается.\n\n"
        "Команды:\n"
        "/status — остатки товаров\n"
        "/threshold &lt;артикул&gt; &lt;число&gt; — изменить порог\n"
        "/help — справка"
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Список команд."""
    await message.answer(
        "📋 <b>Команды</b>\n\n"
        "/status — показать все товары с остатками и порогами\n"
        "/threshold &lt;артикул&gt; &lt;число&gt; — установить новый порог\n"
        "   пример: <code>/threshold lkjghhgfgdgd 10</code>"
    )


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    """Показать товары магазина: остатки, пороги, состояние алертов."""
    conn = get_connection()
    try:
        shop_repo = ShopRepository(conn)
        shop = shop_repo.get_first()
        if not shop:
            await message.answer("Магазин не найден. Запусти сидер на сервере.")
            return

        product_repo = ProductRepository(conn)
        products = product_repo.get_by_shop(shop["id"])
        if not products:
            await message.answer("Товаров пока нет.")
            return

        lines = [f"📦 <b>Товары магазина «{shop['name']}»</b>\n"]
        for p in products:
            # берём последний остаток из alert_state, если есть
            state = conn.execute(
                "SELECT last_stock FROM alert_state WHERE product_id = ?",
                (p["id"],),
            ).fetchone()
            stock = state["last_stock"] if state and state["last_stock"] is not None else "—"
            name = p["name"] or p["sku"]
            lines.append(
                f"• <b>{name}</b>\n"
                f"  артикул: <code>{p['sku']}</code>\n"
                f"  остаток: {stock} | порог: {p['threshold']}"
            )

        await message.answer("\n".join(lines))
    finally:
        conn.close()


@router.message(Command("threshold"))
async def cmd_threshold(message: Message) -> None:
    """Изменить порог уведомления для товара.

    Использование: /threshold <артикул> <число>
    """
    args = (message.text or "").split(maxsplit=2)
    if len(args) < 3:
        await message.answer(
            "Использование: <code>/threshold &lt;артикул&gt; &lt;число&gt;</code>\n"
            "Пример: <code>/threshold lkjghhgfgdgd 10</code>"
        )
        return

    sku = args[1].strip()
    try:
        new_threshold = int(args[2].strip())
        if new_threshold < 0:
            raise ValueError
    except ValueError:
        await message.answer("Порог должен быть неотрицательным числом.")
        return

    conn = get_connection()
    try:
        shop_repo = ShopRepository(conn)
        shop = shop_repo.get_first()
        if not shop:
            await message.answer("Магазин не найден.")
            return

        product_repo = ProductRepository(conn)
        products = product_repo.get_by_shop(shop["id"])
        product = next((p for p in products if p["sku"] == sku), None)
        if not product:
            await message.answer(f"Товар с артикулом <code>{sku}</code> не найден.")
            return

        conn.execute(
            "UPDATE products SET threshold = ? WHERE id = ?",
            (new_threshold, product["id"]),
        )
        conn.commit()
        logger.info(f"Порог для {sku} изменён на {new_threshold}")

        await message.answer(
            f"✅ Порог для <b>{product['name'] or sku}</b> "
            f"(<code>{sku}</code>) установлен: <b>{new_threshold}</b>"
        )
    finally:
        conn.close()
