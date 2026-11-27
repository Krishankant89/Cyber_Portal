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
