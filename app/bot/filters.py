"""
Фильтр доступа: пускает к командам только пользователей из ALLOWED_TG_IDS.

Зачем: бот может быть найден случайным человеком. Whitelist защищает
управление (смену порогов, просмотр товаров) от посторонних.
"""
from aiogram.filters import BaseFilter
from aiogram.types import Message

from app.config import settings


class IsAllowedUser(BaseFilter):
    """Пропускает сообщение, только если tg_id в ALLOWED_TG_IDS."""

    async def __call__(self, message: Message) -> bool:
        return message.from_user.id in settings.allowed_ids_set
