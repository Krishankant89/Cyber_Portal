# Phase 1 — Project Scaffold, Database Schema & Docker Compose

## Goals
- Bootstrap FastAPI backend with project structure
- Define all PostgreSQL tables via SQLAlchemy ORM
- Write Alembic migrations
- Spin up full local stack with Docker Compose (FastAPI + PostgreSQL + Redis + Nginx)

---

## 1.1 — FastAPI Project Scaffold

### `backend/requirements.txt`
```
fastapi==0.111.0
uvicorn[standard]==0.30.1
sqlalchemy[asyncio]==2.0.30
asyncpg==0.29.0
alembic==1.13.1
pydantic==2.7.1
pydantic-settings==2.3.1
celery==5.4.0
redis==5.0.4
python-multipart==0.0.9
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
httpx==0.27.0
openai==1.35.0
boto3==1.34.144
Pillow==10.3.0
prometheus-fastapi-instrumentator==7.0.0
structlog==24.2.0
```

### `backend/app/core/config.py`
```python
from pydantic_settings import BaseSettings, SettingsConfigDict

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

settings = Settings()
```

### `backend/app/core/logging.py`
```python
import structlog

def configure_logging():
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.stdlib.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.BoundLogger,
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )

logger = structlog.get_logger()
```

### `backend/app/main.py`
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.logging import configure_logging
from app.api import whatsapp, complaints, operators, health
from app.db.session import engine
from app.models import Base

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

app.include_router(health.router, prefix="/api/v1")
app.include_router(whatsapp.router, prefix="/api/v1/whatsapp")
app.include_router(complaints.router, prefix="/api/v1/complaints")
app.include_router(operators.router, prefix="/api/v1/operators")

@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
```

---

## 1.2 — Database Schema

### `backend/app/models/__init__.py`
```python
from app.db.base import Base
from app.models.complaint import Complaint
from app.models.operator import Operator
from app.models.audit_log import AuditLog
from app.models.session import WhatsAppSession
```

### `backend/app/models/complaint.py`
```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
import enum

class ComplaintStatus(str, enum.Enum):
    RECEIVED       = "received"       # WhatsApp message received
    TRANSCRIBING   = "transcribing"   # Whisper processing audio
    FORMALISING    = "formalising"    # GPT-4o generating complaint
    PENDING_REVIEW = "pending_review" # Waiting for operator
    ESCALATED      = "escalated"      # Sent to 1930 / bank
    RESOLVED       = "resolved"
    REJECTED       = "rejected"

class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Victim info (from WhatsApp)
    victim_phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    victim_name: Mapped[str | None] = mapped_column(String(255))

    # Raw input
    raw_transcript: Mapped[str | None] = mapped_column(Text)
    audio_r2_key: Mapped[str | None] = mapped_column(String(512))  # R2 object key
    input_type: Mapped[str] = mapped_column(String(10))             # 'voice' | 'text'

    # Processed output
    formal_complaint: Mapped[str | None] = mapped_column(Text)      # GPT-4o output
    suspected_amount: Mapped[str | None] = mapped_column(String(50))
    suspected_account: Mapped[str | None] = mapped_column(String(100))
    suspected_upi: Mapped[str | None] = mapped_column(String(100))
    crime_category: Mapped[str | None] = mapped_column(String(100)) # e.g. UPI fraud, OTP scam

    # Status
    status: Mapped[ComplaintStatus] = mapped_column(
        SAEnum(ComplaintStatus), default=ComplaintStatus.RECEIVED, index=True
    )

    # Assigned operator
    assigned_operator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("operators.id"), nullable=True
    )

    # Relationships
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="complaint")
    assigned_operator: Mapped["Operator | None"] = relationship(back_populates="complaints")
```

### `backend/app/models/operator.py`
```python
import uuid
from datetime import datetime
from sqlalchemy import String, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base

class Operator(Base):
    __tablename__ = "operators"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)

    complaints: Mapped[list["Complaint"]] = relationship(back_populates="assigned_operator")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="operator")
