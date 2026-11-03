import uuid
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.DAO.baseDAO import BaseDAO
from src.models import Character, Scene, Story


class StoryDAO(BaseDAO[Story]):
    def __init__(self, session: AsyncSession):
        super().__init__(Story, session)

    async def get_by_user_id(
            self,
            user_id: uuid.UUID,
            status: Optional[str] = None,
            limit: int = 50,
            offset: int = 0,
    ) -> Sequence[Story]:
        stmt = (
            select(self.model)
            .where(self.model.user_id == user_id)
            .options(selectinload(self.model.characters))
            .order_by(self.model.created_at.desc())
        )
        if status:
            stmt = stmt.where(self.model.status == status)
        stmt = stmt.limit(limit).offset(offset)
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_all_stories_with_relations(
            self,
            limit: int = 50,
            offset: int = 0,
    ) -> Sequence[Story]:
        stmt = (
            select(self.model)
            .options(selectinload(self.model.characters), selectinload(self.model.scenes))
            .order_by(self.model.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_story_with_scenes(self, story_id: uuid.UUID) -> Optional[Story]:
        stmt = (
            select(self.model)
            .where(self.model.id == story_id)
            .options(selectinload(self.model.scenes))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_story_with_characters(self, story_id: uuid.UUID) -> Optional[Story]:
        stmt = (
            select(self.model)
            .where(self.model.id == story_id)
            .options(selectinload(self.model.characters))
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_story_with_scenes_and_images(self, story_id: uuid.UUID) -> Optional[Story]:
        stmt = (
            select(self.model)
            .where(self.model.id == story_id)
            .options(
                selectinload(self.model.scenes).selectinload(Scene.images),
                selectinload(self.model.characters),
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def update_characters(self, story: Story, characters: Sequence[Character]) -> Story:
        story.characters = list(characters)
        await self.session.flush()
        return story

    async def add_character(self, story: Story, character: Character) -> Story:
        if character not in story.characters:
            story.characters.append(character)
            await self.session.flush()
        return story

    async def remove_character(self, story: Story, character: Character) -> Story:
        if character in story.characters:
            story.characters.remove(character)
            await self.session.flush()
        return story
