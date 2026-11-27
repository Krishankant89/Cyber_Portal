import json
import re
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actions import AuditAction
from app.models.audit_log import AuditLog

PHONE_PATTERN = re.compile(r"(?<!\w)\+?\d[\d\s().-]{5,}\d(?!\w)")


class AuditService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def log(
        self,
        action: AuditAction | str,
        complaint_id: UUID | None = None,
        operator_id: UUID | None = None,
        detail: dict | None = None,
        ip_address: str | None = None,
        actor_type: str = "system",
        outcome: str = "success",
    ):
        """Add and flush an audit entry; the caller owns the transaction."""
        safe_detail = {}
        for key, value in (detail or {}).items():
            lowered_key = key.lower()
            if any(sensitive in lowered_key for sensitive in ("password", "token", "secret")):
                safe_detail[key] = "[REDACTED]"
            elif "phone" in lowered_key and isinstance(value, str) and len(value) > 4:
                safe_detail[key] = f"***{value[-4:]}"
            elif "email" in lowered_key and isinstance(value, str) and "@" in value:
                local, domain = value.rsplit("@", 1)
                safe_detail[key] = f"***@{domain}" if local else value
            elif isinstance(value, str):
                safe_detail[key] = PHONE_PATTERN.sub("[REDACTED_PHONE]", value)
            else:
                safe_detail[key] = value

        entry = AuditLog(
            action=action.value if isinstance(action, AuditAction) else action,
            complaint_id=complaint_id,
            operator_id=operator_id,
            detail=json.dumps({
                **safe_detail,
                "_actor_type": actor_type,
                "_outcome": outcome,
                "_ts": datetime.now(timezone.utc).isoformat(),
            }),
            ip_address=ip_address,
        )
        self.db.add(entry)
        await self.db.flush()