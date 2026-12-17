import json
import logging
from typing import Dict, List, Optional, Tuple

from src.nlp_service.config import NLPConfig, nlp_config
from src.nlp_service.lmd_planner import LMDPlanner
from src.nlp_service.processor import QwenNLPProcessor
from src.nlp_service.schemas import SceneOutput, StoryAnalyzeInput

logger = logging.getLogger("QwenNLPEngine")


class QwenNLPEngine:
    def __init__(self, config: Optional[NLPConfig] = None):
        self.config = config or nlp_config
        self.nlp = QwenNLPProcessor(model_path=self.config.model_path, device=self.config.device)
        self.lmd = LMDPlanner(self.nlp)
        self._is_loaded = False

    def load(self) -> None:
        """Однократная загрузка Qwen2.5-3B при старте gRPC сервиса и парковка в RAM."""
        if not self._is_loaded:
            logger.info("[NLP Service] Однократная загрузка Qwen2.5-3B из '%s'...", self.config.model_path)
            self.nlp.load()
            self.nlp.to_cpu()
            self._is_loaded = True
            logger.info("[NLP Service] Модель Qwen2.5-3B загружена и готова к приему gRPC запросов.")

    def generate_scenes(
        self,
        input_data: StoryAnalyzeInput,
    ) -> Tuple[str, Dict[str, str], List[SceneOutput]]:
        self.load()
        logger.info("[NLP Service] Анализ сюжета для story_id=%s...", input_data.story_id)

        user_chars = {
            c.name.strip(): c.description.strip()
            for c in input_data.characters
            if c.name and c.description
        }

        try:
            nlp_res = self.nlp.process_story(input_data.text, user_characters=user_chars or None)
            style_anchor: str = nlp_res["style_anchor"]
            characters: Dict[str, str] = nlp_res["characters"]
            scenes_structured = nlp_res["scenes_structured"]

            generated_scenes: List[SceneOutput] = []
            for i, sc in enumerate(scenes_structured):
                seq = i + 1
                layout = self.lmd.plan_scene_layout(sc, style_anchor, characters)
                bg_prompt = layout["background_prompt"]
                objs = layout["objects"]
                prompt_str = (
                    f"{bg_prompt} with " + ", ".join(c for c, _ in objs)
                    if objs
                    else bg_prompt
                )
                generated_scenes.append(
                    SceneOutput(
                        seq_num=seq,
                        chunk_text=sc["raw_text"],
                        prompt=prompt_str,
                        layout_json=json.dumps(layout, ensure_ascii=False),
                    )
                )

            logger.info(
                "[NLP Service] Готово: стиль='%s', персонажей=%d, сцен=%d",
                style_anchor,
                len(characters),
                len(generated_scenes),
            )
            return style_anchor, characters, generated_scenes
        finally:
            self.nlp.to_cpu()
