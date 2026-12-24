from datetime import datetime, timezone
from typing import Any
import uuid
from pydantic import BaseModel, Field


class CVTaskMessage(BaseModel):
    task_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    user_id: uuid.UUID
    story_id: uuid.UUID
    scene_id: uuid.UUID
    seq_num: int = Field(..., ge=1)
    prompt: str = Field(..., min_length=1)
    num_inference_steps: int = 20
    guidance_scale: float = 7.5
    width: int = 1024
    height: int = 1024
    shared_seed: int = 2026
    mode: str = "consistent"
    style_anchor: str = ""
    layout_json: str = ""
    dry_run: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class NotificationEventMessage(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: str
    user_id: uuid.UUID | None = None
    story_id: uuid.UUID | None = None
    scene_id: uuid.UUID | None = None
    seq_num: int | None = None
    status: str | None = None
    image_url: str | None = None
    generation_time_ms: int | None = None
    message: str
    details: dict[str, Any] | None = None
    notify_admins: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
