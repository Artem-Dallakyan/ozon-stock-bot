"""
Конфигурация приложения.

Читает переменные окружения из .env (через pydantic-settings).
Все секреты (токен бота, ключ шифрования) живут здесь, в коде их нет.
"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Все настройки проекта в одном месте."""

    # --- Telegram ---
    bot_token: str  # токен бота от @BotFather

    # --- База данных ---
    db_path: str = "./data/bot.db"  # путь к файлу SQLite

    # --- Опрос Ozon ---
    poll_interval_minutes: int = 15  # как часто опрашивать остатки

    # --- Шифрование ---
    encryption_key: str  # ключ Fernet для шифрования Api-Key в БД

    # --- Доступ к командам (на старте) ---
    allowed_tg_ids: str = ""  # TG ID через запятую, кому разрешены команды

    # --- Ozon (ВРЕМЕННО, потом перенесём в БД) ---
    ozon_client_id: str = ""
    ozon_api_key: str = ""

    # Где искать .env (в корне проекта)
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # игнорировать лишние переменные в .env
    )

    @property
    def allowed_ids_set(self) -> set[int]:
        """ALLOWED_TG_IDS как множество чисел (удобно для проверок)."""
        if not self.allowed_tg_ids.strip():
            return set()
        return {int(x.strip()) for x in self.allowed_tg_ids.split(",") if x.strip()}


# Единственный экземпляр настроек на всё приложение.
# Импортируешь settings и пользуешься: settings.bot_token и т.д.
settings = Settings()
