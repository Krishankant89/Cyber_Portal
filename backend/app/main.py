from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.core.config import settings
from app.core.limiter import limiter
from app.core.logging import configure_logging
from app.api import whatsapp, complaints, operators, health
from app.middleware.security_headers import SecurityHeadersMiddleware

configure_logging()

app = FastAPI(
    title="SAMARTH-AI API",
    version="1.0.0",
    docs_url="/api/docs" if settings.APP_ENV == "development" else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(health.router,     prefix="/api/v1")
app.include_router(whatsapp.router,   prefix="/api/v1/whatsapp")
app.include_router(complaints.router, prefix="/api/v1/complaints")
app.include_router(operators.router,  prefix="/api/v1/operators")