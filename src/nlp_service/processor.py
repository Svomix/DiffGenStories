import ast
import gc
import json
import logging
import os
import re
from typing import Any

from src.nlp_service.config import nlp_config

logger = logging.getLogger("QwenNLPProcessor")

SEGMENT_SYSTEM = """You are an expert storyboard artist. Split the given narrative story into 2 to 4 consecutive visual scenes for sequential illustration.
Each scene must be a vivid, concise descriptive sentence in English describing what is visually visible (characters, environment, action).
Separate each scene with the exact delimiter: ===SCENE===
Output ONLY the scenes separated by ===SCENE===, no introduction or greeting."""

ENTITY_GRAPH_SYSTEM = """You are a Lead Visual Story Director. Read the story scenes and extract a clean JSON specification for visual consistency across all panels:
1. "style_anchor": 5 to 8 words naming artistic medium, palette, and lighting mood matching THIS story's genre (NEVER mention places, buildings, rooms, streets, or props).
2. "characters": dictionary mapping EACH recurring character or creature name (short key) to ONLY its constant body/face/outfit appearance extracted STRICTLY from the user's text (NEVER include single-scene props, tools, weapons, locations, or actions).

CRITICAL RULES:
- Extract visual details (clothing, hair, glasses, colors) STRICTLY from the given story text!
- If the user wrote "brown leather jacket and round glasses", you MUST output "boy in round glasses and brown leather jacket".
- NEVER invent clothes.

Output format (valid JSON only):
{"style_anchor": "<medium, color palette, lighting mood>", "characters": {"<CharacterName>": "<exact clothing and appearance from text>"}}"""

SCENE_ENTITY_SYSTEM = """Given Known Characters and one Scene description, output ONLY valid JSON with:
1. "setting": ONLY the physical location, background, and atmosphere (under 9 words; exclude characters, animals, and objects in their hands).
2. "actions": dictionary mapping ONLY the Known Characters present in THIS scene (exact keys) to their short physical pose/interaction (under 7 words each).

Output format (valid JSON only):
{"setting": "<physical location, environment>", "actions": {"<CharacterName>": "<pose and action in this scene>"}}"""


def trim_words(text: str, max_words: int) -> str:
    words = str(text).strip().split()
    return " ".join(words[:max_words]) if len(words) > max_words else str(text).strip()


def extract_json_block(text: str) -> dict[str, Any] | None:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    raw = m.group(0)
    for parser in (json.loads, ast.literal_eval):
        try:
            res = parser(raw)
            if isinstance(res, dict):
                return res
        except Exception:
            pass
    return None


def filter_actions_by_scene(
    actions: dict[str, str],
    char_dict: dict[str, str],
    scene_text: str,
) -> dict[str, str]:
    """Строгая привязка сущностей к конкретной сцене (Text Grounding).
    Исключает персонажей, которые не присутствуют и не упоминаются в тексте данного кадра.
    """
    if not actions:
        first_k = next(iter(char_dict))
        return {first_k: trim_words(scene_text, 6)}

    if len(char_dict) <= 1:
        return actions

    text_lower = scene_text.lower()
    filtered: dict[str, str] = {}

    female_markers = {
        "girl", "woman", "female", "lady", "she", "mira",
        "sister", "mother", "princess", "witch", "heroine",
    }
    male_markers = {
        "boy", "man", "male", "guy", "he", "leo",
        "brother", "father", "prince", "wizard", "hero", "toby",
    }
    generic_words = {
        "glowing", "metallic", "bright", "dark", "light", "neon", "blue", "yellow", "green",
        "red", "black", "white", "small", "large", "tall", "short", "old", "young", "ancient",
        "futuristic", "heavy", "shiny", "warm", "cold", "with", "wear", "wearing", "have",
        "holding", "stands", "looks", "looking", "beside", "suit", "case", "surface",
        "round", "leather", "cotton", "jacket", "coat", "eyes", "face",
    }

    for c_key, pose in actions.items():
        if not pose or not str(pose).strip():
            continue

        c_key_clean = str(c_key).replace("_", " ").lower()
        key_parts = [p for p in re.findall(r"\b[a-zA-Z]{3,}\b", c_key_clean)]

        direct_match = any(re.search(rf"\b{re.escape(p)}\b", text_lower) for p in key_parts)

        pronoun_match = False
        if any(w in female_markers for w in key_parts):
            if re.search(r"\b(she|her)\b", text_lower):
                pronoun_match = True
        if any(w in male_markers for w in key_parts):
            if re.search(r"\b(he|his|him)\b", text_lower):
                pronoun_match = True

        desc = char_dict.get(c_key, "").lower()
        desc_words = set(re.findall(r"\b[a-zA-Z]{4,}\b", desc)) - generic_words
        scene_words = set(re.findall(r"\b[a-zA-Z]{4,}\b", text_lower))
        desc_overlap = len(desc_words & scene_words) >= 1

        if direct_match or pronoun_match or desc_overlap:
            filtered[c_key] = pose

    if not filtered:
        first_k = next(iter(actions.keys()))
        filtered[first_k] = actions[first_k]

    return filtered


