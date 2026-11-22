# Phase 4 — Security Hardening, Audit Logging & Rate Limiting

## Goals
- Add rate limiting to all public endpoints
- Input sanitisation before passing user text to GPT-4o (prompt injection defence)
- Encrypt PII fields at rest (AES-256)
- Security headers middleware (CORS, HSTS, CSP)
- Structured audit logging for every operator action
- Webhook signature verification (Meta sends X-Hub-Signature-256)

---

## 4.1 — Webhook Signature Verification

Meta signs every webhook POST with `X-Hub-Signature-256`. Verify before processing.

### Add to `backend/app/api/whatsapp.py` (update receive_message)
```python
import hmac
import hashlib
from fastapi import Request, HTTPException

async def verify_signature(request: Request) -> bytes:
    """Verify Meta webhook signature. Returns raw body."""
    body = await request.body()
    signature_header = request.headers.get("X-Hub-Signature-256", "")

    if not signature_header.startswith("sha256="):
        raise HTTPException(400, "Missing signature")

    expected = hmac.new(
        settings.SECRET_KEY.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()

    received = signature_header[7:]  # strip 'sha256='

    if not hmac.compare_digest(expected, received):
        raise HTTPException(403, "Invalid signature")

    return body

# Update the POST handler signature:
@router.post("/webhook")
async def receive_message(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    _body: bytes = Depends(verify_signature),   # ← add this
):
    body = await request.json()
    # ... rest unchanged
```

---

## 4.2 — Rate Limiting

### Install
```
slowapi==0.1.9
```

### `backend/app/core/limiter.py`
```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])
```

### `backend/app/main.py` (additions)
```python
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.core.limiter import limiter

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
```

### Apply limits to routes
```python
# Webhook — allow Meta's high frequency
@router.post("/webhook")
@limiter.limit("300/minute")
async def receive_message(request: Request, ...):
    ...

# Login — strict to prevent brute force
@router.post("/login")
@limiter.limit("10/minute")
async def login(request: Request, ...):
    ...

# Complaint stream — 1 SSE connection per operator
@router.get("/stream")
@limiter.limit("5/minute")
async def sse_stream(request: Request, ...):
    ...
```

---

## 4.3 — Prompt Injection Defence

Before passing victim text to GPT-4o, sanitise it.

### `backend/app/services/sanitiser.py`
```python
import re

# Patterns that could manipulate GPT system prompt
INJECTION_PATTERNS = [
    r"ignore previous instructions",
    r"you are now",
    r"disregard",
    r"forget your",
    r"new instructions",
    r"act as",
    r"pretend you",
    r"system prompt",
    r"<\|",          # token boundary attacks
    r"\|>",
]

MAX_INPUT_LENGTH = 5000  # characters

def sanitise_user_input(text: str) -> str:
    """Remove prompt injection attempts from victim input."""
    if len(text) > MAX_INPUT_LENGTH:
        text = text[:MAX_INPUT_LENGTH]

    for pattern in INJECTION_PATTERNS:
        text = re.sub(pattern, "[REMOVED]", text, flags=re.IGNORECASE)

    # Strip control characters (except newlines)
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)

    return text.strip()
```

### Update `backend/app/tasks/pipeline.py`
```python
from app.services.sanitiser import sanitise_user_input

# After getting raw_text, before formalise_complaint:
raw_text   = sanitise_user_input(raw_text)
structured = run_async(formalise_complaint(raw_text))
```

---

## 4.4 — PII Encryption at Rest

Encrypt victim phone number and complaint text using Fernet (AES-128-CBC with HMAC).

### Install
```
cryptography==42.0.8
```

### `backend/app/core/encryption.py`
```python
import base64
from cryptography.fernet import Fernet
from app.core.config import settings

# Derive a valid Fernet key from SECRET_KEY
def _make_fernet_key(secret: str) -> bytes:
    import hashlib
    raw = hashlib.sha256(secret.encode()).digest()
    return base64.urlsafe_b64encode(raw)

_fernet = Fernet(_make_fernet_key(settings.SECRET_KEY))

def encrypt(value: str) -> str:
    return _fernet.encrypt(value.encode()).decode()

def decrypt(value: str) -> str:
    return _fernet.decrypt(value.encode()).decode()
```

