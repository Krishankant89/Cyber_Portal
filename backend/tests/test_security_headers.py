import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_security_headers_on_health():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"
    assert response.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "frame-ancestors 'none'" in response.headers.get(
        "content-security-policy",
        "",
    )


@pytest.mark.asyncio
async def test_no_server_header():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.headers.get("server", "") == ""


@pytest.mark.asyncio
async def test_security_info_endpoint():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/security-info")

    assert response.status_code == 200
    data = response.json()
    assert data["features"]["pii_encryption"] is True
    assert data["features"]["audit_logging"] is True
    assert data["features"]["jwt_auth"] is True
    assert "pii_scheme" in data["features"]
