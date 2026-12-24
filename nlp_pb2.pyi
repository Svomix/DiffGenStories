from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Characters(_message.Message):
    __slots__ = ("name", "description", "id")
    NAME_FIELD_NUMBER: _ClassVar[int]
    DESCRIPTION_FIELD_NUMBER: _ClassVar[int]
    ID_FIELD_NUMBER: _ClassVar[int]
    name: str
    description: str
    id: str
    def __init__(self, name: _Optional[str] = ..., description: _Optional[str] = ..., id: _Optional[str] = ...) -> None: ...

class GenerateRequest(_message.Message):
    __slots__ = ("story_id", "prompt", "characters")
    STORY_ID_FIELD_NUMBER: _ClassVar[int]
    PROMPT_FIELD_NUMBER: _ClassVar[int]
    CHARACTERS_FIELD_NUMBER: _ClassVar[int]
    story_id: str
    prompt: str
    characters: _containers.RepeatedCompositeFieldContainer[Characters]
    def __init__(self, story_id: _Optional[str] = ..., prompt: _Optional[str] = ..., characters: _Optional[_Iterable[_Union[Characters, _Mapping]]] = ...) -> None: ...

class SceneItem(_message.Message):
    __slots__ = ("seq_num", "chunk_text", "prompt", "layout_json")
    SEQ_NUM_FIELD_NUMBER: _ClassVar[int]
    CHUNK_TEXT_FIELD_NUMBER: _ClassVar[int]
    PROMPT_FIELD_NUMBER: _ClassVar[int]
    LAYOUT_JSON_FIELD_NUMBER: _ClassVar[int]
    seq_num: int
    chunk_text: str
    prompt: str
    layout_json: str
    def __init__(self, seq_num: _Optional[int] = ..., chunk_text: _Optional[str] = ..., prompt: _Optional[str] = ..., layout_json: _Optional[str] = ...) -> None: ...

class GenerateResponse(_message.Message):
    __slots__ = ("story_id", "style_anchor", "extracted_characters", "scenes")
    STORY_ID_FIELD_NUMBER: _ClassVar[int]
    STYLE_ANCHOR_FIELD_NUMBER: _ClassVar[int]
    EXTRACTED_CHARACTERS_FIELD_NUMBER: _ClassVar[int]
    SCENES_FIELD_NUMBER: _ClassVar[int]
    story_id: str
    style_anchor: str
    extracted_characters: _containers.RepeatedCompositeFieldContainer[Characters]
    scenes: _containers.RepeatedCompositeFieldContainer[SceneItem]
    def __init__(self, story_id: _Optional[str] = ..., style_anchor: _Optional[str] = ..., extracted_characters: _Optional[_Iterable[_Union[Characters, _Mapping]]] = ..., scenes: _Optional[_Iterable[_Union[SceneItem, _Mapping]]] = ...) -> None: ...
