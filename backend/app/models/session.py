# Redis-only model — Pydantic schema, NOT a SQLAlchemy table
from pydantic import BaseModel
from enum import Enum

class SessionState(str, Enum):
    IDLE           = "idle"
    AWAITING_INPUT = "awaiting_input"
    PROCESSING     = "processing"
    CONFIRMING     = "confirming"

class WhatsAppSession(BaseModel):
    phone: str
    state: SessionState = SessionState.IDLE
    complaint_id: str | None = None
    language: str = "en"
    retry_count: int = 0
    last_message_ts: float = 0.0