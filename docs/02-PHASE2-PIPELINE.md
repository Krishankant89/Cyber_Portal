# Phase 2 — WhatsApp Webhook + Whisper + GPT-4o Pipeline

## Goals
- Handle Meta webhook verification (GET) and incoming messages (POST)
- Download voice notes from WhatsApp and store in Cloudflare R2
- Transcribe audio via OpenAI Whisper
- Generate formal complaint via GPT-4o with structured JSON output
- Send status updates back to victim via WhatsApp
- Manage conversation state in Redis

---

## 2.1 — WhatsApp Webhook Handler

### `backend/app/api/whatsapp.py`
```python
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Depends
from fastapi.responses import PlainTextResponse
from app.core.config import settings
from app.core.logging import logger
from app.services.whatsapp import WhatsAppService
from app.services.session import SessionService
from app.tasks.pipeline import process_complaint_task
from app.db.session import get_db
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["WhatsApp"])

@router.get("/webhook")
async def verify_webhook(request: Request):
    """Meta webhook verification handshake."""
    params = request.query_params
    mode      = params.get("hub.mode")
    token     = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
        logger.info("whatsapp_webhook_verified")
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def receive_message(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Handle incoming WhatsApp messages."""
    body = await request.json()

    try:
        entry   = body["entry"][0]
        changes = entry["changes"][0]["value"]
        messages = changes.get("messages", [])
    except (KeyError, IndexError):
        # Acknowledgement or status update — ignore
        return {"status": "ok"}

    for message in messages:
        phone     = message["from"]
        msg_type  = message["type"]   # text | audio
        msg_id    = message["id"]

        logger.info("message_received", phone=phone, type=msg_type)

        wa_service      = WhatsAppService()
        session_service = SessionService()

        session = await session_service.get_or_create(phone)

        if session.state == "processing":
            await wa_service.send_text(
                phone,
                "⏳ Your previous complaint is still being processed. Please wait a moment."
            )
            continue

        if msg_type == "audio":
            audio_id = message["audio"]["id"]
            background_tasks.add_task(
                process_complaint_task,
                phone=phone,
                input_type="voice",
                audio_id=audio_id,
                text=None,
            )
            await wa_service.send_text(
                phone,
                "🎙️ Got your voice message! Processing your complaint... We'll update you shortly."
            )

        elif msg_type == "text":
            text = message["text"]["body"]
            background_tasks.add_task(
                process_complaint_task,
                phone=phone,
                input_type="text",
                audio_id=None,
                text=text,
            )
            await wa_service.send_text(
                phone,
                "📝 Got it! Processing your complaint... We'll update you shortly."
            )

    return {"status": "ok"}
```

---

## 2.2 — WhatsApp API Service

### `backend/app/services/whatsapp.py`
```python
import httpx
from app.core.config import settings
from app.core.logging import logger

BASE_URL = "https://graph.facebook.com/v19.0"

class WhatsAppService:
    def __init__(self):
        self.phone_id = settings.WHATSAPP_PHONE_NUMBER_ID
        self.token    = settings.WHATSAPP_ACCESS_TOKEN
        self.headers  = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type":  "application/json",
        }

    async def send_text(self, to: str, message: str) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": message},
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{BASE_URL}/{self.phone_id}/messages",
                json=payload,
                headers=self.headers,
                timeout=10.0,
            )
            resp.raise_for_status()
            return resp.json()

    async def download_media(self, media_id: str) -> bytes:
        """Download a voice note from WhatsApp servers."""
        async with httpx.AsyncClient() as client:
            # Step 1: get media URL
            meta = await client.get(
                f"{BASE_URL}/{media_id}",
                headers=self.headers,
                timeout=10.0,
            )
            meta.raise_for_status()
            media_url = meta.json()["url"]

            # Step 2: download binary
            resp = await client.get(
                media_url,
                headers=self.headers,
                timeout=60.0,
            )
            resp.raise_for_status()
            logger.info("media_downloaded", media_id=media_id, bytes=len(resp.content))
            return resp.content
```

---

## 2.3 — Redis Session Service

