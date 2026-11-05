import json
import logging
import re
import time
from pathlib import Path
from typing import List, Optional

from .config import NLPConfig, nlp_config
from .prompts import QWEN_SYSTEM_PROMPT, build_user_prompt
from .schemas import  SceneOutput, StoryAnalyzeInput

logger = logging.getLogger("QwenNLPEngine")


class QwenNLPEngine:
    def __init__(self, config: Optional[NLPConfig] = None):
        self.config = config or nlp_config
        self.tokenizer = None
        self.model = None
        self.device = "cpu"
        self._is_loaded = False

    def load(self) -> None:
        if self._is_loaded:
            logger.info("Модель Qwen уже загружена в память.")
            return

        model_dir = Path(self.config.model_path)
        if not model_dir.exists() or not (model_dir / "config.json").exists():
            raise FileNotFoundError(f"Локальная директория Qwen не найдена: '{model_dir}'")

        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            if self.config.device == "cuda" and torch.cuda.is_available():
                self.device = "cuda"
                dtype = torch.bfloat16
            else:
                self.device = "cpu"
                dtype = torch.float32

            logger.info(f"Загрузка токенизатора Qwen из '{model_dir}'...")
            t0 = time.time()
            self.tokenizer = AutoTokenizer.from_pretrained(
                str(model_dir),
                local_files_only=True,
                trust_remote_code=True,
            )

            logger.info(f"Загрузка весов Qwen 1.5B на устройство '{self.device}' (dtype={dtype})...")
            self.model = AutoModelForCausalLM.from_pretrained(
                str(model_dir),
                dtype=dtype,
                device_map=self.device,
                local_files_only=True,
                trust_remote_code=True,
            )
            self.model.eval()

            load_time = time.time() - t0
            vram_info = ""
            if self.device == "cuda":
                allocated = torch.cuda.memory_allocated() / (1024 ** 2)
                reserved = torch.cuda.memory_reserved() / (1024 ** 2)
                vram_info = f", выделено VRAM: {allocated:.1f} МБ (резерв: {reserved:.1f} МБ)"

            logger.info(f"Qwen 1.5B успешно загружен за {load_time:.2f} сек{vram_info}.")
            self._is_loaded = True

        except Exception as e:
            logger.error(f"Критическая ошибка при загрузке нейросети Qwen: {e}", exc_info=True)
            raise RuntimeError(f"Не удалось инициализировать Qwen: {e}") from e

    def generate_scenes(self, input_data: StoryAnalyzeInput) -> List[SceneOutput]:
        if not self._is_loaded:
            self.load()

        if self.model is None or self.tokenizer is None:
            raise RuntimeError("Модель Qwen не загружена")

        try:
            import torch

            user_msg = build_user_prompt(input_data.text, input_data.characters)
            messages = [
                {"role": "system", "content": QWEN_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ]

            prompt_text = self.tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )

            inputs = self.tokenizer([prompt_text], return_tensors="pt").to(self.device)

            gen_kwargs = {
                "max_new_tokens": max(self.config.max_new_tokens, 1024),
                "repetition_penalty": self.config.repetition_penalty,
            }
            if self.config.temperature > 0.05:
                gen_kwargs["temperature"] = self.config.temperature
                gen_kwargs["top_p"] = self.config.top_p
                gen_kwargs["do_sample"] = True
            else:
                gen_kwargs["do_sample"] = False

            t_gen = time.time()
            with torch.no_grad():
                generated_ids = self.model.generate(
                    **inputs,
                    **gen_kwargs,
                )
            generated_ids = [
                out_ids[len(in_ids):] for in_ids, out_ids in zip(inputs.input_ids, generated_ids)
            ]
            response_text = self.tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]
            logger.info(f"Генерация Qwen завершена за {time.time() - t_gen:.2f} сек.")

            parsed_scenes = self._parse_json_response(response_text)
            if parsed_scenes:
                return parsed_scenes

            raise ValueError("Qwen не вернул корректный JSON со сценами")

        except Exception as e:
            logger.error(f"Ошибка при инференсе Qwen: {e}", exc_info=True)
            raise

    def _parse_json_response(self, response_text: str) -> Optional[List[SceneOutput]]:
        clean_text = re.sub(r"```(?:json)?", "", response_text).strip()
        data = None
        match = re.search(r"\[\s*\{.*\}\s*\]", clean_text, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
            except Exception:
                pass
        if not data:
            last_brace = clean_text.rfind("}")
            if last_brace != -1 and "[" in clean_text:
                start_bracket = clean_text.find("[")
                candidate = clean_text[start_bracket: last_brace + 1].strip() + "\n]"
                try:
                    data = json.loads(candidate)
                    logger.info(f"JSON успешно восстановлен после усечения (спасено элементов: {len(data)})")
                except Exception as err:
                    logger.debug(f"Salvage JSON failed: {err}")

        if not data:
            object_matches = re.findall(r"\{[^{}]*\"prompt\"[^{}]*\}", clean_text, re.DOTALL)
            if object_matches:
                salvaged_items = []
                for obj_str in object_matches:
                    try:
                        obj = json.loads(obj_str)
                        salvaged_items.append(obj)
                    except Exception:
                        continue
                if salvaged_items:
                    data = salvaged_items

        if not isinstance(data, list) or not data:
            return None

        scenes: List[SceneOutput] = []
        for idx, item in enumerate(data, start=1):
            if not isinstance(item, dict):
                continue
            seq_num = int(item.get("seq_num", idx))
            chunk_text = str(item.get("chunk_text", "")).strip()
            prompt = str(item.get("prompt", "")).strip()

            if chunk_text and prompt:
                scenes.append(SceneOutput(seq_num=seq_num, chunk_text=chunk_text, prompt=prompt))

        return scenes if scenes else None
