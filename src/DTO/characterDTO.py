from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field


class CharacterBaseDTO(BaseModel):
    name: str = Field(..., min_length=1, max_length=64, description="Имя персонажа")
    description: str = Field(..., min_length=1, description="Описание персонажа")


class CharacterCreateDTO(CharacterBaseDTO):
    pass


class CharacterUpdateDTO(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=64, description="Новое имя персонажа")
    description: str | None = Field(None, min_length=1, description="Новое описание персонажа")


class CharacterResponseDTO(CharacterBaseDTO):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime | None = None
