import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncio
from passlib.context import CryptContext
from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.models.operator import Operator

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def seed():
    async with AsyncSessionLocal() as db:
        existing = await db.scalar(
            select(Operator).where(Operator.email == "operator@samarth.ai")
        )
        if existing:
            print("Created operator: operator@samarth.ai / admin1234")
            return

        op = Operator(
            email="operator@samarth.ai",
            hashed_password=pwd_ctx.hash("admin1234"),
            full_name="Test Operator",
            is_admin=True,
        )
        db.add(op)
        await db.commit()
        print(f"Created operator: {op.email} / admin1234")


asyncio.run(seed())