import logging
import uuid
from typing import Optional, Sequence

from fastapi import HTTPException, status

from src.DAO.imageDAO import ImageDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.DTO.imageDTO import ImageCreateDTO, ImageResponseDTO
from src.DTO.sceneDTO import (
    SceneCreateDTO,
    SceneResponseDTO,
    SceneUpdateDTO,
    SceneWithImagesResponseDTO, GenerationAcceptedResponseDTO, GenerationTaskEnqueuedDTO,
)
from src.broker import RabbitMQBroker, CVTaskMessage, NotificationEventMessage, EVENT_GENERATION_STARTED
from src.broker.layout_storage import (
    delete_scene_layout,
    derive_story_seed,
    load_scene_layout,
    load_scene_metadata,
)
from src.models import SceneStatus, StoryStatus, User, UserRole
from src.services.cvClient import CVClient

logger = logging.getLogger("SceneService")


class SceneService:
    def __init__(
            self,
            sceneDAO: SceneDAO,
            storyDAO: StoryDAO,
            imageDAO: ImageDAO,
            broker: RabbitMQBroker,
            cv_client: Optional[CVClient] = None,
    ):
        self.sceneDAO = sceneDAO
        self.storyDAO = storyDAO
        self.imageDAO = imageDAO
        self.cv_client = cv_client
        self.broker = broker

    async def create_scene(self, story_id: uuid.UUID, dto: SceneCreateDTO, user: User) -> SceneResponseDTO:
        story = await self.storyDAO.get_by_id(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        scene_data = dto.model_dump(exclude={"story_id"}, exclude_unset=True)
        scene_data["story_id"] = story_id
        new_scene = await self.sceneDAO.create(**scene_data)
        return SceneResponseDTO.model_validate(new_scene)

    async def get_scenes_by_story(
            self, story_id: uuid.UUID, user: User, limit: int = 50, offset: int = 0
    ) -> Sequence[SceneWithImagesResponseDTO]:
        story = await self.storyDAO.get_by_id(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        scenes = await self.sceneDAO.get_by_story_id(story_id, limit=limit, offset=offset)
        shared_seed = derive_story_seed(story_id)
        result = []
        for s in scenes:
            dto = SceneWithImagesResponseDTO.model_validate(s)
            meta = load_scene_metadata(s.id)
            dto.shared_seed = shared_seed
            dto.style_anchor = meta["style_anchor"] or None
            dto.extracted_characters = meta["extracted_characters"] or None
            dto.lmd_layout = meta["lmd_layout"]
            result.append(dto)
        return result

    async def get_scene_by_id(self, scene_id: uuid.UUID, user: User) -> SceneWithImagesResponseDTO:
        scene = await self.sceneDAO.get_scene_with_story_and_images(scene_id)
        if not scene:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сцена не найдена")
        if scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        dto = SceneWithImagesResponseDTO.model_validate(scene)
        meta = load_scene_metadata(scene.id)
        dto.shared_seed = derive_story_seed(scene.story_id)
        dto.style_anchor = meta["style_anchor"] or None
        dto.extracted_characters = meta["extracted_characters"] or None
        dto.lmd_layout = meta["lmd_layout"]
        return dto

    async def update_scene(self, scene_id: uuid.UUID, dto: SceneUpdateDTO, user: User) -> SceneResponseDTO:
        scene = await self.sceneDAO.get_scene_with_story(scene_id)
        if not scene:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сцена не найдена")
        if scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        update_data = dto.model_dump(exclude_unset=True)
        if not update_data:
            return SceneResponseDTO.model_validate(scene)

        updated = await self.sceneDAO.update(id=scene_id, **update_data)
        return SceneResponseDTO.model_validate(updated)

    async def delete_scene(self, scene_id: uuid.UUID, user: User) -> SceneResponseDTO:
        scene = await self.sceneDAO.get_scene_with_story(scene_id)
        if not scene:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сцена не найдена")
        if scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        deleted = await self.sceneDAO.delete(scene_id)
        delete_scene_layout(scene_id)
        return SceneResponseDTO.model_validate(deleted)

    async def add_image(self, scene_id: uuid.UUID, dto: ImageCreateDTO, user: User) -> ImageResponseDTO:
        scene = await self.sceneDAO.get_scene_with_story(scene_id)
        if not scene:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сцена не найдена")
        if scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        img_data = dto.model_dump(exclude={"scene_id"}, exclude_unset=True)
        img_data["scene_id"] = scene_id
        new_img = await self.imageDAO.create(**img_data)
        return ImageResponseDTO.model_validate(new_img)

    async def get_images_by_scene(self, scene_id: uuid.UUID, user: User) -> Sequence[ImageResponseDTO]:
        scene = await self.sceneDAO.get_scene_with_story(scene_id)
        if not scene:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сцена не найдена")
        if scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        images = await self.imageDAO.get_by_scene_id(scene_id)
        return [ImageResponseDTO.model_validate(img) for img in images]

    async def delete_image(self, image_id: uuid.UUID, user: User) -> ImageResponseDTO:
        img = await self.imageDAO.get_image_with_scene_and_story(image_id)
        if not img:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Изображение не найдено")
        if img.scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        deleted = await self.imageDAO.delete(image_id)
        return ImageResponseDTO.model_validate(deleted)

    async def generate_images(
            self, scene_ids: Sequence[uuid.UUID], user: User
    ) -> GenerationAcceptedResponseDTO:
        if not self.broker:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Брокер сообщений RabbitMQ не инициализирован",
            )

        scenes_to_generate = []
        for s_id in scene_ids:
            scene = await self.sceneDAO.get_scene_with_story(s_id)
            if not scene:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Сцена {s_id} не найдена")
            if scene.story.user_id != user.id and user.role != UserRole.admin:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")
            scenes_to_generate.append(scene)

        enqueued_tasks: list[GenerationTaskEnqueuedDTO] = []
        story_owners: dict[uuid.UUID, uuid.UUID] = {}
        story_scene_counts: dict[uuid.UUID, int] = {}

        try:
            for scene in scenes_to_generate:
                await self.sceneDAO.update(id=scene.id, status=SceneStatus.processing)

                layout_json, style_anchor = load_scene_layout(scene.id)
                shared_seed = derive_story_seed(scene.story_id)
                task = CVTaskMessage(
                    user_id=scene.story.user_id,
                    story_id=scene.story_id,
                    scene_id=scene.id,
                    seq_num=scene.seq_num,
                    prompt=scene.prompt,
                    shared_seed=shared_seed,
                    mode="consistent",
                    style_anchor=style_anchor,
                    layout_json=layout_json,
                )
                await self.broker.publish_cv_task(task)

                enqueued_tasks.append(
                    GenerationTaskEnqueuedDTO(
                        scene_id=scene.id,
                        story_id=scene.story_id,
                        seq_num=scene.seq_num,
                        status=SceneStatus.processing,
                        task_id=task.task_id,
                    )
                )
                story_owners[scene.story_id] = scene.story.user_id
                story_scene_counts[scene.story_id] = story_scene_counts.get(scene.story_id, 0) + 1
        except Exception as e:
            logger.error(f"Ошибка публикации задач генерации в RabbitMQ: {e}", exc_info=True)
            for s in scenes_to_generate:
                try:
                    await self.sceneDAO.update(id=s.id, status=SceneStatus.failed)
                except Exception:
                    pass
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Брокер сообщений недоступен: {e}",
            )

        for st_id, owner_id in story_owners.items():
            await self.storyDAO.update(id=st_id, status=StoryStatus.processing)
            try:
                await self.broker.publish_event(
                    NotificationEventMessage(
                        event_type=EVENT_GENERATION_STARTED,
                        user_id=owner_id,
                        story_id=st_id,
                        status=StoryStatus.processing.value,
                        message=f"В очередь генерации поставлено сцен: {story_scene_counts[st_id]}.",
                    )
                )
            except Exception as e:
                logger.warning(f"Не удалось опубликовать событие generation.started для истории {st_id}: {e}")

        return GenerationAcceptedResponseDTO(
            message=f"Поставлено в очередь на генерацию сцен: {len(enqueued_tasks)}",
            story_ids=list(story_owners.keys()),
            queued_count=len(enqueued_tasks),
            tasks=enqueued_tasks,
        )
