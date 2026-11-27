import uuid
import asyncio
from app.tasks.worker import celery_app
from app.core.logging import logger


def run_async(coro):
    """Run an async coroutine from synchronous Celery task context."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        try:
            loop.close()
        except Exception:
            pass
        asyncio.set_event_loop(None) #i update code here

@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    name="tasks.process_complaint",
)
def process_complaint_task(
    self,
    phone: str,
    input_type: str,
    audio_id: str | None,
    text: str | None,
):
    from app.services.whatsapp import WhatsAppService
    from app.services.session import SessionService
    from app.services.storage import R2Storage
    from app.services.transcription import transcribe_audio
    from app.services.complaint_gen import formalise_complaint
    from app.db.session import AsyncSessionLocal
    from app.models.complaint import Complaint, ComplaintStatus
    from app.models.session import SessionState

    wa = WhatsAppService()
    session = SessionService()
    storage = R2Storage()
    complaint_id = str(uuid.uuid4())

    try:
        run_async(
            session.set_state(
                phone,
                SessionState.PROCESSING,
                complaint_id,
            )
        )

        if input_type == "voice":
            if not audio_id:
                raise ValueError("audio_id is required for voice complaints")
            audio_bytes = run_async(wa.download_media(audio_id))

            r2_key = f"audio/{complaint_id}.ogg"
            try:
                storage.upload(r2_key, audio_bytes)
                logger.info("audio_uploaded", key=r2_key)
            except Exception as exc:
                logger.warning("r2_upload_skipped", reason=str(exc))
                r2_key = None

            transcription = run_async(transcribe_audio(audio_bytes))
            raw_text = transcription["text"]
        else:
            if not text:
                raise ValueError("text is required for text complaints")
            raw_text = text
            r2_key = None

        from app.services.sanitiser import sanitise_user_input

        raw_text = sanitise_user_input(raw_text)
        structured = run_async(formalise_complaint(raw_text))

        async def save_complaint():
            from app.core.encryption import encrypt

            async with AsyncSessionLocal() as db:
                complaint = Complaint(
                    id=uuid.UUID(complaint_id),
                    victim_phone=encrypt(phone),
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
                logger.info("complaint_saved", id=complaint_id)

        run_async(save_complaint())

        # ── Broadcast to dashboard via SSE ──────────────────────────────────────
        try:
            from app.services.sse import sse_broadcaster
            run_async(sse_broadcaster.publish({
                "event": "new_complaint",
                "complaint_id": complaint_id,
                "crime_category": structured.get("crime_category"),
                "suspected_amount": structured.get("suspected_amount"),
                "status": "pending_review",
            }))
        except Exception:
            pass  # SSE failure must never break the pipeline

        summary = (
            f"📋 *NEW COMPLAINT FILED*\n\n"
            f"🔖 Incident ID: `{complaint_id[:13].upper()}`\n"
            f"⚖️ Applicable Laws: Section 66C IT Act 2000, Section 66D IT Act 2000\n"
            f"💰 Amount: ₹{structured.get('suspected_amount', 'N/A')}\n\n"
            f"🎯 Reported Against: {structured.get('suspected_upi') or structured.get('suspected_account') or 'Unknown'}\n"
            f"👤 Complainant: {structured.get('victim_name') or 'Not provided'}\n\n"
            f"🏷️ Category: {structured.get('crime_category', 'Under Review')}\n\n"
            f"📌 *Next Steps:*\n"
            f"1. Keep your transaction UTR number ready\n"
            f"2. Call *1930* immediately to freeze funds\n"
            f"3. An operator will review your complaint shortly\n\n"
            f"⚠️ Act within the golden hour to maximise fund recovery."
        )
        run_async(wa.send_text(phone, summary))

        run_async(session.set_state(phone, SessionState.IDLE))
        logger.info("pipeline_complete", complaint_id=complaint_id)
    except Exception as exc:
        logger.error("pipeline_failed", phone=phone[-4:], error=str(exc))
        try:
            run_async(session.set_state(phone, SessionState.IDLE))
        except Exception:
            pass
        try:
            run_async(
                wa.send_text(
                    phone,
                    "❌ Something went wrong processing your complaint. "
                    "Please try again or call 1930 directly.",
                )
            )
        except Exception:
            pass
        raise self.retry(exc=exc)