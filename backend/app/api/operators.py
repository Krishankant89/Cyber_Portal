import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from jose import jwt
from passlib.context import CryptContext
from app.db.session import get_db
from app.models.operator import Operator
from app.core.config import settings
from app.core.actions import AuditAction
from app.core.limiter import limiter
from app.api.deps import get_current_operator
from app.services.audit import AuditService
from pydantic import BaseModel

router  = APIRouter(tags=["Operators"])
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
DUMMY_HASH = pwd_ctx.hash(secrets.token_urlsafe(32))


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class OperatorOut(BaseModel):
    id: str
    email: str
    full_name: str
    is_admin: bool

    model_config = {"from_attributes": True}


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
async def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Operator).where(Operator.email == form.username)
    )
    operator = result.scalar_one_or_none()
    password_valid = pwd_ctx.verify(
        form.password,
        operator.hashed_password if operator else DUMMY_HASH,
    )
    audit = AuditService(db)
    ip_address = request.client.host if request.client else None

    if not operator or not password_valid:
        await audit.log(
            action=AuditAction.OPERATOR_LOGIN_FAIL,
            detail={"email": form.username},
            ip_address=ip_address,
            actor_type="operator",
            outcome="failure",
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not operator.is_active:
        await audit.log(
            action=AuditAction.OPERATOR_LOGIN_FAIL,
            detail={"email": form.username, "reason": "account_disabled"},
            ip_address=ip_address,
            actor_type="operator",
            outcome="failure",
        )
        await db.commit()
        raise HTTPException(status_code=403, detail="Account disabled")

    await audit.log(
        action=AuditAction.OPERATOR_LOGIN,
        operator_id=operator.id,
        detail={"email": form.username},
        ip_address=ip_address,
        actor_type="operator",
    )
    await db.commit()

    payload = {
        "sub": str(operator.id),
        "email": operator.email,
        "is_admin": operator.is_admin,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
    }
    token = jwt.encode(
        payload,
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    return TokenResponse(access_token=token)


@router.get("/me", response_model=OperatorOut)
async def get_me(
    operator: Operator = Depends(get_current_operator),
):
    return operator