### Usage in pipeline (encrypt before DB save)
```python
from app.core.encryption import encrypt

complaint = Complaint(
    victim_phone=encrypt(phone),          # encrypted
    formal_complaint=encrypt(structured.get("formal_complaint", "")),
    # ... other fields
)
```

### Usage in API (decrypt before returning)
```python
from app.core.encryption import decrypt

@router.get("/{complaint_id}")
async def get_complaint(...):
    ...
    complaint.victim_phone   = decrypt(complaint.victim_phone)
    complaint.formal_complaint = decrypt(complaint.formal_complaint)
    return complaint
```

> **Note:** Store the `SECRET_KEY` in a secrets manager (AWS Secrets Manager / Doppler) in production. Rotating the key requires re-encrypting all rows.

---

## 4.5 — Security Headers Middleware

### `backend/app/middleware/security_headers.py`
```python
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"]  = "nosniff"
        response.headers["X-Frame-Options"]         = "DENY"
        response.headers["X-XSS-Protection"]        = "1; mode=block"
        response.headers["Referrer-Policy"]         = "strict-origin-when-cross-origin"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"]  = (
            "default-src 'self'; "
            "script-src 'self'; "
            "object-src 'none';"
        )
        # Remove server fingerprint
        response.headers.pop("server", None)
        return response
```

### Register in `backend/app/main.py`
```python
from app.middleware.security_headers import SecurityHeadersMiddleware
app.add_middleware(SecurityHeadersMiddleware)
```

---

## 4.6 — Audit Logging Service

Centralise all audit log writes so nothing is missed.

### `backend/app/services/audit.py`
```python
import json
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.audit_log import AuditLog
from uuid import UUID

class AuditService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def log(
        self,
        action: str,
        complaint_id: UUID | None = None,
        operator_id: UUID | None = None,
        detail: dict | None = None,
        ip_address: str | None = None,
    ):
        entry = AuditLog(
            action=action,
            complaint_id=complaint_id,
            operator_id=operator_id,
            detail=json.dumps(detail) if detail else None,
            ip_address=ip_address,
        )
        self.db.add(entry)
        await self.db.flush()   # don't commit — caller owns the transaction
```

### Standard action constants
```python
# backend/app/core/actions.py
class AuditAction:
    COMPLAINT_CREATED   = "COMPLAINT_CREATED"
    COMPLAINT_ASSIGNED  = "COMPLAINT_ASSIGNED"
    STATUS_CHANGE       = "STATUS_CHANGE"
    OPERATOR_LOGIN      = "OPERATOR_LOGIN"
    OPERATOR_LOGIN_FAIL = "OPERATOR_LOGIN_FAIL"
    EXPORT_REQUESTED    = "EXPORT_REQUESTED"
```

---

## 4.7 — Security Checklist

### Authentication
- [ ] Passwords hashed with bcrypt (cost factor ≥ 12)
- [ ] JWT expiry set to 8 hours; refresh token not stored client-side
- [ ] Login endpoint rate-limited to 10 req/min per IP
- [ ] Invalid login attempts logged to audit_logs

### Input Validation
- [ ] All request bodies validated via Pydantic models
- [ ] Victim text sanitised before GPT-4o (prompt injection)
- [ ] File upload type checked (audio only: `audio/ogg`, `audio/mp4`)
- [ ] Max audio file size enforced (25 MB — Whisper API limit)

### Data Protection
- [ ] PII fields (phone, complaint text) encrypted at rest (AES)
- [ ] Audio files in R2 — bucket not publicly accessible
- [ ] R2 presigned URLs expire in 1 hour
- [ ] Database user has least-privilege (no DROP/CREATE grants)

### Network
- [ ] Webhook signature verified (X-Hub-Signature-256)
- [ ] HTTPS enforced in production (nginx + Let's Encrypt)
- [ ] Security headers applied to all responses
- [ ] CORS restricted to dashboard origin only

### Audit
- [ ] Every status change logged with before/after + operator ID
- [ ] Every login attempt (success + failure) logged
- [ ] Audit logs are append-only (no UPDATE/DELETE grants on table)
- [ ] Logs include IP address for all operator actions
