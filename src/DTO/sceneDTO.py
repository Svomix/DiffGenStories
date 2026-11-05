from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field
from src.DTO.imageDTO import ImageResponseDTO
from src.models import SceneStatus


class SceneBaseDTO(BaseModel):
    seq_num: int = Field(..., ge=1, description="Порядковый номер сцены в истории")
    chunk_text: str = Field(..., min_length=1, description="Текстовый фрагмент сцены")
    prompt: str = Field(..., min_length=1, description="Промпт для генерации иллюстрации")
    status: SceneStatus = Field(default=SceneStatus.pending, description="Статус сцены (pending, processing, ready, failed)")


class SceneCreateDTO(SceneBaseDTO):
    story_id: uuid.UUID | None = Field(None, description="ID истории (если не передается в path)")


class SceneUpdateDTO(BaseModel):
    seq_num: int | None = Field(None, ge=1, description="Порядковый номер сцены")
    chunk_text: str | None = Field(None, min_length=1, description="Текстовый фрагмент")
    prompt: str | None = Field(None, min_length=1, description="Промпт для иллюстрации")
    status: SceneStatus | None = Field(None, description="Статус сцены")


class SceneResponseDTO(SceneBaseDTO):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    story_id: uuid.UUID
    created_at: datetime | None = None


class SceneWithImagesResponseDTO(SceneResponseDTO):
    images: list[ImageResponseDTO] = Field(default_factory=list, description="Изображения, созданные для сцены")


class BatchGenerateImagesDTO(BaseModel):
    scene_ids: list[uuid.UUID] = Field(..., min_length=1, description="Список ID сцен для пакетной генерации изображений")