class QwenNLPProcessor:
    """Модуль NLP на базе Qwen2.5-3B-Instruct.
    Отвечает за:
    1. Сегментацию связного текста истории на последовательные сцены.
    2. Извлечение глобального стиля (style_anchor) и паспортов персонажей (characters).
    3. Покадровое извлечение окружения (setting) и действий персонажей (actions).
    """

    def __init__(self, model_path: str | None = None, device: str | None = None):
        self.model_path = model_path or nlp_config.model_path
        self.requested_device = device or nlp_config.device
        self.device = "cpu"
        self.model = None
        self.tokenizer = None
        self.is_loaded = False

    def load(self) -> None:
        if self.is_loaded and self.model is not None:
            return

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        use_cuda = self.requested_device == "cuda" and torch.cuda.is_available()
        self.device = "cuda" if use_cuda else "cpu"
        torch_dtype = torch.float16 if use_cuda else torch.float32
        local_only = os.path.exists(self.model_path)

        logger.info("Однократная загрузка Qwen2.5-3B из '%s' (%s)...", self.model_path, self.device)
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_path,
            local_files_only=local_only,
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_path,
            dtype=torch_dtype,
            device_map=None,
            local_files_only=local_only,
        )
        self.model.eval()
        if use_cuda:
            self.model.to(self.device)
        self.is_loaded = True
        logger.info("Qwen2.5-3B успешно загружена в память (%s).", self.device)

    def ensure_gpu(self) -> None:
        import torch

        if self.model is not None and self.device == "cuda" and torch.cuda.is_available():
            if next(self.model.parameters()).device.type != "cuda":
                self.model.to(self.device)

    def to_cpu(self) -> None:
        """Паркует веса в RAM для освобождения VRAM под SDXL без выгрузки с диска."""
        import torch

        if self.model is not None and torch.cuda.is_available():
            self.model.to("cpu")
            torch.cuda.empty_cache()

    def unload(self) -> None:
        import torch

        if self.model is not None:
            del self.model
            del self.tokenizer
            self.model = None
            self.tokenizer = None
            self.is_loaded = False
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Qwen выгружена из памяти.")

    def query_chat(self, system_prompt: str, user_prompt: str, max_new_tokens: int = 180) -> str:
        import torch

        if not self.is_loaded:
            self.load()
        self.ensure_gpu()
        msgs = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        prompt_str = self.tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inputs = self.tokenizer([prompt_str], return_tensors="pt").to(self.model.device)
        with torch.no_grad():
            out = self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                pad_token_id=self.tokenizer.eos_token_id,
            )
        return self.tokenizer.decode(
            out[0][inputs["input_ids"].shape[1] :],
            skip_special_tokens=True,
        ).strip()

    def process_story(
        self,
        raw_story: str,
        user_characters: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        # Шаг 1: Сегментация на 2..4 последовательные визуальные сцены
        seg_raw = self.query_chat(SEGMENT_SYSTEM, f"Story:\n{raw_story}", max_new_tokens=260)
        parts = [p.strip() for p in seg_raw.split("===SCENE===") if p.strip()]
        if not parts:
            parts = [s.strip() for s in re.split(r"\n+|\. ", raw_story) if len(s.strip()) > 10][:4]
        if not parts:
            parts = [raw_story]
        scenes = parts[:4]

        # Шаг 2: Глобальный анализ сущностей и стиля
        joined_scenes = "\n".join(f"- Scene {i + 1}: {sc}" for i, sc in enumerate(scenes))
        graph_out = self.query_chat(ENTITY_GRAPH_SYSTEM, f"Scenes:\n{joined_scenes}", max_new_tokens=220)
        graph = extract_json_block(graph_out) or {}

        style_anchor = trim_words(
            graph.get("style_anchor", "warm storybook digital illustration, soft lighting"),
            10,
        )
        raw_chars = graph.get("characters") or {}
        char_dict = {str(k).strip(): trim_words(v, 15) for k, v in raw_chars.items() if str(v).strip()}

        # Приоритетно применяем паспорта персонажей, созданных пользователем в БД
        if user_characters:
            lower_map = {k.lower(): k for k in char_dict}
            for name, desc in user_characters.items():
                clean_name = str(name).strip()
                clean_desc = trim_words(desc, 15)
                if not clean_name or not clean_desc:
                    continue
                existing_key = lower_map.get(clean_name.lower())
                if existing_key:
                    del char_dict[existing_key]
                char_dict[clean_name] = clean_desc
                lower_map[clean_name.lower()] = clean_name

        if not char_dict:
            char_dict = {"Protagonist": trim_words(scenes[0].split(",")[0], 12)}

        # Шаг 3: Покадровая декомпозиция (setting, actions) + Text Grounding
        scenes_structured = []
        for i, sc in enumerate(scenes):
            decomp_out = self.query_chat(
                SCENE_ENTITY_SYSTEM,
                f"Known Characters: {list(char_dict.keys())}\nScene: {sc}",
                max_new_tokens=150,
            )
            s_json = extract_json_block(decomp_out) or {}
            setting = trim_words(s_json.get("setting", "scenic background"), 9)
            raw_actions = s_json.get("actions") or {}
            actions = filter_actions_by_scene(raw_actions, char_dict, sc)
            scenes_structured.append(
                {
                    "scene_idx": i + 1,
                    "raw_text": sc,
                    "setting": setting,
                    "actions": actions,
                }
            )

        return {
            "scenes": scenes,
            "style_anchor": style_anchor,
            "characters": char_dict,
            "scenes_structured": scenes_structured,
        }