### `backend/app/services/session.py`
```python
import json
import redis.asyncio as aioredis
from app.core.config import settings
from app.models.session import WhatsAppSession, SessionState

SESSION_TTL = 3600  # 1 hour

class SessionService:
    def __init__(self):
        self.redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    def _key(self, phone: str) -> str:
        return f"session:{phone}"

    async def get_or_create(self, phone: str) -> WhatsAppSession:
        raw = await self.redis.get(self._key(phone))
        if raw:
            return WhatsAppSession(**json.loads(raw))
        session = WhatsAppSession(phone=phone)
        await self.save(session)
        return session

    async def save(self, session: WhatsAppSession):
        await self.redis.setex(
            self._key(session.phone),
            SESSION_TTL,
            session.model_dump_json(),
        )

    async def set_state(self, phone: str, state: SessionState, complaint_id: str | None = None):
        session = await self.get_or_create(phone)
        session.state = state
        if complaint_id:
            session.complaint_id = complaint_id
        await self.save(session)
```

---

## 2.4 — Cloudflare R2 Storage Service

### `backend/app/services/storage.py`
```python
import boto3
from botocore.config import Config
from app.core.config import settings

class R2Storage:
    def __init__(self):
        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
            aws_access_key_id=settings.R2_ACCESS_KEY_ID,
            aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
            config=Config(signature_version="s3v4"),
            region_name="auto",
        )
        self.bucket = settings.R2_BUCKET_NAME

    def upload(self, key: str, data: bytes, content_type: str = "audio/ogg") -> str:
        """Upload bytes and return the object key."""
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def get_presigned_url(self, key: str, expires: int = 3600) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires,
        )
```

---

## 2.5 — Whisper Transcription Service

### `backend/app/services/transcription.py`
```python
import io
from openai import AsyncOpenAI
from app.core.config import settings
from app.core.logging import logger

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

SUPPORTED_LANGUAGES = ["hi", "en", "mr", "pa", "gu", "ta", "te", "kn", "ml"]

async def transcribe_audio(audio_bytes: bytes, filename: str = "audio.ogg") -> dict:
    """
    Returns:
        {
            "text": str,          # full transcript
            "language": str,      # detected language code
        }
    """
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename

    response = await client.audio.transcriptions.create(
        model="whisper-1",
        file=audio_file,
        response_format="verbose_json",   # includes language detection
        language=None,                     # auto-detect
    )

    logger.info("transcription_complete", language=response.language, duration=response.duration)
    return {
        "text": response.text,
        "language": response.language or "en",
    }
```

---

## 2.6 — GPT-4o Complaint Formalisation Service

### `backend/app/services/complaint_gen.py`
```python
import json
from openai import AsyncOpenAI
from app.core.config import settings
from app.core.logging import logger

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

SYSTEM_PROMPT = """
You are an assistant that converts raw cybercrime victim statements into structured formal complaints 
suitable for Indian cybercrime authorities (cybercrime.gov.in, 1930 helpline).

The victim may speak in Hindi, Hinglish, or English. Always respond in English.

Extract and return ONLY valid JSON with this exact schema:
{
  "formal_complaint": "Full formal complaint text in English (3-5 paragraphs, first-person, factual)",
  "crime_category": "One of: UPI Fraud | OTP Scam | Phishing | Investment Fraud | Sextortion | Job Fraud | Other",
  "suspected_amount": "Amount in INR as a string, e.g. '15000', or null if not mentioned",
  "suspected_account": "Bank account number if mentioned, or null",
  "suspected_upi": "UPI ID or phone number used by scammer, or null",
  "victim_name": "Victim's name if mentioned, or null",
  "urgency": "high | medium | low based on recency and amount"
}

Do not include any text outside the JSON object.
""".strip()

async def formalise_complaint(raw_text: str) -> dict:
    """
    Takes raw transcript/text from victim and returns structured complaint dict.
    """
    response = await client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": raw_text},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
        max_tokens=1500,
    )

    raw_json = response.choices[0].message.content
    result   = json.loads(raw_json)
    logger.info("complaint_formalised", category=result.get("crime_category"))
    return result
```

---

## 2.7 — Celery Pipeline Task

### `backend/app/tasks/worker.py`
```python
from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "samarth",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    worker_prefetch_multiplier=1,
)
```

