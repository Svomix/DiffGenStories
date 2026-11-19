import os
from dataclasses import dataclass


@dataclass
class NLPConfig:
    model_path: str = os.getenv(
        "QWEN_MODEL_PATH",
        r"L:\Загрузки Chrome\qwen-1.5b"
    )
    device: str = os.getenv("NLP_DEVICE", "cuda")

    max_new_tokens: int = int(os.getenv("NLP_MAX_NEW_TOKENS", "1024"))
    temperature: float = float(os.getenv("NLP_TEMPERATURE", "0.2"))
    top_p: float = float(os.getenv("NLP_TOP_P", "0.85"))
    repetition_penalty: float = float(os.getenv("NLP_REPETITION_PENALTY", "1.05"))

    grpc_host: str = os.getenv("NLP_GRPC_HOST", "0.0.0.0")
    grpc_port: int = int(os.getenv("NLP_GRPC_PORT", "50051"))


nlp_config = NLPConfig()
