import os
from dataclasses import dataclass


@dataclass
class CVConfig:
    model_path: str = os.getenv(
        "CV_MODEL_PATH",
        r"L:\Загрузки Chrome\cv\sd_turbo.safetensors"
    )
    output_dir: str = os.getenv("CV_OUTPUT_DIR", "shared_storage/images")
    url_prefix: str = os.getenv("CV_URL_PREFIX", "/media/")
    device: str = os.getenv("CV_DEVICE", "cuda")
    mock_mode: bool = os.getenv("CV_MOCK_MODE", "false").lower() in ("true", "1", "yes")
    num_inference_steps: int = int(os.getenv("CV_STEPS", "1"))
    guidance_scale: float = float(os.getenv("CV_GUIDANCE_SCALE", "0.0"))
    width: int = int(os.getenv("CV_WIDTH", "512"))
    height: int = int(os.getenv("CV_HEIGHT", "512"))
    grpc_host: str = os.getenv("CV_GRPC_HOST", "0.0.0.0")
    grpc_port: int = int(os.getenv("CV_GRPC_PORT", "50052"))


cv_config = CVConfig()
