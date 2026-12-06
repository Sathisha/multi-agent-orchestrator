"""
Encryption at rest for stored credentials (e.g. LLM provider API keys).

Values are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) and stored as
``enc:v1:<token>``. The key comes from SECURITY_ENCRYPTION_KEY (a Fernet key,
generate one with ``python -c "from cryptography.fernet import Fernet;
print(Fernet.generate_key().decode())"``). If that is unset, a key is derived
from SECURITY_SECRET_KEY, so changing the JWT secret then also makes stored
credentials unreadable: set SECURITY_ENCRYPTION_KEY in any real deployment.

Values without the prefix are treated as legacy plaintext and returned as is,
so rows written before encryption keep working until the migration (or the
next save) encrypts them.
"""

import base64
import hashlib
import logging
from functools import lru_cache
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

logger = logging.getLogger(__name__)

PREFIX = "enc:v1:"


def _derive_key(secret: str) -> bytes:
    digest = hashlib.sha256(("credential-encryption:" + secret).encode()).digest()
    return base64.urlsafe_b64encode(digest)


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    from shared.config.settings import get_settings

    security = get_settings().security
    if security.encryption_key:
        return Fernet(security.encryption_key.encode())
    return Fernet(_derive_key(security.secret_key))


def is_encrypted(value: Optional[str]) -> bool:
    return bool(value) and value.startswith(PREFIX)


def encrypt_secret(value: Optional[str]) -> Optional[str]:
    if value is None or value == "" or is_encrypted(value):
        return value
    return PREFIX + _fernet().encrypt(value.encode()).decode()


def encrypt_always(value: str) -> str:
    """Encrypt ``value`` even if it already looks encrypted.

    Use this for values a user typed, so a pasted ``enc:v1:...`` string is
    stored as text and never decrypted as someone else's token.
    """
    return PREFIX + _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: Optional[str]) -> Optional[str]:
    if not is_encrypted(value):
        return value
    try:
        return _fernet().decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        logger.error(
            "Could not decrypt a stored credential: SECURITY_ENCRYPTION_KEY "
            "(or SECURITY_SECRET_KEY, if no encryption key is set) has changed. "
            "Re-enter the credential."
        )
        return None


class EncryptedString(TypeDecorator):
    """A text column that is encrypted in the database and plain in Python."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt_secret(value)

    def process_result_value(self, value, dialect):
        return decrypt_secret(value)
