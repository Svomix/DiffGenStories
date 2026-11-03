import uuid

from fastapi import APIRouter, Depends, status

from src.DTO.userDTO import (
    TokenDTO,
    UserLoginDTO,
    UserRegisterDTO,
    UserResponseDTO,
    UserUpdateDTO,
    UserWithCharactersResponseDTO,
    UserWithStoriesResponseDTO,
)
from src.dependencies import get_current_user, get_user_service, validate_user_access
from src.models import User
from src.services.userService import UserService

router = APIRouter(prefix="/users", tags=["Users"])
secured_router = APIRouter(prefix="/users/{user_id}", tags=["Secured Users"], dependencies=[Depends(validate_user_access)])


@router.post("/register", response_model=UserResponseDTO, status_code=status.HTTP_201_CREATED)
async def register(
    dto: UserRegisterDTO,
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.register(dto)


@router.post("/login", response_model=TokenDTO, status_code=status.HTTP_200_OK)
async def login(
    dto: UserLoginDTO,
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.login(dto)


@router.get("/me", response_model=UserResponseDTO, status_code=status.HTTP_200_OK)
async def get_me(
    user: User = Depends(get_current_user),
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.get_me(user)


@router.get("/characters", response_model=UserWithCharactersResponseDTO, status_code=status.HTTP_200_OK)
async def get_characters(
    user_service: UserService = Depends(get_user_service),
    user: User = Depends(get_current_user),
):
    return await user_service.get_characters(user)


@router.get("/stories", response_model=UserWithStoriesResponseDTO, status_code=status.HTTP_200_OK)
async def get_stories(
    user_service: UserService = Depends(get_user_service),
    user: User = Depends(get_current_user),
):
    return await user_service.get_stories(user)


@secured_router.patch("/password", response_model=UserResponseDTO, status_code=status.HTTP_200_OK)
async def update_password(
    dto: UserUpdateDTO,
    user_id: uuid.UUID,
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.update_password(dto, user_id)


@secured_router.patch("/username", response_model=UserResponseDTO, status_code=status.HTTP_200_OK)
async def update_username(
    dto: UserUpdateDTO,
    user_id: uuid.UUID,
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.update_username(dto, user_id)


@secured_router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    user_service: UserService = Depends(get_user_service),
):
    await user_service.delete(user_id)
