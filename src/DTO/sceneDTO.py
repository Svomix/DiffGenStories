from datetime import datetime
from typing import Any
import uuid
from pydantic import BaseModel, ConfigDict, Field
from src.DTO.imageDTO import ImageResponseDTO
from src.models import SceneStatus


class SceneBaseDTO(BaseModel):
    seq_num: int = Field(..., ge=1, description="Порядковый номер сцены в истории")
    chunk_text: str = Field(..., min_length=1, description="Текстовый фрагмент сцены")
    prompt: str = Field(..., min_length=1, description="Промпт для генерации иллюстрации")
    status: SceneStatus = Field(default=SceneStatus.pending,
                                description="Статус сцены (pending, processing, ready, failed)")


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
    shared_seed: int | None = Field(default=None, description="Общий seed истории (Shared z_T)")
    style_anchor: str | None = Field(default=None, description="Глобальный стилевой якорь истории")
    extracted_characters: dict[str, str] | None = Field(default=None, description="Паспорта персонажей для консистентности")
    lmd_layout: dict[str, Any] | None = Field(default=None, description="Полная LMD-структура (objects + bounding boxes + background_prompt)")


class SceneWithImagesResponseDTO(SceneResponseDTO):
    images: list[ImageResponseDTO] = Field(default_factory=list, description="Изображения, созданные для сцены")


class BatchGenerateImagesDTO(BaseModel):
    scene_ids: list[uuid.UUID] = Field(..., min_length=1,
                                       description="Список ID сцен для пакетной генерации изображений")


class GenerationTaskEnqueuedDTO(BaseModel):
    scene_id: uuid.UUID
    story_id: uuid.UUID
    seq_num: int
    status: SceneStatus
    task_id: uuid.UUID


class GenerationAcceptedResponseDTO(BaseModel):
    message: str
    story_ids: list[uuid.UUID]
    queued_count: int
    tasks: list[GenerationTaskEnqueuedDTO]
