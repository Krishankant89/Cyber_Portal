# SAMARTH-AI — Project Overview

> **AI-Powered Cybercrime Reporting Platform**
> WhatsApp-first interface that converts voice complaints into formal FIRs, blocks bank accounts in one click, and surfaces real-time context to 1930 helpline operators.

---

## Problem Statement

After a financial scam or cybercrime, victims have a **"golden hour"** in which freezing bank accounts or filing an FIR can recover funds. Existing government portals (cybercrime.gov.in, 1930 helpline) are:

- Difficult to navigate under panic
- Require desktop access and form-filling
- Provide no feedback loop to the victim
- Give operators no structured complaint context on intake

## Solution

A WhatsApp-native reporting pipeline that:

1. Accepts a voice note or text from the victim
2. Transcribes (Whisper) and formalises (GPT-4o) it into a structured complaint
3. Triggers one-click bank account block + FIR draft
4. Keeps victim informed via WhatsApp status updates
5. Gives 1930 operators a live dashboard with full complaint context

---

## Repository Structure

```
samarth-ai/
├── backend/                  # FastAPI core API + Celery workers
│   ├── app/
│   │   ├── api/              # Route handlers
│   │   ├── core/             # Config, security, logging
│   │   ├── models/           # SQLAlchemy ORM models
│   │   ├── services/         # Whisper, GPT, WhatsApp, bank API clients
│   │   ├── tasks/            # Celery async task definitions
│   │   └── main.py
│   ├── Dockerfile
│   └── requirements.txt
├── dashboard/                # Next.js operator dashboard
│   ├── app/
│   │   ├── (auth)/
│   │   ├── complaints/
│   │   ├── operators/
│   │   └── analytics/
│   ├── components/
│   ├── lib/
│   ├── Dockerfile
│   └── package.json
├── infra/
│   ├── docker-compose.yml    # Local full-stack dev
│   ├── nginx/
│   │   └── nginx.conf
│   └── k8s/                  # Kubernetes manifests (Phase 4)
│       ├── backend-deployment.yaml
│       ├── dashboard-deployment.yaml
│       ├── redis-statefulset.yaml
│       └── postgres-statefulset.yaml
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── deploy.yml
├── docs/
│   ├── architecture.md
│   ├── api-reference.md
│   └── whatsapp-flow.md
└── README.md
```

---

## Tech Stack Summary

| Layer | Technology |
|---|---|
| WhatsApp Interface | Meta Cloud API (WhatsApp Business API) |
| Speech-to-Text | OpenAI Whisper (API) |
| Complaint Generation | GPT-4o via OpenAI API |
| Backend API | FastAPI (Python 3.12) |
| Async Task Queue | Celery + Redis |
| Session State | Redis |
| Primary Database | PostgreSQL 16 |
| File/Audio Storage | Cloudflare R2 (S3-compatible) |
| Operator Dashboard | Next.js 14 + TailwindCSS + shadcn/ui |
| Real-time Push | Server-Sent Events (SSE) |
| Auth (operators) | JWT + bcrypt |
| Containerisation | Docker + Docker Compose |
| Reverse Proxy | Nginx |
| CI/CD | GitHub Actions |
| Monitoring | Prometheus + Grafana (Phase 4) |

---

## Implementation Phases

| Phase | Focus | Deliverable |
|---|---|---|
| 1 | Project scaffold + DB schema + Docker Compose | Running local stack |
| 2 | WhatsApp webhook + Whisper + GPT-4o pipeline | Voice → complaint JSON |
| 3 | Operator dashboard (Next.js) + SSE real-time | Live complaint feed |
| 4 | Security hardening + audit logging + rate limiting | Production-ready backend |
| 5 | CI/CD + Kubernetes manifests + README | Portfolio-deployable |

---

## Environment Variables (master list)

```env
# App
APP_ENV=development
SECRET_KEY=<32-byte random string>
ALLOWED_ORIGINS=http://localhost:3000

# OpenAI
OPENAI_API_KEY=<key>

# WhatsApp Business API
WHATSAPP_VERIFY_TOKEN=<token>
WHATSAPP_ACCESS_TOKEN=<token>
WHATSAPP_PHONE_NUMBER_ID=<id>

# PostgreSQL
POSTGRES_USER=samarth
POSTGRES_PASSWORD=<password>
POSTGRES_DB=samarth_db
DATABASE_URL=postgresql+asyncpg://samarth:<password>@postgres:5432/samarth_db

# Redis
REDIS_URL=redis://redis:6379/0

# Cloudflare R2
R2_ACCOUNT_ID=<id>
R2_ACCESS_KEY_ID=<key>
R2_SECRET_ACCESS_KEY=<secret>
R2_BUCKET_NAME=samarth-audio

# Operator Auth
JWT_SECRET=<32-byte random string>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=480
```
