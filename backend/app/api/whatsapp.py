import hmac
import hashlib

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as aioredis

from app.core.config import settings
from app.core.limiter import limiter
from app.core.logging import logger
from app.services.whatsapp import WhatsAppService
from app.services.session import SessionService
from app.db.session import get_db
from app.models.session import SessionState

router = APIRouter(tags=["WhatsApp"])


async def verify_signature(request: Request, body: bytes) -> bool:
    """Verify Meta webhook HMAC signature."""
    signature_header = request.headers.get("X-Hub-Signature-256", "")
    if not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        settings.META_APP_SECRET.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    received = signature_header[7:]
    return hmac.compare_digest(expected, received)


async def _is_duplicate_message(msg_id: str) -> bool:
    """Return whether a WhatsApp message ID has already been accepted."""
    redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        was_new = await redis_client.set(
            f"wa_msg:{msg_id}",
            "1",
            ex=86400,
            nx=True,
        )
        return not was_new
    finally:
        await redis_client.aclose()


@router.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
        logger.info("whatsapp_webhook_verified")
        return PlainTextResponse(challenge)

    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
@limiter.limit("300/minute")
async def receive_message(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Handle incoming WhatsApp messages."""
    from app.tasks.pipeline import process_complaint_task

    body_bytes = await request.body()
    body = await request.json()

    signature_header = request.headers.get("X-Hub-Signature-256")
    if settings.APP_ENV == "production" and not signature_header:
        raise HTTPException(status_code=403, detail="Missing webhook signature")
    if signature_header and not await verify_signature(request, body_bytes):
        raise HTTPException(status_code=403, detail="Invalid webhook signature")

    try:
        entry = body["entry"][0]
        changes = entry["changes"][0]["value"]
        messages = changes.get("messages", [])
    except (KeyError, IndexError, TypeError):
        return {"status": "ok"}

    for message in messages:
        message_id = message["id"]
        if await _is_duplicate_message(message_id):
            logger.info("duplicate_message_skipped", msg_id=message_id)
            continue

        phone = message["from"]
        msg_type = message["type"]
        logger.info("message_received", phone=phone[-4:], type=msg_type)

        wa_service = WhatsAppService()
        session_service = SessionService()
        session = await session_service.get_or_create(phone)

        if session.state == SessionState.PROCESSING:
            try:
                await wa_service.send_text(
                    phone,
                    "⏳ Your previous complaint is still being processed. "
                    "Please wait a moment.",
                )
            except Exception as exc:
                logger.warning("whatsapp_ack_failed", error=str(exc))
            continue

        if msg_type == "audio":
            audio_id = message["audio"]["id"]
            await session_service.set_state(phone, SessionState.PROCESSING)
            background_tasks.add_task(
                process_complaint_task.delay,
                phone=phone,
                input_type="voice",
                audio_id=audio_id,
                text=None,
            )
            try:
                await wa_service.send_text(
                    phone,
                    "🎙️ Got your voice message! Processing your complaint...\n"
                    "We will update you here on WhatsApp shortly.",
                )
            except Exception as exc:
                logger.warning("whatsapp_ack_failed", error=str(exc))
        elif msg_type == "text":
            text = message["text"]["body"]
            await session_service.set_state(phone, SessionState.PROCESSING)
            background_tasks.add_task(
                process_complaint_task.delay,
                phone=phone,
                input_type="text",
                audio_id=None,
                text=text,
            )
            try:
                await wa_service.send_text(
                    phone,
                    "📝 Got your message! Processing your complaint...\n"
                    "We will update you here on WhatsApp shortly.",
                )
            except Exception as exc:
                logger.warning("whatsapp_ack_failed", error=str(exc))

    return {"status": "ok"}