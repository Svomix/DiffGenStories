import uuid
from typing import Sequence

from fastapi import APIRouter, Depends, Query, status

from src.dependencies import get_current_user, get_scene_service
from src.DTO.imageDTO import ImageCreateDTO, ImageResponseDTO
from src.DTO.sceneDTO import (
    BatchGenerateImagesDTO,
    SceneCreateDTO,
    SceneResponseDTO,
    SceneUpdateDTO,
    SceneWithImagesResponseDTO, GenerationAcceptedResponseDTO,
)
from src.models import User
from src.services.sceneService import SceneService

router = APIRouter(tags=["Scenes & Images"])


@router.post("/stories/{story_id}/scenes", response_model=SceneResponseDTO, status_code=status.HTTP_201_CREATED)
async def create_scene(
        story_id: uuid.UUID,
        dto: SceneCreateDTO,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    return await scene_service.create_scene(story_id, dto, user)


@router.get("/stories/{story_id}/scenes", response_model=Sequence[SceneWithImagesResponseDTO],
            status_code=status.HTTP_200_OK)
async def get_scenes_by_story(
        story_id: uuid.UUID,
        limit: int = Query(50, ge=1, le=100, description="Количество возвращаемых сцен"),
        offset: int = Query(0, ge=0, description="Смещение пагинации"),
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    return await scene_service.get_scenes_by_story(story_id, user, limit=limit, offset=offset)


@router.get("/scenes/{scene_id}", response_model=SceneWithImagesResponseDTO, status_code=status.HTTP_200_OK)
async def get_scene(
        scene_id: uuid.UUID,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    return await scene_service.get_scene_by_id(scene_id, user)


@router.patch("/scenes/{scene_id}", response_model=SceneResponseDTO, status_code=status.HTTP_200_OK)
async def update_scene(
        scene_id: uuid.UUID,
        dto: SceneUpdateDTO,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    return await scene_service.update_scene(scene_id, dto, user)


@router.delete("/scenes/{scene_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scene(
        scene_id: uuid.UUID,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    await scene_service.delete_scene(scene_id, user)


@router.post("/scenes/{scene_id}/images", response_model=ImageResponseDTO, status_code=status.HTTP_201_CREATED)
async def add_image_to_scene(
        scene_id: uuid.UUID,
        dto: ImageCreateDTO,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    return await scene_service.add_image(scene_id, dto, user)


@router.get("/scenes/{scene_id}/images", response_model=Sequence[ImageResponseDTO], status_code=status.HTTP_200_OK)
async def get_images_by_scene(
        scene_id: uuid.UUID,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    return await scene_service.get_images_by_scene(scene_id, user)


@router.post("/scenes/generate", response_model=GenerationAcceptedResponseDTO, status_code=status.HTTP_202_ACCEPTED)
async def generate_scene_images(
        dto: BatchGenerateImagesDTO,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    return await scene_service.generate_images(dto.scene_ids, user)


@router.delete("/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_image(
        image_id: uuid.UUID,
        user: User = Depends(get_current_user),
        scene_service: SceneService = Depends(get_scene_service),
):
    await scene_service.delete_image(image_id, user)
