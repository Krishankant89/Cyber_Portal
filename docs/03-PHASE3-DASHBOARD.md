# Phase 3 — Operator Dashboard (Next.js + SSE Real-time)

## Goals
- JWT-authenticated operator login
- Live complaint feed via Server-Sent Events (SSE)
- Complaint detail view with audio playback + formal complaint text
- Status update actions (escalate, resolve, reject)
- Basic analytics page

---

## 3.1 — Backend: Complaints API + SSE Endpoint

### `backend/app/api/complaints.py`
```python
import json
import asyncio
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from app.db.session import get_db
from app.models.complaint import Complaint, ComplaintStatus
from app.models.audit_log import AuditLog
from app.api.deps import get_current_operator
from app.models.operator import Operator
from app.services.sse import sse_broadcaster
from pydantic import BaseModel

router = APIRouter(tags=["Complaints"])


class StatusUpdate(BaseModel):
    status: ComplaintStatus
    note: str | None = None


@router.get("/")
async def list_complaints(
    status: ComplaintStatus | None = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    _: Operator = Depends(get_current_operator),
):
    q = select(Complaint).order_by(desc(Complaint.created_at)).limit(limit).offset(offset)
    if status:
        q = q.where(Complaint.status == status)
    result = await db.execute(q)
    complaints = result.scalars().all()
    return {"complaints": [c.__dict__ for c in complaints], "total": len(complaints)}


@router.get("/{complaint_id}")
async def get_complaint(
    complaint_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: Operator = Depends(get_current_operator),
):
    result = await db.execute(select(Complaint).where(Complaint.id == complaint_id))
    complaint = result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    return complaint


@router.patch("/{complaint_id}/status")
async def update_status(
    complaint_id: UUID,
    body: StatusUpdate,
    db: AsyncSession = Depends(get_db),
    operator: Operator = Depends(get_current_operator),
):
    result = await db.execute(select(Complaint).where(Complaint.id == complaint_id))
    complaint = result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(404, "Complaint not found")

    old_status = complaint.status
    complaint.status = body.status
    complaint.assigned_operator_id = operator.id

    # Audit log
    log = AuditLog(
        complaint_id=complaint.id,
        operator_id=operator.id,
        action="STATUS_CHANGE",
        detail=json.dumps({"from": old_status.value, "to": body.status.value, "note": body.note}),
    )
    db.add(log)
    await db.commit()

    # Broadcast to SSE subscribers
    await sse_broadcaster.publish({
        "event": "status_update",
        "complaint_id": str(complaint_id),
        "new_status": body.status.value,
    })

    return {"ok": True, "status": body.status}


@router.get("/stream")
async def sse_stream(
    request: Request,
    _: Operator = Depends(get_current_operator),
):
    """Server-Sent Events endpoint for real-time complaint updates."""
    async def event_generator():
        queue = await sse_broadcaster.subscribe()
        try:
            yield "data: {\"event\": \"connected\"}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(message)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            await sse_broadcaster.unsubscribe(queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
```

### `backend/app/services/sse.py`
```python
import asyncio

class SSEBroadcaster:
    def __init__(self):
        self._subscribers: list[asyncio.Queue] = []

    async def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.append(q)
        return q

    async def unsubscribe(self, queue: asyncio.Queue):
        self._subscribers.remove(queue)

    async def publish(self, message: dict):
        for q in self._subscribers:
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                pass  # Drop if consumer is slow

sse_broadcaster = SSEBroadcaster()
```

### `backend/app/api/operators.py`
```python
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from jose import jwt
from passlib.context import CryptContext
from app.db.session import get_db
from app.models.operator import Operator
from app.core.config import settings
from pydantic import BaseModel

router  = APIRouter(tags=["Operators"])
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/login", response_model=TokenResponse)
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Operator).where(Operator.email == form.username))
    operator = result.scalar_one_or_none()

    if not operator or not pwd_ctx.verify(form.password, operator.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not operator.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    payload = {
        "sub": str(operator.id),
        "email": operator.email,
        "is_admin": operator.is_admin,
        "exp": datetime.utcnow() + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return TokenResponse(access_token=token)


@router.get("/me")
async def get_me(operator: Operator = Depends(get_current_operator)):
    return operator
```

### `backend/app/api/deps.py`
```python
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from uuid import UUID
from app.db.session import get_db
from app.models.operator import Operator
from app.core.config import settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/operators/login")

async def get_current_operator(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> Operator:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        operator_id = UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")

    result = await db.execute(select(Operator).where(Operator.id == operator_id))
    operator = result.scalar_one_or_none()
    if not operator or not operator.is_active:
        raise HTTPException(status_code=401, detail="Operator not found or inactive")
    return operator
```

