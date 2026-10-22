import uuid

from fastapi import HTTPException, status
from src.DAO.userDAO import UserDAO
from src.DTO.userDTO import (
    UserRegisterDTO,
    UserLoginDTO,
    TokenDTO,
    UserResponseDTO,
    UserUpdateDTO,
    UserWithCharactersResponseDTO,
    UserWithStoriesResponseDTO,
)
from src.services.auth import hash_password, verify_password, create_access_token
from src.models import User


class UserService:
    def __init__(self, userDAO: UserDAO):
        self.userDAO = userDAO

    async def register(self, user: UserRegisterDTO) -> UserResponseDTO:
        if await self.userDAO.get_by_email(user.email) or await self.userDAO.get_by_username(user.username):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Такой email или имя пользователя уже существуют"
            )
        user_data = user.model_dump()
        user_data["password"] = hash_password(user.password)
        new_user = await self.userDAO.create(**user_data)
        return UserResponseDTO.model_validate(new_user)

    async def login(self, user: UserLoginDTO) -> TokenDTO:
        userbd = await self.userDAO.get_by_username(user.login)
        if not userbd:
            userbd = await self.userDAO.get_by_email(user.login)
        if not userbd:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Пользователь не найден")
        if not verify_password(user.password, userbd.password):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный пароль")

        access_token = create_access_token(
            data={"sub": str(userbd.id), "role": userbd.role.value if hasattr(userbd.role, "value") else userbd.role}
        )
        return TokenDTO(access_token=access_token)

    async def update_password(self, userDTO: UserUpdateDTO, id: uuid.UUID) -> UserResponseDTO:
        if not userDTO.password:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Пароль не передан")

        updated_user = await self.userDAO.update(id=id, password=hash_password(userDTO.password))
        return UserResponseDTO.model_validate(updated_user)

    async def update_username(self, userDTO: UserUpdateDTO, id: uuid.UUID) -> UserResponseDTO:
        if not userDTO.username:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Имя пользователя не передано")

        if await self.userDAO.get_by_username(userDTO.username):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Пользователь с таким именем уже существует"
            )

        updated_user = await self.userDAO.update(id=id, username=userDTO.username)
        return UserResponseDTO.model_validate(updated_user)

    async def delete(self, id: uuid.UUID) -> UserResponseDTO:
        deleted_user = await self.userDAO.delete(id=id)
        return UserResponseDTO.model_validate(deleted_user)

    async def get_characters(self, user: User) -> UserWithCharactersResponseDTO:
        user_with_characters = await self.userDAO.get_user_with_characters(user.id)
        return UserWithCharactersResponseDTO.model_validate(user_with_characters)

    async def get_stories(self, user: User) -> UserWithStoriesResponseDTO:
        user_with_stories = await self.userDAO.get_user_with_stories(user.id)
        return UserWithStoriesResponseDTO.model_validate(user_with_stories)

    async def get_me(self, user: User) -> UserResponseDTO:
        return UserResponseDTO.model_validate(user)
