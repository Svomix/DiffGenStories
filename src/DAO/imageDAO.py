import uuid
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.DAO.baseDAO import BaseDAO
from src.models import Image, Scene


class ImageDAO(BaseDAO[Image]):
    def __init__(self, session: AsyncSession):
        super().__init__(Image, session)

    async def get_by_scene_id(self, scene_id: uuid.UUID) -> Sequence[Image]:
        stmt = select(self.model).where(self.model.scene_id == scene_id)
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_image_with_scene_and_story(self, image_id: uuid.UUID) -> Optional[Image]:
        stmt = (
            select(self.model)
            .where(self.model.id == image_id)
            .options(joinedload(self.model.scene).joinedload(Scene.story))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()
