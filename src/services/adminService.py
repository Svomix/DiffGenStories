import logging
import os
from pathlib import Path
import shutil
import uuid
from typing import Sequence

from fastapi import HTTPException, status

from src.DAO.characterDAO import CharacterDAO
from src.DAO.imageDAO import ImageDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.DAO.userDAO import UserDAO
from src.DTO.characterDTO import CharacterResponseDTO
from src.DTO.storyDTO import StoryDetailResponseDTO
from src.DTO.userDTO import (
    QueuePurgeResponseDTO,
    QueueStatsDTO,
    StorageStatsDTO,
    SystemStatsDTO,
    UserResponseDTO,
)
from src.broker import EVENT_QUEUE_PURGED, NotificationEventMessage, RabbitMQBroker
from src.models import User, UserRole

logger = logging.getLogger("AdminService")


class AdminService:
    def __init__(
        self,
        user_dao: UserDAO,
        story_dao: StoryDAO,
        scene_dao: SceneDAO,
        image_dao: ImageDAO,
        character_dao: CharacterDAO,
        broker: RabbitMQBroker,
    ):
        self.user_dao = user_dao
        self.story_dao = story_dao
        self.scene_dao = scene_dao
        self.image_dao = image_dao
        self.character_dao = character_dao
        self.broker=broker

    async def get_system_stats(self) -> SystemStatsDTO:
        users_count = await self.user_dao.count()
        stories_count = await self.story_dao.count()
        scenes_count = await self.scene_dao.count()
        images_count = await self.image_dao.count()

        storage_path = Path(os.getenv("SHARED_STORAGE_DIR", "/shared_storage/images"))
        if not storage_path.exists():
            storage_path = Path("shared_storage/images")

        storage_stats = None
        if storage_path.exists():
            try:
                usage = shutil.disk_usage(storage_path)
                storage_stats = StorageStatsDTO(
                    total_bytes=usage.total,
                    used_bytes=usage.used,
                    free_bytes=usage.free,
                    total_gb=round(usage.total / (1024**3), 2),
                    used_gb=round(usage.used / (1024**3), 2),
                    free_gb=round(usage.free / (1024**3), 2),
                )
            except Exception as e:
                logger.warning(f"Ошибка получения информации о дисковом пространстве: {e}")

        queues_stats = None
        if self.broker:
            try:
                raw_queues = await self.broker.get_queues_stats()
                queues_stats = [QueueStatsDTO(**q) for q in raw_queues]
            except Exception as e:
                logger.warning(f"Ошибка получения статистики очередей RabbitMQ: {e}")

        return SystemStatsDTO(
            users_count=users_count,
            stories_count=stories_count,
            scenes_count=scenes_count,
            images_count=images_count,
            storage=storage_stats,
            queues=queues_stats,
        )

    async def get_queues_stats(self) -> list[QueueStatsDTO]:
        if not self.broker:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Брокер сообщений не инициализирован",
            )
        try:
            raw_queues = await self.broker.get_queues_stats()
            return [QueueStatsDTO(**q) for q in raw_queues]
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Не удалось получить статистику очередей RabbitMQ: {e}",
            )

    async def purge_queue(self, queue_name: str, admin_user: User) -> QueuePurgeResponseDTO:
        if not self.broker:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Брокер сообщений не инициализирован",
            )
        try:
            purged = await self.broker.purge_queue(queue_name)
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Ошибка очистки очереди RabbitMQ: {e}",
            )

        try:
            await self.broker.publish_event(
                NotificationEventMessage(
                    event_type=EVENT_QUEUE_PURGED,
                    user_id=admin_user.id,
                    message=f"Администратор {admin_user.username} очистил очередь '{queue_name}' (удалено: {purged}).",
                    notify_admins=True,
                )
            )
        except Exception as e:
            logger.warning(f"Не удалось опубликовать событие очистки очереди: {e}")

        return QueuePurgeResponseDTO(
            queue_name=queue_name,
            purged_messages=purged,
            message=f"Очередь '{queue_name}' очищена (удалено сообщений: {purged})",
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

    async def get_all_characters(
        self,
        limit: int = 50,
        offset: int = 0,
        name: str | None = None,
    ) -> Sequence[CharacterResponseDTO]:
        characters = await self.character_dao.get_all_characters(name=name, limit=limit, offset=offset)
        return [CharacterResponseDTO.model_validate(c) for c in characters]
