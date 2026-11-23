import httpx
from app.core.config import settings
from app.core.logging import logger

BASE_URL = "https://graph.facebook.com/v19.0"


class WhatsAppService:
    def __init__(self):
        self.phone_id = settings.WHATSAPP_PHONE_NUMBER_ID
        self.token = settings.WHATSAPP_ACCESS_TOKEN
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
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
            meta = await client.get(
                f"{BASE_URL}/{media_id}",
                headers=self.headers,
                timeout=10.0,
            )
            meta.raise_for_status()
            media_url = meta.json()["url"]

            resp = await client.get(
                media_url,
                headers=self.headers,
                timeout=60.0,
            )
            resp.raise_for_status()
            logger.info(
                "media_downloaded",
                media_id=media_id,
                bytes=len(resp.content),
            )
            return resp.content