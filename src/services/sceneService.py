import uuid
from typing import Sequence

from fastapi import HTTPException, status

from src.DAO.imageDAO import ImageDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.DTO.imageDTO import ImageCreateDTO, ImageResponseDTO
from src.DTO.sceneDTO import (
    SceneCreateDTO,
    SceneResponseDTO,
    SceneUpdateDTO,
    SceneWithImagesResponseDTO,
)
from src.models import SceneStatus, User, UserRole


class SceneService:
    def __init__(self, sceneDAO: SceneDAO, storyDAO: StoryDAO, imageDAO: ImageDAO):
        self.sceneDAO = sceneDAO
        self.storyDAO = storyDAO
        self.imageDAO = imageDAO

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
        return [SceneWithImagesResponseDTO.model_validate(s) for s in scenes]

    async def get_scene_by_id(self, scene_id: uuid.UUID, user: User) -> SceneWithImagesResponseDTO:
        scene = await self.sceneDAO.get_scene_with_story_and_images(scene_id)
        if not scene:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сцена не найдена")
        if scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        return SceneWithImagesResponseDTO.model_validate(scene)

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

    async def generate_image(self, scene_id: uuid.UUID, user: User) -> ImageResponseDTO:
        scene = await self.sceneDAO.get_scene_with_story(scene_id)
        if not scene:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сцена не найдена")
        if scene.story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        mock_image_url = f"https://picsum.photos/seed/{scene_id}/1024/768"
        new_img = await self.imageDAO.create(scene_id=scene_id, image_url=mock_image_url)
        await self.sceneDAO.update(id=scene_id, status=SceneStatus.ready)
        return ImageResponseDTO.model_validate(new_img)
