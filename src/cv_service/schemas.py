from dataclasses import dataclass, field
from typing import List


@dataclass
class GenerateImageInput:
    scene_id: str
    prompt: str
    num_inference_steps: int = 1
    guidance_scale: float = 0.0
    width: int = 512
    height: int = 512


@dataclass
class GenerateImageOutput:
    scene_id: str
    image_url: str
    file_path: str
    generation_time_ms: int


@dataclass
class GenerateBatchInput:
    scenes: List[GenerateImageInput] = field(default_factory=list)


@dataclass
class GenerateBatchOutput:
    scenes: List[GenerateImageOutput] = field(default_factory=list)