### `backend/app/tasks/pipeline.py`
```python
import uuid
import asyncio
from datetime import datetime
from app.tasks.worker import celery_app
from app.services.whatsapp import WhatsAppService
from app.services.session import SessionService, SessionState
from app.services.storage import R2Storage
from app.services.transcription import transcribe_audio
from app.services.complaint_gen import formalise_complaint
from app.db.session import AsyncSessionLocal
from app.models.complaint import Complaint, ComplaintStatus
from app.core.logging import logger

def run_async(coro):
    return asyncio.get_event_loop().run_until_complete(coro)

@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def process_complaint_task(self, phone: str, input_type: str, audio_id: str | None, text: str | None):
    wa      = WhatsAppService()
    session = SessionService()
    storage = R2Storage()

    complaint_id = str(uuid.uuid4())

    try:
        # Mark session as processing
        run_async(session.set_state(phone, SessionState.PROCESSING, complaint_id))

        # --- Step 1: Get raw text ---
        if input_type == "voice":
            run_async(session.set_state(phone, SessionState.PROCESSING))
            audio_bytes = run_async(wa.download_media(audio_id))

            r2_key = f"audio/{complaint_id}.ogg"
            storage.upload(r2_key, audio_bytes)
            logger.info("audio_uploaded", key=r2_key)

            transcription = run_async(transcribe_audio(audio_bytes))
            raw_text = transcription["text"]
        else:
            raw_text = text
            r2_key   = None

        # --- Step 2: Formalise ---
        structured = run_async(formalise_complaint(raw_text))

        # --- Step 3: Save to DB ---
        async def save_complaint():
            async with AsyncSessionLocal() as db:
                complaint = Complaint(
                    id=uuid.UUID(complaint_id),
                    victim_phone=phone,
                    victim_name=structured.get("victim_name"),
                    raw_transcript=raw_text,
                    audio_r2_key=r2_key,
                    input_type=input_type,
                    formal_complaint=structured.get("formal_complaint"),
                    suspected_amount=structured.get("suspected_amount"),
                    suspected_account=structured.get("suspected_account"),
                    suspected_upi=structured.get("suspected_upi"),
                    crime_category=structured.get("crime_category"),
                    status=ComplaintStatus.PENDING_REVIEW,
                )
                db.add(complaint)
                await db.commit()

        run_async(save_complaint())

        # --- Step 4: Notify victim ---
        summary = (
            f"✅ *Complaint Filed Successfully*\n\n"
            f"📋 Reference ID: `{complaint_id[:8].upper()}`\n"
            f"🏷️ Category: {structured.get('crime_category', 'Under Review')}\n"
            f"💰 Amount: ₹{structured.get('suspected_amount', 'N/A')}\n\n"
            f"An operator will review your complaint shortly. "
            f"You will receive updates here on WhatsApp.\n\n"
            f"🆘 For immediate help, call *1930* (National Cybercrime Helpline)"
        )
        run_async(wa.send_text(phone, summary))

        # Reset session
        run_async(session.set_state(phone, SessionState.IDLE))

    except Exception as exc:
        logger.error("pipeline_failed", phone=phone, error=str(exc))
        run_async(session.set_state(phone, SessionState.IDLE))
        run_async(wa.send_text(
            phone,
            "❌ Something went wrong processing your complaint. "
            "Please try again or call 1930 directly."
        ))
        raise self.retry(exc=exc)
```

---

## 2.8 — WhatsApp Message Flow Diagram

```
Victim sends voice/text on WhatsApp
            │
            ▼
  Meta WhatsApp Cloud API
            │  POST /api/v1/whatsapp/webhook
            ▼
  FastAPI Webhook Handler
    - Parse message type
    - Check Redis session state
    - Dispatch Celery task
    - Send ack to victim
            │
            ▼  (async, Celery worker)
  ┌─────────────────────────────────┐
  │  process_complaint_task         │
  │  1. Download audio from Meta    │
  │  2. Upload to Cloudflare R2     │
  │  3. Whisper transcription       │
  │  4. GPT-4o formalisation        │
  │  5. Save Complaint to Postgres  │
  │  6. Notify victim via WhatsApp  │
  └─────────────────────────────────┘
            │
            ▼
  Complaint visible in operator dashboard (SSE push)
```

---

## Phase 2 Checklist

- [ ] Meta Developer App created, webhook URL verified
- [ ] `GET /api/v1/whatsapp/webhook` returns challenge correctly
- [ ] Voice message received, downloaded, stored in R2
- [ ] Whisper transcription working (test with Hindi audio)
- [ ] GPT-4o returning valid JSON (test with Postman)
- [ ] Complaint row saved in PostgreSQL with correct status
- [ ] Victim receives formatted WhatsApp reply with reference ID
- [ ] Celery worker retry on failure confirmed
- [ ] Redis session state transitions: `idle → processing → idle`
