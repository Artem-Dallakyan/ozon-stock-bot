"""
Шифрование секретов (Api-Key Ozon) для хранения в БД.

Используем Fernet (симметричное шифрование из cryptography).
Ключ берётся из .env (ENCRYPTION_KEY).

Зачем: Api-Key — секрет. В БД он лежит зашифрованным,
чтобы при утечке файла БД ключи не оказались в открытом виде.
"""
from cryptography.fernet import Fernet

from app.config import settings

# Один экземпляр Fernet на всё приложение.
# Ключ должен быть 44-символьной строкой (генерируется Fernet.generate_key()).
_fernet = Fernet(settings.encryption_key.encode())


def encrypt(value: str) -> str:
    """Зашифровать строку. Возвращает строку (base64), пригодную для БД."""
    return _fernet.encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    """Расшифровать строку, полученную из encrypt()."""
    return _fernet.decrypt(token.encode()).decode()
