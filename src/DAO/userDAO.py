import uuid
from typing import Optional, Sequence

from pydantic import EmailStr
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.DAO.baseDAO import BaseDAO
from src.models import Story, User


class UserDAO(BaseDAO[User]):
    def __init__(self, session: AsyncSession):
        super().__init__(User, session)

    async def get_by_email(self, email: EmailStr) -> Optional[User]:
        stmt = select(self.model).where(self.model.email == email)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_username(self, username: str) -> Optional[User]:
        stmt = select(self.model).where(self.model.username == username)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_role(self, role: str) -> Sequence[User]:
        stmt = select(self.model).where(self.model.role == role)
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def update_by_email(self, email: EmailStr, **data) -> Optional[User]:
        if not data:
            return await self.get_by_email(email)
        stmt = update(self.model).where(self.model.email == email).values(**data).returning(self.model)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_user_with_characters(self, user_id: uuid.UUID) -> Optional[User]:
        stmt = select(self.model).where(self.model.id == user_id).options(selectinload(self.model.characters))
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_user_with_stories(self, user_id: uuid.UUID) -> Optional[User]:
        stmt = select(self.model).where(self.model.id == user_id).options(selectinload(self.model.stories))
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_user_with_stories_and_scenes(self, user_id: uuid.UUID) -> Optional[User]:
        stmt = (
            select(self.model)
            .where(self.model.id == user_id)
            .options(selectinload(self.model.stories).selectinload(Story.scenes))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()
