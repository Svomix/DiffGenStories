import uuid
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.DAO.baseDAO import BaseDAO
from src.models import Scene


class SceneDAO(BaseDAO[Scene]):
    def __init__(self, session: AsyncSession):
        super().__init__(Scene, session)

    async def get_by_story_id(
        self, story_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[Scene]:
        stmt = (
            select(self.model)
            .where(self.model.story_id == story_id)
            .order_by(self.model.seq_num)
            .options(selectinload(self.model.images))
            .limit(limit)
            .offset(offset)
        )
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_scene_with_images(self, scene_id: uuid.UUID) -> Optional[Scene]:
        stmt = (
            select(self.model)
            .where(self.model.id == scene_id)
            .options(selectinload(self.model.images))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_scene_with_story(self, scene_id: uuid.UUID) -> Optional[Scene]:
        stmt = (
            select(self.model)
            .where(self.model.id == scene_id)
            .options(joinedload(self.model.story))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_scene_with_story_and_images(self, scene_id: uuid.UUID) -> Optional[Scene]:
        stmt = (
            select(self.model)
            .where(self.model.id == scene_id)
            .options(
                joinedload(self.model.story),
                selectinload(self.model.images),
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()
