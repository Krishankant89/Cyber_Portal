from cryptography.fernet import Fernet, InvalidToken
from app.core.logging import logger


def _load_fernet() -> Fernet:
    """Load Fernet from the dedicated PII_ENCRYPTION_KEY setting."""
    from app.core.config import settings

    key = settings.PII_ENCRYPTION_KEY.encode()
    try:
        return Fernet(key)
    except Exception as exc:
        raise RuntimeError(
            "PII_ENCRYPTION_KEY is not a valid Fernet key. Generate one with: "
            'python -c "from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"'
        ) from exc


def encrypt(value: str) -> str:
    """Encrypt a PII string and return a Fernet token."""
    if not value:
        return value
    return _load_fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    """Decrypt a Fernet token; raise rather than return invalid ciphertext."""
    if not value:
        return value
    try:
        return _load_fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        logger.error(
            "pii_decryption_failed",
            hint="possible key mismatch or corruption",
        )
        raise ValueError("PII decryption failed — invalid token or wrong key") from exc
    except Exception as exc:
        logger.error("pii_decryption_error", error=type(exc).__name__)
        raise ValueError(f"PII decryption error: {type(exc).__name__}") from exc


def decrypt_or_legacy(value: str) -> str:
    """Handle pre-encryption plaintext records during migration."""
    if not value:
        return value
    if value.startswith("gAAAAA"):
        return decrypt(value)
    logger.warning("pii_legacy_plaintext_detected", hint="run encryption migration")
    return value