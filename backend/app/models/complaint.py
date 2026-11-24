import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
import enum

class ComplaintStatus(str, enum.Enum):
    RECEIVED       = "RECEIVED"
    TRANSCRIBING   = "TRANSCRIBING"
    FORMALISING    = "FORMALISING"
    PENDING_REVIEW = "PENDING_REVIEW"
    ESCALATED      = "ESCALATED"
    RESOLVED       = "RESOLVED"
    REJECTED       = "REJECTED"

class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    victim_phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    victim_name: Mapped[str | None] = mapped_column(String(255))

    raw_transcript: Mapped[str | None] = mapped_column(Text)
    audio_r2_key: Mapped[str | None] = mapped_column(String(512))
    input_type: Mapped[str] = mapped_column(String(10))

    formal_complaint: Mapped[str | None] = mapped_column(Text)
    suspected_amount: Mapped[str | None] = mapped_column(String(50))
    suspected_account: Mapped[str | None] = mapped_column(String(100))
    suspected_upi: Mapped[str | None] = mapped_column(String(100))
    crime_category: Mapped[str | None] = mapped_column(String(100))

    status: Mapped[ComplaintStatus] = mapped_column(
        SAEnum(ComplaintStatus), default=ComplaintStatus.RECEIVED, index=True
    )

    assigned_operator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("operators.id"), nullable=True
    )

    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="complaint")
    assigned_operator: Mapped["Operator | None"] = relationship(back_populates="complaints")