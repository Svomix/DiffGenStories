import uuid
from typing import Sequence

from fastapi import APIRouter, Depends, Query, status

from src.DTO.characterDTO import CharacterResponseDTO
from src.DTO.storyDTO import StoryDetailResponseDTO
from src.DTO.userDTO import (
    QueuePurgeResponseDTO,
    QueueStatsDTO,
    SystemStatsDTO,
    UserResponseDTO,
    UserRoleUpdateDTO,
)
from src.dependencies import get_admin_service, require_admin
from src.models import User, UserRole
from src.services.adminService import AdminService

router = APIRouter(
    prefix="/admin",
    tags=["Administration"],
    dependencies=[Depends(require_admin)],
)


@router.get("/stats", response_model=SystemStatsDTO, status_code=status.HTTP_200_OK)
async def get_system_stats(
    admin_service: AdminService = Depends(get_admin_service),
):
    return await admin_service.get_system_stats()


@router.get("/users", response_model=Sequence[UserResponseDTO], status_code=status.HTTP_200_OK)
async def get_all_users(
    role: UserRole | None = Query(None, description="Фильтр по роли пользователя"),
    limit: int = Query(50, ge=1, le=100, description="Количество возвращаемых записей"),
    offset: int = Query(0, ge=0, description="Смещение пагинации"),
    admin_service: AdminService = Depends(get_admin_service),
):
    return await admin_service.get_all_users(limit=limit, offset=offset, role=role)


@router.patch("/users/{user_id}/role", response_model=UserResponseDTO, status_code=status.HTTP_200_OK)
async def update_user_role(
    user_id: uuid.UUID,
    dto: UserRoleUpdateDTO,
    admin_service: AdminService = Depends(get_admin_service),
):
    return await admin_service.update_user_role(user_id=user_id, new_role=dto.role)


@router.get("/stories", response_model=Sequence[StoryDetailResponseDTO], status_code=status.HTTP_200_OK)
async def get_all_stories(
    limit: int = Query(50, ge=1, le=100, description="Количество возвращаемых историй"),
    offset: int = Query(0, ge=0, description="Смещение пагинации"),
    admin_service: AdminService = Depends(get_admin_service),
):
    return await admin_service.get_all_stories(limit=limit, offset=offset)


@router.get("/characters", response_model=Sequence[CharacterResponseDTO], status_code=status.HTTP_200_OK)
async def get_all_characters(
    name: str | None = Query(None, description="Фильтр по имени персонажа"),
    limit: int = Query(50, ge=1, le=100, description="Количество возвращаемых персонажей"),
    offset: int = Query(0, ge=0, description="Смещение пагинации"),
    admin_service: AdminService = Depends(get_admin_service),
):
    return await admin_service.get_all_characters(limit=limit, offset=offset, name=name)


@router.get("/queues", response_model=list[QueueStatsDTO], status_code=status.HTTP_200_OK)
async def get_queues_stats(
    admin_service: AdminService = Depends(get_admin_service),
):
    return await admin_service.get_queues_stats()


@router.post("/queues/{queue_name}/purge", response_model=QueuePurgeResponseDTO, status_code=status.HTTP_200_OK)
async def purge_queue(
    queue_name: str,
    admin_user: User = Depends(require_admin),
    admin_service: AdminService = Depends(get_admin_service),
):
    return await admin_service.purge_queue(queue_name=queue_name, admin_user=admin_user)
