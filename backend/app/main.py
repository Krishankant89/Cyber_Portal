from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.logging import configure_logging
from app.api import whatsapp, complaints, operators, health

configure_logging()

app = FastAPI(
    title="SAMARTH-AI API",
    version="1.0.0",
    docs_url="/api/docs" if settings.APP_ENV == "development" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router,     prefix="/api/v1")
app.include_router(whatsapp.router,   prefix="/api/v1/whatsapp")
app.include_router(complaints.router, prefix="/api/v1/complaints")
app.include_router(operators.router,  prefix="/api/v1/operators")