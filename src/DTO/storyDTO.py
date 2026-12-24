from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field

from src.DTO.characterDTO import CharacterResponseDTO
from src.DTO.sceneDTO import SceneResponseDTO, SceneWithImagesResponseDTO
from src.models import StoryStatus


class StoryBaseDTO(BaseModel):
    title: str = Field(..., min_length=1, max_length=128, description="Название истории")
    text: str = Field(..., min_length=1, description="Текст истории")
    status: StoryStatus = Field(default=StoryStatus.draft, description="Статус истории (draft, processing, completed)")


class StoryCreateDTO(StoryBaseDTO):
    character_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Список ID персонажей, участвующих в истории"
    )


class StoryUpdateDTO(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=128, description="Новое название")
    text: str | None = Field(None, min_length=1, description="Новый текст истории")
    status: StoryStatus | None = Field(None, description="Новый статус истории")
    character_ids: list[uuid.UUID] | None = Field(
        None,
        description="Обновленный список ID персонажей"
    )


class StoryResponseDTO(StoryBaseDTO):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime | None = None


class StoryWithCharactersResponseDTO(StoryResponseDTO):
    characters: list[CharacterResponseDTO] = Field(default_factory=list)


class StoryWithScenesResponseDTO(StoryResponseDTO):
    scenes: list[SceneResponseDTO] = Field(default_factory=list)


class StoryDetailResponseDTO(StoryResponseDTO):
    shared_seed: int | None = Field(default=None, description="Общий seed истории (Shared z_T)")
    style_anchor: str | None = Field(default=None, description="Глобальный стилевой якорь истории")
    extracted_characters: dict[str, str] | None = Field(default=None, description="Паспорта персонажей, извлеченные NLP")
    characters: list[CharacterResponseDTO] = Field(default_factory=list)
    scenes: list[SceneWithImagesResponseDTO] = Field(default_factory=list)
