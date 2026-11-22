# AGENT INSTRUCTIONS — SAMARTH-AI

> Read this file first before reading any other file in this spec.

---

## What You Are Building

**SAMARTH-AI** is a WhatsApp-native cybercrime reporting platform for Indian users. It converts voice complaints into formal FIRs using Whisper + GPT-4o, and surfaces them to 1930 helpline operators via a real-time dashboard.

---

## How to Read These Files

| File | Read When |
|---|---|
| `00-PROJECT-OVERVIEW.md` | First. Contains full repo structure, tech stack, env vars. |
| `01-PHASE1-SCAFFOLD.md` | Building the backend scaffold, DB models, Docker Compose. |
| `02-PHASE2-PIPELINE.md` | Implementing WhatsApp webhook, Whisper, GPT-4o, Celery. |
| `03-PHASE3-DASHBOARD.md` | Building the Next.js operator dashboard and SSE endpoint. |
| `04-PHASE4-SECURITY.md` | Hardening: rate limiting, encryption, headers, audit logs. |
| `05-PHASE5-DEVOPS.md` | CI/CD (GitHub Actions), Kubernetes manifests, tests. |

---

## Implementation Rules

1. **Follow phases in order.** Each phase has a checklist. Do not start Phase 2 until Phase 1 checklist is complete.

2. **Never skip the checklist.** At the end of each phase, verify every item is working before moving on.

3. **Use exact library versions** from `requirements.txt` and `package.json` in the specs. Do not upgrade without reason.

4. **All code blocks are complete implementations.** Copy them exactly unless a conflict is noted; do not paraphrase or summarise.

5. **Environment variables** — use the master list in `00-PROJECT-OVERVIEW.md`. Never hardcode secrets. For testing, the CI workflow shows safe test values.

6. **Database** — use SQLAlchemy async ORM. Never use raw SQL strings. All queries go through `AsyncSession`.

7. **GPT-4o calls** — always use `response_format={"type": "json_object"}` and parse with `json.loads()`. Never trust the model to return valid JSON without enforcing it.

8. **WhatsApp webhook** — always return HTTP 200 immediately (even on errors) to prevent Meta from retrying. Do all heavy work in Celery background tasks.

9. **Security Phase (Phase 4)** — these are not optional. The platform handles sensitive crime data. All items in `04-PHASE4-SECURITY.md` must be implemented before any public deployment.

10. **File storage** — audio files go in Cloudflare R2, never in the PostgreSQL database or local filesystem.

---

## Gotchas and Known Issues

| Issue | Fix |
|---|---|
| Whisper fails on `.ogg` from WhatsApp | Pass `filename="audio.ogg"` explicitly in BytesIO |
| Meta webhook returns 403 | Check `WHATSAPP_VERIFY_TOKEN` matches exactly in Meta Developer portal |
| Celery can't connect to Redis in Docker | Use `redis://redis:6379/0` (service name, not `localhost`) |
| SSE drops after 60s on nginx | Set `proxy_read_timeout 3600s` and `proxy_buffering off` on the `/stream` route |
| GPT-4o returns text outside JSON | Always use `response_format={"type": "json_object"}` — never `text` |
| Fernet key must be 32 url-safe base64 bytes | Use `_make_fernet_key()` helper from `encryption.py`, never raw SECRET_KEY |

---

## Testing the Full Pipeline Manually

1. Start stack: `docker-compose -f infra/docker-compose.yml up`
2. Use [ngrok](https://ngrok.com) to expose `localhost:80` to the internet
3. Set the ngrok URL as your Meta webhook URL: `https://<ngrok-id>.ngrok.io/api/v1/whatsapp/webhook`
4. Send a WhatsApp voice note to your test number
5. Check Celery logs: `docker logs samarth-celery_worker-1`
6. Check PostgreSQL: `docker exec -it samarth-postgres-1 psql -U samarth -d samarth_db -c "SELECT id, status, crime_category FROM complaints;"`
7. Open dashboard at `http://localhost:3000` and log in with a seeded operator account

---

## Seeding an Operator Account

Run this once after Phase 1:
```python
# backend/scripts/seed_operator.py
import asyncio
from passlib.context import CryptContext
from app.db.session import AsyncSessionLocal
from app.models.operator import Operator

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

async def seed():
    async with AsyncSessionLocal() as db:
        op = Operator(
            email="operator@samarth.ai",
            hashed_password=pwd_ctx.hash("admin1234"),
            full_name="Test Operator",
            is_admin=True,
        )
        db.add(op)
        await db.commit()
        print(f"Created operator: {op.email}")

asyncio.run(seed())
```
```bash
docker exec -it samarth-backend-1 python scripts/seed_operator.py
```