---

## 3.2 — Next.js Dashboard

### `dashboard/package.json` (key deps)
```json
{
  "dependencies": {
    "next": "14.2.4",
    "react": "^18",
    "react-dom": "^18",
    "tailwindcss": "^3.4",
    "@shadcn/ui": "latest",
    "lucide-react": "^0.383.0",
    "swr": "^2.2.5",
    "jose": "^5.3.0",
    "date-fns": "^3.6.0"
  }
}
```

### `dashboard/.env.local`
```env
NEXT_PUBLIC_API_URL=http://localhost/api/v1
```

### `dashboard/app/layout.tsx`
```tsx
import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "SAMARTH-AI — Operator Dashboard",
  description: "Cybercrime complaint management for 1930 operators",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={inter.className}>{children}</body>
    </html>
  );
}
```

### `dashboard/app/(auth)/login/page.tsx`
```tsx
"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    const form = new URLSearchParams();
    form.append("username", email);
    form.append("password", password);

    const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/operators/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString(),
    });

    if (!res.ok) {
      setError("Invalid credentials");
      return;
    }

    const { access_token } = await res.json();
    localStorage.setItem("token", access_token);
    router.push("/complaints");
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-950">
      <div className="bg-gray-900 p-8 rounded-xl w-full max-w-sm shadow-xl">
        <h1 className="text-2xl font-bold text-white mb-2">SAMARTH-AI</h1>
        <p className="text-gray-400 mb-6 text-sm">Operator Login</p>
        {error && <p className="text-red-400 text-sm mb-4">{error}</p>}
        <form onSubmit={handleLogin} className="space-y-4">
          <input
            type="email"
            placeholder="Email"
            value={email}
            onChange={e => setEmail(e.target.value)}
            className="w-full px-4 py-2 rounded-lg bg-gray-800 text-white border border-gray-700 focus:outline-none focus:border-blue-500"
            required
          />
          <input
            type="password"
            placeholder="Password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            className="w-full px-4 py-2 rounded-lg bg-gray-800 text-white border border-gray-700 focus:outline-none focus:border-blue-500"
            required
          />
          <button
            type="submit"
            className="w-full bg-blue-600 hover:bg-blue-700 text-white py-2 rounded-lg font-medium transition"
          >
            Sign In
          </button>
        </form>
      </div>
    </div>
  );
}
```

### `dashboard/app/complaints/page.tsx`
```tsx
"use client";
import { useEffect, useState, useRef } from "react";
import { formatDistanceToNow } from "date-fns";

const STATUS_COLORS: Record<string, string> = {
  received:       "bg-blue-500/20 text-blue-300",
  transcribing:   "bg-yellow-500/20 text-yellow-300",
  formalising:    "bg-orange-500/20 text-orange-300",
  pending_review: "bg-purple-500/20 text-purple-300",
  escalated:      "bg-red-500/20 text-red-300",
  resolved:       "bg-green-500/20 text-green-300",
  rejected:       "bg-gray-500/20 text-gray-300",
};

export default function ComplaintsPage() {
  const [complaints, setComplaints] = useState<any[]>([]);
  const [token]                     = useState(() => typeof window !== "undefined" ? localStorage.getItem("token") : null);
  const API                         = process.env.NEXT_PUBLIC_API_URL;
  const eventSourceRef              = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!token) return;

    // Initial fetch
    fetch(`${API}/complaints/?limit=100`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(r => r.json())
      .then(d => setComplaints(d.complaints));

    // SSE for real-time updates
    const es = new EventSource(`${API}/complaints/stream?token=${token}`);
    es.onmessage = (e) => {
      const data = JSON.parse(e.data);
      if (data.event === "new_complaint") {
        setComplaints(prev => [data.complaint, ...prev]);
      } else if (data.event === "status_update") {
        setComplaints(prev =>
          prev.map(c =>
            c.id === data.complaint_id ? { ...c, status: data.new_status } : c
          )
        );
      }
    };
    eventSourceRef.current = es;
    return () => es.close();
  }, [token]);

  return (
    <div className="min-h-screen bg-gray-950 text-white p-6">
      <div className="max-w-6xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold">Complaints</h1>
          <span className="text-sm text-green-400 flex items-center gap-1">
            <span className="w-2 h-2 bg-green-400 rounded-full animate-pulse inline-block" />
            Live
          </span>
        </div>

        <div className="space-y-3">
          {complaints.map((c) => (
            <a
              key={c.id}
              href={`/complaints/${c.id}`}
              className="block bg-gray-900 rounded-xl p-5 hover:bg-gray-800 transition border border-gray-800"
            >
              <div className="flex items-start justify-between">
                <div>
                  <p className="font-mono text-sm text-gray-400">#{c.id.slice(0, 8).toUpperCase()}</p>
                  <p className="font-semibold mt-1">{c.crime_category ?? "Uncategorised"}</p>
                  <p className="text-gray-400 text-sm mt-1 line-clamp-2">{c.formal_complaint?.slice(0, 120)}...</p>
                </div>
                <div className="text-right flex flex-col items-end gap-2">
                  <span className={`text-xs px-2 py-1 rounded-full font-medium ${STATUS_COLORS[c.status]}`}>
                    {c.status.replace("_", " ").toUpperCase()}
                  </span>
                  <span className="text-gray-500 text-xs">
                    {formatDistanceToNow(new Date(c.created_at))} ago
                  </span>
                  {c.suspected_amount && (
                    <span className="text-red-400 font-semibold text-sm">₹{c.suspected_amount}</span>
                  )}
                </div>
              </div>
            </a>
          ))}
        </div>
      </div>
    </div>
  );
}
```

