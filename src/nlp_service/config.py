import os
from dataclasses import dataclass


def resolve_path(candidates: list[str], default_id: str) -> str:
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return default_id


def _default_qwen_path() -> str:
    env_path = os.getenv("QWEN_MODEL_PATH")
    if env_path:
        return env_path
    return resolve_path(
        [
            r"L:\JupyterProject\nlp",
            r"L:\models\Qwen2.5-3B-Instruct",
        ],
        "Qwen/Qwen2.5-3B-Instruct",
    )


@dataclass
class NLPConfig:
    model_path: str = _default_qwen_path()
    device: str = os.getenv("NLP_DEVICE", "cuda")
    grpc_host: str = os.getenv("NLP_GRPC_HOST", "0.0.0.0")
    grpc_port: int = int(os.getenv("NLP_GRPC_PORT", "50051"))


nlp_config = NLPConfig()