```

### `backend/app/models/audit_log.py`
```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    complaint_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("complaints.id"), nullable=True, index=True
    )
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("operators.id"), nullable=True
    )

    action: Mapped[str] = mapped_column(String(100))   # e.g. STATUS_CHANGE, COMPLAINT_CREATED
    detail: Mapped[str | None] = mapped_column(Text)   # JSON string with before/after
    ip_address: Mapped[str | None] = mapped_column(String(45))

    complaint: Mapped["Complaint | None"] = relationship(back_populates="audit_logs")
    operator: Mapped["Operator | None"] = relationship(back_populates="audit_logs")
```

### `backend/app/models/session.py`
```python
# WhatsApp conversation session stored in Redis (not PostgreSQL)
# This model is a Pydantic schema for Redis serialisation only

from pydantic import BaseModel
from enum import Enum

class SessionState(str, Enum):
    IDLE        = "idle"
    AWAITING_INPUT  = "awaiting_input"
    PROCESSING  = "processing"
    CONFIRMING  = "confirming"

class WhatsAppSession(BaseModel):
    phone: str
    state: SessionState = SessionState.IDLE
    complaint_id: str | None = None
    language: str = "en"           # detected language code
    retry_count: int = 0
    last_message_ts: float = 0.0
```

### `backend/app/db/session.py`
```python
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
```

---

## 1.3 — Docker Compose (Local Dev)

### `infra/docker-compose.yml`
```yaml
version: "3.9"

services:
  postgres:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: samarth
      POSTGRES_PASSWORD: samarth_dev
      POSTGRES_DB: samarth_db
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U samarth"]
      interval: 10s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    command: redis-server --appendonly yes
    volumes:
      - redis_data:/data
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s

  backend:
    build:
      context: ../backend
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file: ../backend/.env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    ports:
      - "8000:8000"
    volumes:
      - ../backend:/app
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  celery_worker:
    build:
      context: ../backend
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file: ../backend/.env
    depends_on:
      - redis
      - postgres
    command: celery -A app.tasks.worker worker --loglevel=info --concurrency=4
    volumes:
      - ../backend:/app

  dashboard:
    build:
      context: ../dashboard
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file: ../dashboard/.env.local
    ports:
      - "3000:3000"
    volumes:
      - ../dashboard:/app
      - /app/node_modules

  nginx:
    image: nginx:alpine
    restart: unless-stopped
    ports:
      - "80:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
      - backend
      - dashboard

volumes:
  postgres_data:
  redis_data:
```

### `infra/nginx/nginx.conf`
```nginx
events { worker_connections 1024; }

http {
    upstream backend  { server backend:8000; }
    upstream dashboard { server dashboard:3000; }

    server {
        listen 80;

        # WhatsApp webhook + API
        location /api/ {
            proxy_pass         http://backend;
            proxy_http_version 1.1;
            proxy_set_header   Host $host;
            proxy_set_header   X-Real-IP $remote_addr;
            proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_read_timeout 120s;
        }

        # SSE — disable buffering for real-time events
        location /api/v1/complaints/stream {
            proxy_pass         http://backend;
            proxy_http_version 1.1;
            proxy_set_header   Connection "";
            proxy_buffering    off;
            proxy_cache        off;
            proxy_read_timeout 3600s;
        }

        # Operator dashboard
        location / {
            proxy_pass         http://dashboard;
            proxy_http_version 1.1;
            proxy_set_header   Upgrade $http_upgrade;
            proxy_set_header   Connection "upgrade";
        }
    }
}
```

### `backend/Dockerfile`
```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## Phase 1 Checklist

- [ ] `backend/` scaffold created with all files above
- [ ] `.env` populated from master env list in `00-PROJECT-OVERVIEW.md`
- [ ] `docker-compose up` starts all 5 services cleanly
- [ ] `GET /api/v1/health` returns `{"status": "ok"}`
- [ ] Alembic init + first migration generated and applied
- [ ] PostgreSQL tables confirmed via `psql` or Adminer
- [ ] Redis reachable from backend container (`redis-cli ping`)
