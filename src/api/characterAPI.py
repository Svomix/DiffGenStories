import uuid
from typing import Sequence

from fastapi import APIRouter, Depends, Query, status

from src.dependencies import get_character_service, get_current_user
from src.DTO.characterDTO import CharacterCreateDTO, CharacterResponseDTO, CharacterUpdateDTO
from src.models import User
from src.services.characterService import CharacterService

router = APIRouter(prefix="/characters", tags=["Characters"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=CharacterResponseDTO)
async def create_character(
    dto: CharacterCreateDTO,
    user: User = Depends(get_current_user),
    character_service: CharacterService = Depends(get_character_service),
):
    return await character_service.create(dto, user)


@router.get("", response_model=Sequence[CharacterResponseDTO], status_code=status.HTTP_200_OK)
async def get_all_characters(
    name: str | None = Query(None, description="Фильтр по имени персонажа"),
    limit: int = Query(20, ge=1, le=100, description="Количество возвращаемых записей"),
    offset: int = Query(0, ge=0, description="Смещение пагинации"),
    user: User = Depends(get_current_user),
    character_service: CharacterService = Depends(get_character_service),
):
    return await character_service.get_all(user, name=name, limit=limit, offset=offset)


@router.get("/{character_id}", response_model=CharacterResponseDTO, status_code=status.HTTP_200_OK)
async def get_character(
    character_id: uuid.UUID,
    user: User = Depends(get_current_user),
    character_service: CharacterService = Depends(get_character_service),
):
    return await character_service.get_by_id(character_id, user)


@router.patch("/{character_id}", response_model=CharacterResponseDTO, status_code=status.HTTP_200_OK)
async def update_character(
    character_id: uuid.UUID,
    dto: CharacterUpdateDTO,
    user: User = Depends(get_current_user),
    character_service: CharacterService = Depends(get_character_service),
):
    return await character_service.update(character_id, dto, user)


@router.delete("/{character_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_character(
    character_id: uuid.UUID,
    user: User = Depends(get_current_user),
    character_service: CharacterService = Depends(get_character_service),
):
    await character_service.delete(character_id, user)
