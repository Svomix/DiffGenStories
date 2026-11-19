import uuid
from typing import Sequence

from fastapi import HTTPException, status

from src.DAO.characterDAO import CharacterDAO
from src.DTO.characterDTO import CharacterCreateDTO, CharacterResponseDTO, CharacterUpdateDTO
from src.models import User, UserRole


class CharacterService:
    def __init__(self, characterDAO: CharacterDAO):
        self.characterDAO = characterDAO

    async def create(self, dto: CharacterCreateDTO, user: User) -> CharacterResponseDTO:
        new_character = await self.characterDAO.create(user_id=user.id, **dto.model_dump())
        return CharacterResponseDTO.model_validate(new_character)

    async def get_by_id(self, id: uuid.UUID, user: User) -> CharacterResponseDTO:
        character = await self.characterDAO.get_by_id(id=id)
        if character is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Персонаж не найден")
        if character.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")
        return CharacterResponseDTO.model_validate(character)

    async def get_all(
        self, user: User, name: str | None = None, limit: int = 50, offset: int = 0
    ) -> Sequence[CharacterResponseDTO]:
        if user.role == UserRole.admin:
            characters = await self.characterDAO.get_all_characters(
                name=name, limit=limit, offset=offset
            )
        elif name:
            characters = await self.characterDAO.get_by_character_name(
                character_name=name, user_id=user.id, limit=limit, offset=offset
            )
        else:
            characters = await self.characterDAO.get_by_user_id(
                user_id=user.id, limit=limit, offset=offset
            )
        return [CharacterResponseDTO.model_validate(x) for x in characters]

    async def update(self, id: uuid.UUID, dto: CharacterUpdateDTO, user: User) -> CharacterResponseDTO:
        character = await self.characterDAO.get_by_id(id=id)
        if character is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Персонаж не найден")
        if character.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        update_data = dto.model_dump(exclude_unset=True)
        if not update_data:
            return CharacterResponseDTO.model_validate(character)
        updated_character = await self.characterDAO.update(id=id, **update_data)
        return CharacterResponseDTO.model_validate(updated_character)

    async def delete(self, id: uuid.UUID, user: User) -> CharacterResponseDTO:
        character = await self.characterDAO.get_by_id(id=id)
        if character is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Персонаж не найден")
        if character.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        deleted_character = await self.characterDAO.delete(id=id)
        return CharacterResponseDTO.model_validate(deleted_character)
