import gc
import json
import logging
import time
import uuid
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw

from src.cv_service.config import CVConfig, cv_config
from src.cv_service.diffusion_engine import SDXLDiffusionEngine
from src.cv_service.schemas import (
    GenerateBatchInput,
    GenerateBatchOutput,
    GenerateImageInput,
    GenerateImageOutput,
)

logger = logging.getLogger("DiffusionEngine")


class DiffusionEngine:
    def __init__(self, config: Optional[CVConfig] = None):
        self.config = config or cv_config
        self.diffusion = SDXLDiffusionEngine(config=self.config)
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._is_loaded = False

    def load(self) -> None:
        if not self._is_loaded:
            logger.info("[CV Service] Загрузка SDXL Base 1.0 из '%s'...", self.config.model_path)
            self.diffusion.load()
            self._is_loaded = True
            logger.info("[CV Service] Модель SDXL Base 1.0 загружена и готова к генерации.")

    def _render_dry_run(self, sc: GenerateImageInput, mode: str, layout: dict) -> Image.Image:
        img = Image.new("RGB", (1024, 1024), color=(26, 32, 44))
        draw = ImageDraw.Draw(img)
        draw.rectangle([20, 20, 1004, 1004], outline=(79, 70, 229), width=3)
        draw.text((40, 50), f"Scene {sc.scene_id} [{mode.upper()}]", fill=(255, 255, 255))
        draw.text((40, 90), f"Prompt: {sc.prompt[:120]}", fill=(200, 210, 230))
        colors = [(244, 63, 94), (59, 130, 246), (16, 185, 129), (245, 158, 11)]
        for ob_i, (cap, box) in enumerate(layout.get("objects", [])):
            x, y, w, h = box
            x0 = max(0, min(1020, int(x * 2)))
            y0 = max(0, min(1020, int(y * 2)))
            x1 = max(x0 + 10, min(1024, int((x + w) * 2)))
            y1 = max(y0 + 10, min(1024, int((y + h) * 2)))
            color = colors[ob_i % len(colors)]
            draw.rectangle([x0, y0, x1, y1], outline=color, width=4)
            draw.text((x0 + 10, y0 + 10), str(cap), fill=color)
        return img

    def generate(
        self,
        sc: GenerateImageInput,
        shared_seed: int | None = None,
        batch_mode: str = "consistent",
    ) -> GenerateImageOutput:
        scene_t0 = time.time()
        effective_mode = sc.mode or batch_mode or "consistent"
        effective_seed = shared_seed if shared_seed is not None else (sc.seed or self.config.default_seed)
        steps = sc.num_inference_steps or self.config.num_inference_steps
        guidance_scale = (
            sc.guidance_scale if sc.guidance_scale and sc.guidance_scale > 0 else self.config.guidance_scale
        )

        layout: dict = {}
        if sc.layout_json:
            try:
                parsed = json.loads(sc.layout_json)
                if isinstance(parsed, dict):
                    layout = parsed
            except Exception as err:
                logger.warning("Не удалось распарсить layout_json для сцены %s: %s", sc.scene_id, err)

        if sc.dry_run:
            img = self._render_dry_run(sc, effective_mode, layout)
        else:
            import torch

            self.load()
            if effective_mode == "consistent" and layout and layout.get("objects"):
                bg_fitted, objs_fitted = self.diffusion.fit_prompt_pair(
                    layout.get("background_prompt", sc.prompt),
                    layout.get("objects", []),
                )
                box_specs = [
                    {
                        "cap": cap,
                        "box": box,
                        "enc": self.diffusion.encode_prompt_cpu(f"{bg_fitted} with {cap}", ""),
                    }
                    for cap, box in objs_fitted
                ]
                comp_prompt = (
                    f"{bg_fitted} with " + ", ".join(c for c, _ in objs_fitted)
                    if objs_fitted
                    else bg_fitted
                )
                comp_enc = self.diffusion.encode_prompt_cpu(comp_prompt, "")
                latent = self.diffusion.generate_consistent_latent(
                    box_specs=box_specs,
                    comp_enc_cpu=comp_enc,
                    shared_seed=effective_seed,
                    steps=steps,
                    guidance_scale=guidance_scale,
                )
            else:
                raw_enc = self.diffusion.encode_prompt_cpu(sc.prompt, "")
                latent = self.diffusion.generate_vanilla_latent(
                    enc_cpu=raw_enc,
                    seed=sc.seed or effective_seed,
                    steps=steps,
                    guidance_scale=guidance_scale,
                )

            img = self.diffusion.decode_to_pil(latent)
            del latent
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        # Плоское уникальное имя файла: совместимо с ZIP-экспортом и перегенерацией сцен
        file_name = f"scene_{sc.scene_id}_{uuid.uuid4().hex[:8]}.png"
        file_path = self.output_dir / file_name
        img.save(file_path, format="PNG")
        image_url = f"{self.config.url_prefix.rstrip('/')}/{file_name}"
        duration_ms = int((time.time() - scene_t0) * 1000)

        logger.info(
            "Кадр для сцены %s [%s, seed=%d] сгенерирован за %d мс: %s",
            sc.scene_id,
            effective_mode,
            effective_seed,
            duration_ms,
            file_path,
        )
        return GenerateImageOutput(
            scene_id=sc.scene_id,
            image_url=image_url,
            file_path=str(file_path),
            generation_time_ms=duration_ms,
        )

    def generate_batch(self, batch_input: GenerateBatchInput) -> GenerateBatchOutput:
        t0 = time.time()
        outputs = []
        for scene_req in batch_input.scenes:
            out = self.generate(
                scene_req,
                shared_seed=batch_input.shared_seed,
                batch_mode=batch_input.mode,
            )
            outputs.append(out)

        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

        total_ms = int((time.time() - t0) * 1000)
        return GenerateBatchOutput(
            story_id=batch_input.story_id,
            scenes=outputs,
            total_time_ms=total_ms,
        )
