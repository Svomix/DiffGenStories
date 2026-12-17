from dataclasses import dataclass, field
from typing import List


@dataclass
class GenerateImageInput:
    scene_id: str
    prompt: str
    num_inference_steps: int = 20
    guidance_scale: float = 7.5
    width: int = 1024
    height: int = 1024
    seed: int = 2026
    mode: str = "consistent"
    layout_json: str = ""
    dry_run: bool = False


@dataclass
class GenerateImageOutput:
    scene_id: str
    image_url: str
    file_path: str
    generation_time_ms: int


@dataclass
class GenerateBatchInput:
    story_id: str = ""
    shared_seed: int = 2026
    mode: str = "consistent"
    style_anchor: str = ""
    scenes: List[GenerateImageInput] = field(default_factory=list)


@dataclass
class GenerateBatchOutput:
    story_id: str = ""
    scenes: List[GenerateImageOutput] = field(default_factory=list)
    total_time_ms: int = 0
