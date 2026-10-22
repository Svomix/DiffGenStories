import uuid
from typing import Generic, Optional, Sequence, Type, TypeVar, List

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.interfaces import LoaderOption

from src.db import IdBase

ModelType = TypeVar('ModelType', bound=IdBase)


class BaseDAO(Generic[ModelType]):
    def __init__(self, model: Type[ModelType], session: AsyncSession):
        self.model = model
        self.session = session

    async def get_by_id(self, id: uuid.UUID) -> Optional[ModelType]:
        return await self.session.get(self.model, id)

    async def get_all(
        self, offset: int = 0, limit: int = 50
    ) -> Sequence[ModelType]:
        stmt = select(self.model).offset(offset).limit(limit)
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def create(self, relationship_options: Optional[List[LoaderOption]] = None, **data) -> ModelType:
        obj = self.model(**data)
        self.session.add(obj)
        await self.session.flush()
        if relationship_options:
            stmt = select(self.model).where(self.model.id == obj.id).options(*relationship_options)
            res = await self.session.execute(stmt)
            return res.scalar_one_or_none()
        return obj

    async def update(self, id: uuid.UUID, **data) -> Optional[ModelType]:
        if not data:
            return await self.get_by_id(id)
        stmt = update(self.model).where(self.model.id == id).values(**data).returning(self.model)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def delete(self, id: uuid.UUID) -> Optional[ModelType]:
        obj = await self.get_by_id(id)
        if obj:
            await self.session.delete(obj)
            await self.session.flush()
        return obj

    async def count(self) -> int:
        from sqlalchemy import func
        stmt = select(func.count()).select_from(self.model)
        res = await self.session.execute(stmt)
        return res.scalar_one() or 0
