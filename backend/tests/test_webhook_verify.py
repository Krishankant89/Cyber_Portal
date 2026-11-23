import hashlib
import hmac

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.api import whatsapp


client = TestClient(app)


def test_webhook_verification_challenge():
    response = client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": settings.WHATSAPP_VERIFY_TOKEN,
            "hub.challenge": "TESTCHALLENGE",
        },
    )
    assert response.status_code == 200
    assert response.text == "TESTCHALLENGE"


def test_verify_signature_accepts_valid_signature():
    body = b'{"entry":[]}'
    signature = hmac.new(
        settings.SECRET_KEY.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()

    class DummyRequest:
        headers = {"X-Hub-Signature-256": f"sha256={signature}"}

    import asyncio

    assert asyncio.run(whatsapp.verify_signature(DummyRequest(), body))