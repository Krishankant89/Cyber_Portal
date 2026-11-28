import json
import asyncio
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from jose import JWTError, jwt
from app.core.config import settings
from app.core.limiter import limiter
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from app.db.session import get_db
from app.models.complaint import Complaint, ComplaintStatus
from app.api.deps import get_current_operator
from app.models.operator import Operator
from app.services.sse import sse_broadcaster
from app.core.actions import AuditAction
from app.services.audit import AuditService
from pydantic import BaseModel

router = APIRouter(tags=["Complaints"])


class StatusUpdate(BaseModel):
    status: ComplaintStatus
    note: str | None = None


def complaint_to_dict(c: Complaint) -> dict:
    from app.core.encryption import decrypt_or_legacy

    return {
        "id": str(c.id),
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "victim_phone": decrypt_or_legacy(c.victim_phone) if c.victim_phone else None,
        "victim_name": c.victim_name,
        "raw_transcript": c.raw_transcript,
        "audio_r2_key": c.audio_r2_key,
        "input_type": c.input_type,
        "formal_complaint": c.formal_complaint,
        "suspected_amount": c.suspected_amount,
        "suspected_account": c.suspected_account,
        "suspected_upi": c.suspected_upi,
        "crime_category": c.crime_category,
        "status": c.status.value if c.status else None,
        "assigned_operator_id": str(c.assigned_operator_id) if c.assigned_operator_id else None,
    }


@router.get("/")
async def list_complaints(
    status: ComplaintStatus | None = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    _: Operator = Depends(get_current_operator),
):
    q = (
        select(Complaint)
        .order_by(desc(Complaint.created_at))
        .limit(limit)
        .offset(offset)
    )
    if status:
        q = q.where(Complaint.status == status)

    result = await db.execute(q)
    complaints = result.scalars().all()

    # Total count
    count_q = select(func.count()).select_from(Complaint)
    if status:
        count_q = count_q.where(Complaint.status == status)
    total = (await db.execute(count_q)).scalar()

    return {
        "complaints": [complaint_to_dict(c) for c in complaints],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db),
    _: Operator = Depends(get_current_operator),
):
    """Summary counts by status — used by dashboard analytics."""
    rows = await db.execute(
        select(Complaint.status, func.count().label("count"))
        .group_by(Complaint.status)
    )
    counts = {row.status.value: row.count for row in rows}
    total  = sum(counts.values())
    return {"total": total, "by_status": counts}


@router.get("/stream")
@limiter.limit("5/minute")
async def sse_stream(
    request: Request,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
    # _: Operator = Depends(get_current_operator),
):
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        operator_id = UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")

    result = await db.execute(select(Operator).where(Operator.id == operator_id))
    operator = result.scalar_one_or_none()
    if not operator or not operator.is_active:
        raise HTTPException(status_code=401, detail="Operator not found")

    """Server-Sent Events — push new complaints and status updates to dashboard."""

    async def event_generator():
        queue = await sse_broadcaster.subscribe()
        try:
            # Initial connected event
            yield 'data: {"event":"connected"}\n\n'
            while True:
                if await request.is_disconnected():
                    break
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(message)}\n\n"
                except asyncio.TimeoutError:
                    # Keepalive ping so nginx doesn't close the connection
                    yield ": keepalive\n\n"
        finally:
            await sse_broadcaster.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # disables nginx buffering
        },
    )


@router.get("/{complaint_id}")
async def get_complaint(
    complaint_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: Operator = Depends(get_current_operator),
):
    result = await db.execute(
        select(Complaint).where(Complaint.id == complaint_id)
    )
    complaint = result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    return complaint_to_dict(complaint)


@router.patch("/{complaint_id}/status")
async def update_status(
    complaint_id: UUID,
    body: StatusUpdate,
    db: AsyncSession = Depends(get_db),
    operator: Operator = Depends(get_current_operator),
):
    result = await db.execute(
        select(Complaint).where(Complaint.id == complaint_id)
    )
    complaint = result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(404, "Complaint not found")

    old_status = complaint.status
    complaint.status = body.status
    complaint.assigned_operator_id = operator.id

    # Write audit log
    audit = AuditService(db)
    await audit.log(
        action=AuditAction.STATUS_CHANGE,
        complaint_id=complaint.id,
        operator_id=operator.id,
        detail={
            "from": old_status.value,
            "to": body.status.value,
            "note": body.note,
        },
        actor_type="operator",
        outcome="success",
    )
    await db.commit()

    # Push SSE event to all connected dashboard clients
    await sse_broadcaster.publish({
        "event": "status_update",
        "complaint_id": str(complaint_id),
        "new_status": body.status.value,
    })

    return {"ok": True, "status": body.status.value}


# ── Victim-facing endpoints (no operator auth required) ───────────────────────

class VictimLookup(BaseModel):
    phone: str
    incident_id: str


