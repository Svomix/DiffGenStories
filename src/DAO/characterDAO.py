import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.DAO.baseDAO import BaseDAO
from src.models import Character


class CharacterDAO(BaseDAO[Character]):
    def __init__(self, session: AsyncSession):
        super().__init__(Character, session)

    async def get_by_user_id(
        self, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[Character]:
        stmt = select(self.model).where(self.model.user_id == user_id).order_by(self.model.created_at.desc()).limit(limit).offset(offset)
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_by_character_name(
        self, character_name: str, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[Character]:
        stmt = (
            select(self.model)
            .where(self.model.name.ilike(f"%{character_name}%"), self.model.user_id == user_id)
            .order_by(self.model.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_all_characters(
        self, name: str | None = None, limit: int = 50, offset: int = 0
    ) -> Sequence[Character]:
        stmt = select(self.model).order_by(self.model.created_at.desc())
        if name:
            stmt = stmt.where(self.model.name.ilike(f"%{name}%"))
        stmt = stmt.limit(limit).offset(offset)
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_by_ids(self, ids: Sequence[uuid.UUID], user_id: uuid.UUID | None = None) -> Sequence[Character]:
        if not ids:
            return []
        stmt = select(self.model).where(self.model.id.in_(ids))
        if user_id is not None:
            stmt = stmt.where(self.model.user_id == user_id)
        res = await self.session.execute(stmt)
        return res.scalars().all()
