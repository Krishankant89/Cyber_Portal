from pydantic_settings import BaseSettings, SettingsConfigDict
import platform
import sys

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_ENV: str = "development"
    SECRET_KEY: str
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    OPENAI_API_KEY: str

    WHATSAPP_VERIFY_TOKEN: str
    WHATSAPP_ACCESS_TOKEN: str
    WHATSAPP_PHONE_NUMBER_ID: str

    DATABASE_URL: str
    REDIS_URL: str = "redis://redis:6379/0"

    R2_ACCOUNT_ID: str
    R2_ACCESS_KEY_ID: str
    R2_SECRET_ACCESS_KEY: str
    R2_BUCKET_NAME: str = "samarth-audio"

    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480
    PII_ENCRYPTION_KEY: str
    META_APP_SECRET: str = "placeholder_meta_app_secret"

settings = Settings()

def _validate_settings():
    """Fail fast if critical security settings are missing in production."""
    if settings.APP_ENV == "production":
        if settings.SECRET_KEY == "dev-secret-key-32-characters-long!":
            print("FATAL: SECRET_KEY must be changed in production", file=sys.stderr)
            sys.exit(1)
        if settings.JWT_SECRET == "dev-jwt-secret-32-characters-long!":
            print("FATAL: JWT_SECRET must be changed in production", file=sys.stderr)
            sys.exit(1)
        if settings.META_APP_SECRET == "placeholder_meta_app_secret":
            print("FATAL: META_APP_SECRET must be set in production", file=sys.stderr)
            sys.exit(1)


_validate_settings()

if platform.system() == "Windows" and settings.REDIS_URL.startswith("redis://redis"):
    settings.REDIS_URL = settings.REDIS_URL.replace(
        "redis://redis",
        "redis://localhost",
        1,
    )