@router.post("/lookup")
async def victim_lookup(
    body: VictimLookup,
    db: AsyncSession = Depends(get_db),
):
    """
    Victim-facing endpoint. No operator auth required.
    Victim provides their phone number and the incident ID from their WhatsApp reply.
    Returns complaint status and safe next-steps — no sensitive operator data.
    """
    from app.core.encryption import decrypt_or_legacy

    result = await db.execute(
        select(Complaint).order_by(desc(Complaint.created_at)).limit(50)
    )
    all_complaints = result.scalars().all()

    normalized_input = body.phone.strip().lstrip("+").replace(" ", "").replace("-", "")
    incident_id = body.incident_id.strip().upper()
    if not normalized_input or len(incident_id) != 8:
        raise HTTPException(
            status_code=404,
            detail="No complaint found. Check your phone number and incident ID.",
        )

    matched = None
    for complaint in all_complaints:
        try:
            decrypted_phone = decrypt_or_legacy(complaint.victim_phone) if complaint.victim_phone else ""
            normalized_stored = (
                decrypted_phone.strip().lstrip("+").replace(" ", "").replace("-", "")
            )

            if (
                normalized_stored.endswith(normalized_input[-10:])
                and str(complaint.id).replace("-", "")[:8].upper() == incident_id
            ):
                matched = complaint
                break
        except Exception:
            continue

    if not matched:
        raise HTTPException(
            status_code=404,
            detail="No complaint found. Check your phone number and incident ID.",
        )

    next_steps = _get_next_steps(matched)

    return {
        "incident_id": str(matched.id)[:8].upper(),
        "status": matched.status.value,
        "status_label": _status_label(matched.status.value),
        "crime_category": matched.crime_category,
        "suspected_amount": matched.suspected_amount,
        "created_at": matched.created_at.isoformat() if matched.created_at else None,
        "next_steps": next_steps,
        "formal_complaint_preview": (
            matched.formal_complaint[:300] + "..."
            if matched.formal_complaint and len(matched.formal_complaint) > 300
            else matched.formal_complaint
        ),
    }


def _status_label(status: str) -> str:
    labels = {
        "RECEIVED": "Received — being processed",
        "TRANSCRIBING": "Transcribing your statement",
        "FORMALISING": "Generating formal complaint",
        "PENDING_REVIEW": "Under operator review",
        "ESCALATED": "Escalated to authorities",
        "RESOLVED": "Resolved",
        "REJECTED": "Rejected — please re-submit",
    }
    return labels.get(status, status)


def _get_next_steps(complaint: Complaint) -> list[dict]:
    """Return actionable next steps based on complaint status and category."""
    steps = []

    if complaint.status.value in ("RECEIVED", "TRANSCRIBING", "FORMALISING", "PENDING_REVIEW"):
        steps.append({
            "id": "helpline",
            "title": "Call 1930 Immediately",
            "description": "Call the National Cybercrime Helpline to freeze funds within the golden hour.",
            "action_label": "Call 1930",
            "action_url": "tel:1930",
            "urgent": True,
        })

    if complaint.suspected_account or complaint.suspected_upi:
        steps.append({
            "id": "bank",
            "title": "Report to Your Bank",
            "description": "Contact your bank's fraud helpline and request a freeze on the transaction.",
            "action_label": "Find Bank Helpline",
            "action_url": "https://cybercrime.gov.in",
            "urgent": complaint.status.value in ("RECEIVED", "PENDING_REVIEW"),
        })

    steps.append({
        "id": "portal",
        "title": "File on cybercrime.gov.in",
        "description": "File your formal complaint on the official government cybercrime portal.",
        "action_label": "Open Portal",
        "action_url": "https://cybercrime.gov.in",
        "urgent": False,
    })

    if complaint.status.value == "ESCALATED":
        steps.append({
            "id": "fir",
            "title": "File an FIR",
            "description": "Visit your nearest police station with your incident ID and complaint draft.",
            "action_label": "Find Police Station",
            "action_url": "https://www.google.com/maps/search/police+station",
            "urgent": False,
        })

    return steps


@router.post("/mock-test-complaint")
async def create_mock_complaint(
    db: AsyncSession = Depends(get_db),
    _: Operator = Depends(get_current_operator),
):
    """
    Create a mock complaint with realistic data for testing the full UI.
    Operator auth required. Dev/staging use only.
    """
    import uuid as uuid_lib
    from app.core.encryption import encrypt

    if settings.APP_ENV == "production":
        raise HTTPException(status_code=404, detail="Not found")

    mock_id = uuid_lib.uuid4()
    complaint = Complaint(
        id=mock_id,
        victim_phone=encrypt("919876543210"),
        victim_name="Manju Sharma",
        input_type="voice",
        raw_transcript=(
            "Hello, my name is Manju and a guy called Damodar called me yesterday "
            "saying that he is from HDFC bank. So I trusted him and I said my OTP "
            "because it was my pension time and he said to get your pension, you need "
            "to say the OTP. I said and immediately the money which was around 60,000 "
            "got debited from my account. What should I do right now? I am so worried."
        ),
        formal_complaint=(
            "I, Manju Sharma, hereby lodge this formal cybercrime complaint. "
            "On the date of the incident, I received a call from an individual named Damodar "
            "who identified himself as an HDFC Bank official. Under the pretext of processing "
            "my pension disbursement, the caller fraudulently obtained my One-Time Password (OTP). "
            "Immediately thereafter, an unauthorized transaction of INR 60,000 was debited from "
            "my account. I request immediate action to freeze the fraudulent account and recover "
            "the stolen funds. This complaint is filed under Section 66C and Section 66D of the "
            "Information Technology Act, 2000, and Section 420 of the Indian Penal Code."
        ),
        crime_category="OTP Scam",
        suspected_amount="60000",
        suspected_upi=None,
        suspected_account="HDFC_fraud_account",
        status=ComplaintStatus.PENDING_REVIEW,
    )
    db.add(complaint)
    await db.commit()

    return {
        "incident_id": str(mock_id)[:8].upper(),
        "complaint_id": str(mock_id),
        "message": "Mock complaint created. Use incident ID + phone 919876543210 to test victim portal.",
        "test_phone": "919876543210",
    }
