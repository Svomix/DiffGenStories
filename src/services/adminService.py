import uuid
from typing import Sequence

from fastapi import HTTPException, status

from src.DAO.imageDAO import ImageDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.DAO.userDAO import UserDAO
from src.DTO.storyDTO import StoryDetailResponseDTO
from src.DTO.userDTO import SystemStatsDTO, UserResponseDTO
from src.models import UserRole


class AdminService:
    def __init__(
        self,
        user_dao: UserDAO,
        story_dao: StoryDAO,
        scene_dao: SceneDAO,
        image_dao: ImageDAO,
    ):
        self.user_dao = user_dao
        self.story_dao = story_dao
        self.scene_dao = scene_dao
        self.image_dao = image_dao

    async def get_system_stats(self) -> SystemStatsDTO:
        users_count = await self.user_dao.count()
        stories_count = await self.story_dao.count()
        scenes_count = await self.scene_dao.count()
        images_count = await self.image_dao.count()
        return SystemStatsDTO(
            users_count=users_count,
            stories_count=stories_count,
            scenes_count=scenes_count,
            images_count=images_count,
        )

    async def get_all_users(
        self,
        limit: int = 50,
        offset: int = 0,
        role: UserRole | None = None,
    ) -> Sequence[UserResponseDTO]:
        if role is not None:
            users = await self.user_dao.get_by_role(role.value)
            users = users[offset : offset + limit]
        else:
            users = await self.user_dao.get_all(offset=offset, limit=limit)
        return [UserResponseDTO.model_validate(u) for u in users]

    async def update_user_role(self, user_id: uuid.UUID, new_role: UserRole) -> UserResponseDTO:
        user = await self.user_dao.get_by_id(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

        updated = await self.user_dao.update(id=user_id, role=new_role)
        return UserResponseDTO.model_validate(updated)

    async def get_all_stories(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[StoryDetailResponseDTO]:
        stories = await self.story_dao.get_all_stories_with_relations(limit=limit, offset=offset)
        return [StoryDetailResponseDTO.model_validate(s) for s in stories]
