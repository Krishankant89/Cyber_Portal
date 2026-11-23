import json
import redis.asyncio as aioredis
from app.core.config import settings
from app.models.session import WhatsAppSession, SessionState

SESSION_TTL = 3600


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

    async def set_state(
        self,
        phone: str,
        state: SessionState,
        complaint_id: str | None = None,
    ):
        session = await self.get_or_create(phone)
        session.state = state
        if complaint_id:
            session.complaint_id = complaint_id
        await self.save(session)