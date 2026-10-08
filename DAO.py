import uuid
from typing import Generic, Optional, Sequence, Type, TypeVar, List

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.interfaces import LoaderOption

from db import IdBase
from models import Character, Image, Scene, Story, User

ModelType = TypeVar('ModelType', bound=IdBase)


class BaseDAO(Generic[ModelType]):
    def __init__(self, model: Type[ModelType]):
        self.model = model

    async def get_by_id(self, session: AsyncSession, id: uuid.UUID) -> Optional[ModelType]:
        return await session.get(self.model, id)

    async def get_all(
        self, session: AsyncSession, offset: int = 0, limit: int = 50
    ) -> Sequence[ModelType]:
        stmt = select(self.model).offset(offset).limit(limit)
        res = await session.execute(stmt)
        return res.scalars().all()

    async def create(self, session: AsyncSession, relationship_options: Optional[List[LoaderOption]] = None, **data) -> ModelType:
        obj = self.model(**data)
        session.add(obj)
        await session.flush()
        if relationship_options:
            stmt = select(self.model).where(self.model.id == obj.id).options(*relationship_options)
            res = await session.execute(stmt)
            return res.scalar_one_or_none()
        return obj

    async def update(self, session: AsyncSession, id: uuid.UUID, **data) -> Optional[ModelType]:
        if not data:
            return await self.get_by_id(session, id)
        stmt = update(self.model).where(self.model.id == id).values(**data).returning(self.model)
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def delete(self, session: AsyncSession, id: uuid.UUID) -> Optional[ModelType]:
        obj = await self.get_by_id(session, id)
        if obj:
            await session.delete(obj)
            await session.flush()
        return obj


class UserDAO(BaseDAO[User]):
    def __init__(self):
        super().__init__(User)

    async def get_by_email(self, session: AsyncSession, email: str) -> Optional[User]:
        stmt = select(self.model).where(self.model.email == email)
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_username(self, session: AsyncSession, username: str) -> Optional[User]:
        stmt = select(self.model).where(self.model.username == username)
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_role(self, session: AsyncSession, role: str) -> Sequence[User]:
        stmt = select(self.model).where(self.model.role == role)
        res = await session.execute(stmt)
        return res.scalars().all()

    async def update_by_email(self, session: AsyncSession, email: str, **data) -> Optional[User]:
        if not data:
            return await self.get_by_email(session, email)
        stmt = update(self.model).where(self.model.email == email).values(**data).returning(self.model)
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_user_with_characters(self, session: AsyncSession, user_id: uuid.UUID) -> Optional[User]:
        stmt = select(self.model).where(self.model.id == user_id).options(selectinload(self.model.characters))
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_user_with_stories(self, session: AsyncSession, user_id: uuid.UUID) -> Optional[User]:
        stmt = select(self.model).where(self.model.id == user_id).options(selectinload(self.model.stories))
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_user_with_stories_and_scenes(self, session: AsyncSession, user_id: uuid.UUID) -> Optional[User]:
        stmt = (
            select(self.model)
            .where(self.model.id == user_id)
            .options(selectinload(self.model.stories).selectinload(Story.scenes))
        )
        res = await session.execute(stmt)
        return res.scalar_one_or_none()


class CharacterDAO(BaseDAO[Character]):
    def __init__(self):
        super().__init__(Character)

    async def get_by_user_id(self, session: AsyncSession, user_id: uuid.UUID) -> Sequence[Character]:
        stmt = select(self.model).where(self.model.user_id == user_id)
        res = await session.execute(stmt)
        return res.scalars().all()


class StoryDAO(BaseDAO[Story]):
    def __init__(self):
        super().__init__(Story)

    async def get_by_user_id(self, session: AsyncSession, user_id: uuid.UUID) -> Sequence[Story]:
        stmt = select(self.model).where(self.model.user_id == user_id)
        res = await session.execute(stmt)
        return res.scalars().all()

    async def get_story_with_scenes(self, session: AsyncSession, story_id: uuid.UUID) -> Optional[Story]:
        stmt = select(self.model).where(self.model.id == story_id).options(selectinload(self.model.scenes))
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_story_with_characters(self, session: AsyncSession, story_id: uuid.UUID) -> Optional[Story]:
        stmt = select(self.model).where(self.model.id == story_id).options(selectinload(self.model.characters))
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_story_with_scenes_and_images(self, session: AsyncSession, story_id: uuid.UUID) -> Optional[Story]:
        stmt = (
            select(self.model)
            .where(self.model.id == story_id)
            .options(
                selectinload(self.model.scenes).selectinload(Scene.images),
                selectinload(self.model.characters),
            )
        )
        res = await session.execute(stmt)
        return res.scalar_one_or_none()


class SceneDAO(BaseDAO[Scene]):
    def __init__(self):
        super().__init__(Scene)

    async def get_by_story_id(self, session: AsyncSession, story_id: uuid.UUID) -> Sequence[Scene]:
        stmt = (
            select(self.model)
            .where(self.model.story_id == story_id)
            .order_by(self.model.seq_num)
            .options(selectinload(self.model.images))
        )
        res = await session.execute(stmt)
        return res.scalars().all()


class ImageDAO(BaseDAO[Image]):
    def __init__(self):
        super().__init__(Image)

    async def get_by_scene_id(self, session: AsyncSession, scene_id: uuid.UUID) -> Sequence[Image]:
        stmt = select(self.model).where(self.model.scene_id == scene_id)
        res = await session.execute(stmt)
        return res.scalars().all()