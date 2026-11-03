from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field


class ImageBaseDTO(BaseModel):
    image_url: str = Field(..., max_length=512, description="URL изображения артефакта")


class ImageCreateDTO(ImageBaseDTO):
    scene_id: uuid.UUID | None = Field(None, description="ID сцены (если не передается в path эндпоинта)")


class ImageUpdateDTO(BaseModel):
    image_url: str | None = Field(None, max_length=512, description="Новый URL изображения")


class ImageResponseDTO(ImageBaseDTO):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scene_id: uuid.UUID
    created_at: datetime | None = None
