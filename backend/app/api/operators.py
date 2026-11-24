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
from app.api.deps import get_current_operator
from pydantic import BaseModel

router  = APIRouter(tags=["Operators"])
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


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
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Operator).where(Operator.email == form.username)
    )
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
