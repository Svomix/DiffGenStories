import uuid
from typing import Sequence
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse

from src.DAO.sceneDAO import SceneDAO
from src.dependencies import (
    get_current_user,
    get_scene_dao,
    get_scene_service,
    get_story_service,
)
from src.DTO.imageDTO import ImageResponseDTO
from src.DTO.sceneDTO import SceneResponseDTO
from src.DTO.storyDTO import (
    StoryCreateDTO,
    StoryDetailResponseDTO,
    StoryUpdateDTO,
    StoryWithCharactersResponseDTO,
)
from src.models import StoryStatus, User
from src.services.sceneService import SceneService
from src.services.storyService import StoryService

router = APIRouter(prefix="/stories", tags=["Stories"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=StoryWithCharactersResponseDTO)
async def create_story(
    dto: StoryCreateDTO,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    return await story_service.create(dto, user)


@router.get("", response_model=Sequence[StoryWithCharactersResponseDTO], status_code=status.HTTP_200_OK)
async def get_all_stories(
    status: StoryStatus | None = Query(None, description="Фильтр по статусу истории"),
    limit: int = Query(20, ge=1, le=100, description="Количество возвращаемых историй"),
    offset: int = Query(0, ge=0, description="Смещение пагинации"),
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    return await story_service.get_all(user, status=status, limit=limit, offset=offset)


@router.get("/{story_id}/export")
async def export_story(
    story_id: uuid.UUID,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    buffer, filename = await story_service.export_archive(story_id, user)

    encoded_filename = quote(filename)
    ascii_fallback = f"story_{str(story_id)[:8]}.zip"

    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_fallback}"; filename*=utf-8\'\'{encoded_filename}'
        },
    )


@router.post("/{story_id}/analyze", response_model=Sequence[SceneResponseDTO], status_code=status.HTTP_201_CREATED)
async def analyze_story(
    story_id: uuid.UUID,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
    scene_dao: SceneDAO = Depends(get_scene_dao),
):
    return await story_service.analyze_story(story_id, scene_dao, user)


@router.post("/{story_id}/generate", response_model=Sequence[ImageResponseDTO], status_code=status.HTTP_201_CREATED)
async def generate_story_images(
    story_id: uuid.UUID,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
    scene_service: SceneService = Depends(get_scene_service),
):
    return await story_service.generate_scenes(story_id, scene_service, user)


@router.get("/{story_id}", response_model=StoryDetailResponseDTO, status_code=status.HTTP_200_OK)
async def get_story(
    story_id: uuid.UUID,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    return await story_service.get_by_id(story_id, user)


@router.patch("/{story_id}", response_model=StoryWithCharactersResponseDTO, status_code=status.HTTP_200_OK)
async def update_story(
    story_id: uuid.UUID,
    dto: StoryUpdateDTO,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    return await story_service.update(story_id, dto, user)


@router.delete("/{story_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_story(
    story_id: uuid.UUID,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    await story_service.delete(story_id, user)


@router.post("/{story_id}/characters/{character_id}", response_model=StoryWithCharactersResponseDTO, status_code=status.HTTP_200_OK)
async def add_character_to_story(
    story_id: uuid.UUID,
    character_id: uuid.UUID,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    return await story_service.add_character(story_id, character_id, user)


@router.delete("/{story_id}/characters/{character_id}", response_model=StoryWithCharactersResponseDTO, status_code=status.HTTP_200_OK)
async def remove_character_from_story(
    story_id: uuid.UUID,
    character_id: uuid.UUID,
    user: User = Depends(get_current_user),
    story_service: StoryService = Depends(get_story_service),
):
    return await story_service.remove_character(story_id, character_id, user)
