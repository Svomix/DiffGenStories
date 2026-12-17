import os
from dataclasses import dataclass


def resolve_path(candidates: list[str], default_id: str) -> str:
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return default_id


def _default_sdxl_path() -> str:
    env_path = os.getenv("CV_MODEL_PATH") or os.getenv("SDXL_MODEL_PATH")
    if env_path:
        return env_path
    return resolve_path(
        [
            r"L:\JupyterProject\cv\sd_xl_base_1.0.safetensors",
            r"L:\models\sd_xl_base_1.0.safetensors",
            r"L:\JupyterProject\sd_xl_base_1.0.safetensors",
        ],
        "stabilityai/stable-diffusion-xl-base-1.0",
    )


@dataclass
class CVConfig:
    model_path: str = _default_sdxl_path()
    output_dir: str = os.getenv("CV_OUTPUT_DIR", "shared_storage/images")
    url_prefix: str = os.getenv("CV_URL_PREFIX", "/media/")
    device: str = os.getenv("CV_DEVICE", "cuda")

    # Параметры SDXL Base 1.0 (1024x1024)
    num_inference_steps: int = int(os.getenv("CV_STEPS", "20"))
    guidance_scale: float = float(os.getenv("CV_GUIDANCE_SCALE", "7.5"))
    width: int = int(os.getenv("CV_WIDTH", "1024"))
    height: int = int(os.getenv("CV_HEIGHT", "1024"))

    # Гиперпараметры алгоритма сохранения консистентности (LMD Stage 2)
    guidance_steps: int = int(os.getenv("LMD_GUIDANCE_STEPS", "8"))
    compose_frac: float = float(os.getenv("LMD_COMPOSE_FRAC", "0.5"))
    lmd_eta: float = float(os.getenv("LMD_ETA", "8.0"))
    lmd_omega: float = float(os.getenv("LMD_OMEGA", "4.0"))
    lmd_lambda: float = float(os.getenv("LMD_LAMBDA", "2.0"))
    lmd_topk_ratio: float = float(os.getenv("LMD_TOPK_RATIO", "0.20"))
    mask_keep_frac: float = float(os.getenv("LMD_MASK_KEEP_FRAC", "0.75"))
    max_clip_tokens: int = int(os.getenv("LMD_MAX_CLIP_TOKENS", "74"))
    default_seed: int = int(os.getenv("CV_DEFAULT_SEED", "2026"))

    grpc_host: str = os.getenv("CV_GRPC_HOST", "0.0.0.0")
    grpc_port: int = int(os.getenv("CV_GRPC_PORT", "50052"))


cv_config = CVConfig()
