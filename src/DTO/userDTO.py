from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from src.models import UserRole
from src.DTO.characterDTO import CharacterResponseDTO
from src.DTO.storyDTO import StoryResponseDTO, StoryWithScenesResponseDTO


class UserRegisterDTO(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, description="Имя пользователя")
    email: EmailStr = Field(..., description="Электронная почта")
    password: str = Field(..., min_length=8, description="Пароль (не менее 8 символов)")


class UserLoginDTO(BaseModel):
    login: str = Field(..., description="Имя пользователя или email")
    password: str = Field(..., min_length=1, description="Пароль")


class UserUpdateDTO(BaseModel):
    username: str | None = Field(None, min_length=3, max_length=64, description="Новое имя пользователя")
    email: EmailStr | None = Field(None, description="Новый email")
    password: str | None = Field(None, min_length=8, description="Новый пароль")


class UserResponseDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    username: str
    email: EmailStr
    role: UserRole
    created_at: datetime | None = None


class UserRoleUpdateDTO(BaseModel):
    role: UserRole = Field(..., description="Новая роль пользователя (author или admin)")


class StorageStatsDTO(BaseModel):
    total_bytes: int
    used_bytes: int
    free_bytes: int
    total_gb: float
    used_gb: float
    free_gb: float


class UserWithCharactersResponseDTO(UserResponseDTO):
    characters: list[CharacterResponseDTO] = Field(default_factory=list)


class UserWithStoriesResponseDTO(UserResponseDTO):
    stories: list[StoryResponseDTO] = Field(default_factory=list)


class UserWithStoriesAndScenesResponseDTO(UserResponseDTO):
    stories: list[StoryWithScenesResponseDTO] = Field(default_factory=list)


class TokenDTO(BaseModel):
    access_token: str
    token_type: str = "bearer"


class QueueStatsDTO(BaseModel):
    name: str
    messages: int
    consumers: int


class QueuePurgeResponseDTO(BaseModel):
    queue_name: str
    purged_messages: int
    message: str


class SystemStatsDTO(BaseModel):
    users_count: int
    stories_count: int
    scenes_count: int
    images_count: int
    storage: StorageStatsDTO | None = None
    queues: list[QueueStatsDTO] | None = None
