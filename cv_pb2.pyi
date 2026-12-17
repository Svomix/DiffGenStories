from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class SceneImageRequest(_message.Message):
    __slots__ = ("scene_id", "prompt", "num_inference_steps", "guidance_scale", "width", "height", "seed", "mode", "layout_json", "dry_run")
    SCENE_ID_FIELD_NUMBER: _ClassVar[int]
    PROMPT_FIELD_NUMBER: _ClassVar[int]
    NUM_INFERENCE_STEPS_FIELD_NUMBER: _ClassVar[int]
    GUIDANCE_SCALE_FIELD_NUMBER: _ClassVar[int]
    WIDTH_FIELD_NUMBER: _ClassVar[int]
    HEIGHT_FIELD_NUMBER: _ClassVar[int]
    SEED_FIELD_NUMBER: _ClassVar[int]
    MODE_FIELD_NUMBER: _ClassVar[int]
    LAYOUT_JSON_FIELD_NUMBER: _ClassVar[int]
    DRY_RUN_FIELD_NUMBER: _ClassVar[int]
    scene_id: str
    prompt: str
    num_inference_steps: int
    guidance_scale: float
    width: int
    height: int
    seed: int
    mode: str
    layout_json: str
    dry_run: bool
    def __init__(self, scene_id: _Optional[str] = ..., prompt: _Optional[str] = ..., num_inference_steps: _Optional[int] = ..., guidance_scale: _Optional[float] = ..., width: _Optional[int] = ..., height: _Optional[int] = ..., seed: _Optional[int] = ..., mode: _Optional[str] = ..., layout_json: _Optional[str] = ..., dry_run: _Optional[bool] = ...) -> None: ...

class GenerateRequest(_message.Message):
    __slots__ = ("story_id", "shared_seed", "mode", "style_anchor", "scenes")
    STORY_ID_FIELD_NUMBER: _ClassVar[int]
    SHARED_SEED_FIELD_NUMBER: _ClassVar[int]
    MODE_FIELD_NUMBER: _ClassVar[int]
    STYLE_ANCHOR_FIELD_NUMBER: _ClassVar[int]
    SCENES_FIELD_NUMBER: _ClassVar[int]
    story_id: str
    shared_seed: int
    mode: str
    style_anchor: str
    scenes: _containers.RepeatedCompositeFieldContainer[SceneImageRequest]
    def __init__(self, story_id: _Optional[str] = ..., shared_seed: _Optional[int] = ..., mode: _Optional[str] = ..., style_anchor: _Optional[str] = ..., scenes: _Optional[_Iterable[_Union[SceneImageRequest, _Mapping]]] = ...) -> None: ...

class SceneImageResponse(_message.Message):
    __slots__ = ("scene_id", "image_url", "file_path", "generation_time_ms")
    SCENE_ID_FIELD_NUMBER: _ClassVar[int]
    IMAGE_URL_FIELD_NUMBER: _ClassVar[int]
    FILE_PATH_FIELD_NUMBER: _ClassVar[int]
    GENERATION_TIME_MS_FIELD_NUMBER: _ClassVar[int]
    scene_id: str
    image_url: str
    file_path: str
    generation_time_ms: int
    def __init__(self, scene_id: _Optional[str] = ..., image_url: _Optional[str] = ..., file_path: _Optional[str] = ..., generation_time_ms: _Optional[int] = ...) -> None: ...

class GenerateResponse(_message.Message):
    __slots__ = ("story_id", "scenes", "total_time_ms")
    STORY_ID_FIELD_NUMBER: _ClassVar[int]
    SCENES_FIELD_NUMBER: _ClassVar[int]
    TOTAL_TIME_MS_FIELD_NUMBER: _ClassVar[int]
    story_id: str
    scenes: _containers.RepeatedCompositeFieldContainer[SceneImageResponse]
    total_time_ms: int
    def __init__(self, story_id: _Optional[str] = ..., scenes: _Optional[_Iterable[_Union[SceneImageResponse, _Mapping]]] = ..., total_time_ms: _Optional[int] = ...) -> None: ...
