from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class CharacterInput:
    name: str
    description: str
    id: Optional[str] = None


@dataclass
class SceneOutput:
    seq_num: int
    chunk_text: str
    prompt: str
    layout_json: str = ""


@dataclass
class StoryAnalyzeInput:
    story_id: str
    text: str
    characters: List[CharacterInput] = field(default_factory=list)
