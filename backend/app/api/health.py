from fastapi import APIRouter
from app.core.config import settings

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health():
    return {"status": "ok", "service": "samarth-ai"}


@router.get("/security-info")
async def security_info():
    """Report configured security features without exposing secret values."""
    return {
        "features": {
            "pii_encryption": True,
            "pii_scheme": "Fernet (AES-128-CBC + HMAC-SHA256)",
            "rate_limiting": True,
            "rate_limit_storage": "in-memory (upgrade to Redis for multi-worker)",
            "webhook_signature_verify": settings.APP_ENV == "production",
            "security_headers": True,
            "audit_logging": True,
            "prompt_injection_defence": "delimiter-based + regex filter",
            "jwt_auth": True,
            "timing_safe_login": True,
            "message_deduplication": True,
        },
        "environment": settings.APP_ENV,
        "note": "webhook_signature_verify is enforced in production only",
    }