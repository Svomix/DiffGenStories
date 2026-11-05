import logging
import time
import uuid
from pathlib import Path
from typing import Optional

from config import CVConfig, cv_config
from schemas import (
    GenerateBatchInput,
    GenerateBatchOutput,
    GenerateImageInput,
    GenerateImageOutput,
)

logger = logging.getLogger("DiffusionEngine")


class DiffusionEngine:
    def __init__(self, config: Optional[CVConfig] = None):
        self.config = config or cv_config
        self.pipe = None
        self.device = "cpu"
        self._is_loaded = False
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def load(self) -> None:
        if self._is_loaded:
            logger.info("Диффузионная модель уже загружена в память.")
            return

        model_file = Path(self.config.model_path)
        if not model_file.exists():
            raise FileNotFoundError(f"Файл весов SD-Turbo не найден: '{model_file}'")

        try:
            import torch
            from diffusers import StableDiffusionPipeline

            if self.config.device == "cuda" and torch.cuda.is_available():
                self.device = "cuda"
                dtype = torch.float16
            else:
                self.device = "cpu"
                dtype = torch.float32

            logger.info(f"Загрузка SD-Turbo из '{model_file}' на устройство '{self.device}'...")
            t_start = time.time()

            self.pipe = StableDiffusionPipeline.from_single_file(
                str(model_file),
                config="stabilityai/sd-turbo",
                torch_dtype=dtype,
                safety_checker=None,
            )
            self.pipe.to(self.device)

            load_time = time.time() - t_start
            vram_info = ""
            if self.device == "cuda":
                allocated = torch.cuda.memory_allocated() / (1024 ** 2)
                reserved = torch.cuda.memory_reserved() / (1024 ** 2)
                vram_info = f", выделено VRAM: {allocated:.1f} МБ (резерв: {reserved:.1f} МБ)"

            logger.info(f"SD-Turbo успешно загружен за {load_time:.2f} сек{vram_info}.")
            self._is_loaded = True

        except Exception as e:
            logger.error(f"Критическая ошибка при загрузке SD-Turbo: {e}", exc_info=True)
            raise RuntimeError(f"Не удалось инициализировать SD-Turbo: {e}") from e

    def generate(self, input_data: GenerateImageInput) -> GenerateImageOutput:
        if not self._is_loaded:
            self.load()

        if self.pipe is None:
            raise RuntimeError("Модель SD-Turbo не загружена в память")

        try:
            import torch
            t_start = time.time()
            steps = input_data.num_inference_steps or self.config.num_inference_steps
            guidance = input_data.guidance_scale if input_data.guidance_scale is not None else self.config.guidance_scale
            result = self.pipe(
                prompt=input_data.prompt,
                num_inference_steps=steps,
                guidance_scale=guidance,
                width=input_data.width or self.config.width,
                height=input_data.height or self.config.height,
            )
            image = result.images[0]

            duration_ms = int((time.time() - t_start) * 1000)
            file_name = f"scene_{input_data.scene_id}_{uuid.uuid4().hex[:8]}.png"
            file_path = self.output_dir / file_name
            image.save(file_path, format="PNG")
            image_url = f"{self.config.url_prefix.rstrip('/')}/{file_name}"
            logger.info(f"Кадр для сцены {input_data.scene_id} сгенерирован за {duration_ms} мс: {file_path}")

            return GenerateImageOutput(
                scene_id=input_data.scene_id,
                image_url=image_url,
                file_path=str(file_path),
                generation_time_ms=duration_ms,
            )

        except Exception as e:
            logger.error(f"Ошибка при диффузионной генерации кадра {input_data.scene_id}: {e}", exc_info=True)
            raise

    def generate_batch(self, batch_input: GenerateBatchInput) -> GenerateBatchOutput:
        outputs = []
        for scene_req in batch_input.scenes:
            out = self.generate(scene_req)
            outputs.append(out)
        return GenerateBatchOutput(scenes=outputs)