### `dashboard/app/complaints/[id]/page.tsx`
```tsx
"use client";
import { useEffect, useState } from "react";

const ACTIONS = ["escalated", "resolved", "rejected"] as const;

export default function ComplaintDetail({ params }: { params: { id: string } }) {
  const [complaint, setComplaint] = useState<any>(null);
  const [token]                   = useState(() => localStorage.getItem("token"));
  const API                       = process.env.NEXT_PUBLIC_API_URL;

  useEffect(() => {
    fetch(`${API}/complaints/${params.id}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(r => r.json())
      .then(setComplaint);
  }, [params.id]);

  async function updateStatus(status: string) {
    await fetch(`${API}/complaints/${params.id}/status`, {
      method: "PATCH",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ status }),
    });
    setComplaint((prev: any) => ({ ...prev, status }));
  }

  if (!complaint) return <div className="p-8 text-white">Loading...</div>;

  return (
    <div className="min-h-screen bg-gray-950 text-white p-6">
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="bg-gray-900 rounded-xl p-6 border border-gray-800">
          <p className="text-gray-400 font-mono text-sm">#{complaint.id.slice(0, 8).toUpperCase()}</p>
          <h1 className="text-xl font-bold mt-1">{complaint.crime_category}</h1>
          <div className="grid grid-cols-2 gap-4 mt-4 text-sm">
            <div><span className="text-gray-400">Phone:</span> <span>{complaint.victim_phone}</span></div>
            <div><span className="text-gray-400">Amount:</span> <span className="text-red-400 font-semibold">₹{complaint.suspected_amount ?? "N/A"}</span></div>
            <div><span className="text-gray-400">UPI:</span> <span>{complaint.suspected_upi ?? "N/A"}</span></div>
            <div><span className="text-gray-400">Account:</span> <span>{complaint.suspected_account ?? "N/A"}</span></div>
          </div>
        </div>

        <div className="bg-gray-900 rounded-xl p-6 border border-gray-800">
          <h2 className="font-semibold mb-3 text-gray-300">Raw Transcript</h2>
          <p className="text-gray-400 text-sm leading-relaxed">{complaint.raw_transcript}</p>
        </div>

        <div className="bg-gray-900 rounded-xl p-6 border border-gray-800">
          <h2 className="font-semibold mb-3">Formal Complaint</h2>
          <p className="text-sm leading-relaxed whitespace-pre-wrap">{complaint.formal_complaint}</p>
        </div>

        <div className="flex gap-3">
          {ACTIONS.map(action => (
            <button
              key={action}
              onClick={() => updateStatus(action)}
              disabled={complaint.status === action}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
                action === "escalated" ? "bg-red-600 hover:bg-red-700" :
                action === "resolved"  ? "bg-green-600 hover:bg-green-700" :
                                         "bg-gray-700 hover:bg-gray-600"
              } disabled:opacity-40`}
            >
              {action.charAt(0).toUpperCase() + action.slice(1)}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
```

---

## Phase 3 Checklist

- [ ] `POST /api/v1/operators/login` returns valid JWT
- [ ] `GET /api/v1/complaints/` returns paginated list (auth-gated)
- [ ] `PATCH /api/v1/complaints/{id}/status` updates DB + writes audit log
- [ ] `GET /api/v1/complaints/stream` sends SSE `keepalive` every 15s
- [ ] Dashboard login page works, token stored in localStorage
- [ ] Complaints list page renders all complaints with status badges
- [ ] New complaint appears in real-time (SSE) without page refresh
- [ ] Detail page shows transcript, formal complaint, and action buttons
- [ ] Status update from dashboard reflected immediately in UI
