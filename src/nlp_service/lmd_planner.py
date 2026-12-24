import ast
import re
from typing import Any


LMD_TABLE_K1_INSTRUCTION = (
    "You are an intelligent bounding box generator. I will provide you with a caption for a photo, "
    "image, or painting. Your task is to generate the bounding boxes for the objects mentioned in "
    "the caption, along with a background prompt describing the scene. The images are of size "
    "512x512. The top-left corner has coordinate [0, 0]. The bottom-right corner has coordinate "
    "[512, 512]. The bounding boxes should not overlap or go beyond the image boundaries. Each "
    "bounding box should be in the format of (object name, [top-left x coordinate, top-left y "
    "coordinate, box width, box height]) and should not include more than one object. Do not put "
    "objects that are already provided in the bounding boxes into the background prompt. Do not "
    "include non-existing or excluded objects in the background prompt. Use \"A realistic scene\" "
    "as the background prompt if no background is given in the prompt. If needed, you can make "
    "reasonable guesses. Please refer to the example below for the desired format."
)

LMD_TABLE_K2_EXAMPLES = [
    (
        "Caption: A realistic image of landscape scene depicting a green car parking on the left of a blue truck, with a red air balloon and a bird in the sky",
        "Objects: [('a green car', [21, 281, 211, 159]), ('a blue truck', [269, 283, 209, 160]), ('a red air balloon', [66, 8, 145, 135]), ('a bird', [296, 42, 143, 100])]\n"
        "Background prompt: A realistic landscape scene\n"
        "Negative prompt:",
    ),
    (
        "Caption: A realistic top-down view of a wooden table with two apples on it",
        "Objects: [('a wooden table', [20, 148, 472, 216]), ('an apple', [150, 226, 100, 100]), ('an apple', [280, 226, 100, 100])]\n"
        "Background prompt: A realistic top-down view\n"
        "Negative prompt:",
    ),
    (
        "Caption: A realistic scene of three skiers standing in a line on the snow near a palm tree",
        "Objects: [('a skier', [5, 152, 139, 168]), ('a skier', [278, 192, 121, 158]), ('a skier', [148, 173, 124, 155]), ('a palm tree', [404, 105, 103, 251])]\n"
        "Background prompt: A realistic outdoor scene with snow\n"
        "Negative prompt:",
    ),
    (
        "Caption: An oil painting of a pink dolphin jumping on the left of a steam boat on the sea",
        "Objects: [('a steam boat', [232, 225, 257, 149]), ('a jumping pink dolphin', [21, 249, 189, 123])]\n"
        "Background prompt: An oil painting of the sea\n"
        "Negative prompt:",
    ),
    (
        "Caption: A cute cat and an angry dog without birds",
        "Objects: [('a cute cat', [51, 67, 271, 324]), ('an angry dog', [302, 119, 211, 228])]\n"
        "Background prompt: A realistic scene\n"
        "Negative prompt: birds",
    ),
    (
        "Caption: Two pandas in a forest without flowers",
        "Objects: [('a panda', [30, 171, 212, 226]), ('a panda', [264, 173, 222, 221])]\n"
        "Background prompt: A forest\n"
        "Negative prompt: flowers",
    ),
    (
        "Caption: An oil painting of a living room scene without chairs with a painting mounted on the wall, a cabinet below the painting, and two flower vases on the cabinet",
        "Objects: [('a painting', [88, 85, 335, 203]), ('a cabinet', [57, 308, 404, 201]), ('a flower vase', [166, 222, 92, 108]), ('a flower vase', [328, 222, 92, 108])]\n"
        "Background prompt: An oil painting of a living room scene\n"
        "Negative prompt: chairs",
    ),
]

STOP_TOKENS = {
    "a", "an", "the", "of", "in", "on", "at", "with", "and", "or", "to", "for",
    "by", "from", "is", "are", "was", "were", "his", "her", "its", "their",
    "this", "that", "as", "into", "under", "near", "beside", "named", "wearing",
}


def _norm_tok(w: str) -> str:
    return re.sub(r"(?:ing|ed|s|es)$", "", w)


def content_tokens(text: str) -> set[str]:
    return {
        _norm_tok(w)
        for w in re.findall(r"[a-z0-9]+", str(text).lower())
        if w not in STOP_TOKENS and len(w) > 1
    }


def strip_leading_name(pose: str, name: str) -> str:
    return re.sub(rf"^{re.escape(name)}[\s,:]+", "", str(pose).strip(), flags=re.IGNORECASE).strip()


def trim_words(text: str, max_words: int) -> str:
    words = str(text).strip().split()
    return " ".join(words[:max_words]) if len(words) > max_words else str(text).strip()


def _extract_bracket_list(text: str, start_marker: str = "Objects:") -> str | None:
    idx = text.find(start_marker)
    if idx == -1:
        return None
    br_start = text.find("[", idx)
    if br_start == -1:
        return None
    depth = 0
    for pos in range(br_start, len(text)):
        ch = text[pos]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return text[br_start : pos + 1]
    return None


def parse_lmd_output(raw_text: str, source_caption: str, max_boxes: int | None = 2) -> dict[str, Any]:
    full = "Objects:" + raw_text if not raw_text.lstrip().startswith("Objects:") else raw_text
    objects: list[tuple[str, list[int]]] = []
    bg_prompt = "A realistic scene"
    neg_prompt = ""

    list_str = _extract_bracket_list(full, "Objects:")
    if list_str:
        try:
            parsed = ast.literal_eval(list_str)
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, (list, tuple)) and len(item) == 2:
                        name, box = str(item[0]).strip(), item[1]
                        if isinstance(box, (list, tuple)) and len(box) == 4 and name:
                            x, y, w, h = [int(round(float(v))) for v in box]
                            x = max(0, min(460, x))
                            y = max(0, min(460, y))
                            w = max(48, min(512 - x, w))
                            h = max(48, min(512 - y, h))
                            if (w * h) < 0.75 * 512 * 512:
                                objects.append((name, [x, y, w, h]))
        except Exception:
            pass

    m_bg = re.search(r"Background prompt:\s*(.+)", full)
    if m_bg:
        bg_prompt = m_bg.group(1).strip().rstrip(".")

    if not objects:
        short_fallback = " ".join(source_caption.split()[:8])
        objects = [(short_fallback, [96, 64, 320, 384])]

    if max_boxes is not None and len(objects) > max_boxes:
        objects = objects[:max_boxes]

    return {
        "objects": objects,
        "background_prompt": bg_prompt,
        "negative_prompt": neg_prompt,
        "raw_lmd": full.strip(),
    }


def bind_entity_dict_to_lmd(
    lmd_data: dict[str, Any],
    style_anchor: str,
    char_dict: dict[str, str],
    actions: dict[str, str],
    setting: str,
) -> dict[str, Any]:
    raw_objects = list(lmd_data["objects"])
    setting_tokens = content_tokens(setting)

    key_lookup = {k.lower(): k for k in char_dict}
    active_actions: dict[str, str] = {}
    for k, pose in (actions or {}).items():
        canon = k if k in char_dict else key_lookup.get(str(k).strip().lower())
        if canon and canon in char_dict:
            cleaned_pose = strip_leading_name(str(pose), canon)
            active_actions[canon] = trim_words(cleaned_pose or str(pose), 7)

    pair_scores = []
    for obj_idx, (cap, box) in enumerate(raw_objects):
        box_tokens = content_tokens(cap)
        box_area_frac = (box[2] * box[3]) / (512.0 * 512.0)
        for char_key, pose in active_actions.items():
            id_tokens = content_tokens(char_key) | content_tokens(char_dict[char_key])
            act_only_tokens = content_tokens(pose) - setting_tokens - id_tokens
            name_hit = 1 if re.search(rf"\b{re.escape(char_key.lower())}\b", cap.lower()) else 0
            id_overlap = len(box_tokens & id_tokens)
            act_overlap = len(box_tokens & act_only_tokens)
            if name_hit > 0 or id_overlap > 0 or act_overlap > 0:
                score = name_hit * 10.0 + id_overlap * 2.5 + act_overlap * 1.0 + box_area_frac * 2.0
                pair_scores.append((score, -obj_idx, obj_idx, char_key))

    pair_scores.sort(reverse=True)
    assigned_obj_to_char: dict[int, str] = {}
    assigned_chars: set[str] = set()
    for _score, _neg_idx, obj_idx, char_key in pair_scores:
        if obj_idx not in assigned_obj_to_char and char_key not in assigned_chars:
            assigned_obj_to_char[obj_idx] = char_key
            assigned_chars.add(char_key)

    bound_trait_tokens: set[str] = set()
    for ck in assigned_chars:
        bound_trait_tokens |= content_tokens(ck) | content_tokens(char_dict[ck])

    n_active = max(1, len(active_actions))
    per_char_desc_words = 15
    per_char_pose_words = 8 if n_active == 1 else 6

    char_boxes = []
    prop_boxes = []
    for obj_idx, (cap, box) in enumerate(raw_objects):
        if obj_idx in assigned_obj_to_char:
            ck = assigned_obj_to_char[obj_idx]
            ck_clean = ck.replace("_", " ").strip()
            desc = trim_words(char_dict[ck], per_char_desc_words)
            pose = trim_words(active_actions[ck], per_char_pose_words)
            if not re.search(rf"\b{re.escape(ck_clean.lower())}\b", desc.lower()):
                desc_with_subject = f"{ck_clean}, {desc}"
            else:
                desc_with_subject = desc
            anchored = trim_words(
                f"{desc_with_subject}, {pose}" if pose else desc_with_subject,
                per_char_desc_words + per_char_pose_words + 2,
            )
            char_boxes.append((anchored, box))
        else:
            box_tokens = content_tokens(cap)
            if box_tokens and setting_tokens:
                overlap_set = box_tokens & setting_tokens
                if box_tokens.issubset(setting_tokens) or (
                    len(overlap_set) >= 2 and len(overlap_set) / len(box_tokens) >= 0.70
                ):
                    continue
            if box_tokens and bound_trait_tokens and box_tokens.issubset(bound_trait_tokens):
                continue
            inactive_char_name_tokens: set[str] = set()
            for oc in char_dict:
                if oc not in active_actions:
                    inactive_char_name_tokens |= content_tokens(oc)
            if box_tokens and inactive_char_name_tokens and (box_tokens & inactive_char_name_tokens):
                continue
            prop_boxes.append((trim_words(cap, 8), box))

    max_keep = max(2, len(active_actions))
    kept = (char_boxes + prop_boxes)[:max_keep]
    if not kept and raw_objects:
        kept = [(trim_words(raw_objects[0][0], 10), raw_objects[0][1])]

    consistent_bg = trim_words(f"{trim_words(style_anchor, 10)}, {trim_words(setting, 9)}", 19)
    return {
        "objects": kept,
        "background_prompt": consistent_bg,
        "negative_prompt": "",
        "raw_lmd": lmd_data.get("raw_lmd", ""),
    }


class LMDPlanner:
    """Модуль LMD Stage 1:
    Формирует пространственные ограничивающие рамки (bounding boxes)
    и связывает их с глобальным словарем персонажей и стилем.
    """

    def __init__(self, nlp_processor):
        self.nlp = nlp_processor

    def plan_scene_layout(
        self,
        scene_structured: dict[str, Any],
        style_anchor: str,
        char_dict: dict[str, str],
    ) -> dict[str, Any]:
        setting = scene_structured["setting"]
        actions = scene_structured["actions"]
        raw_sc = scene_structured["raw_text"]

        clauses = []
        key_lookup = {k.lower(): k for k in char_dict}
        for k, pose in actions.items():
            c_key = k if k in char_dict else key_lookup.get(str(k).strip().lower())
            if c_key:
                cleaned_p = strip_leading_name(str(pose), c_key)
                clauses.append(f"{c_key}, {trim_words(char_dict[c_key], 11)}, {trim_words(cleaned_p, 6)}")
        consistent_query = (" and ".join(clauses) + f", in {setting}.") if clauses else raw_sc

        self.nlp.load()
        self.nlp.ensure_gpu()
        msgs = [{"role": "system", "content": LMD_TABLE_K1_INSTRUCTION}]
        for u_ex, a_ex in LMD_TABLE_K2_EXAMPLES:
            msgs.append({"role": "user", "content": u_ex})
            msgs.append({"role": "assistant", "content": a_ex})
        msgs.append({"role": "user", "content": f"Caption: {consistent_query}"})

        prompt_str = (
            self.nlp.tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            + "Objects:"
        )
        inputs = self.nlp.tokenizer([prompt_str], return_tensors="pt").to(self.nlp.model.device)
        import torch

        with torch.no_grad():
            out = self.nlp.model.generate(
                **inputs,
                max_new_tokens=160,
                do_sample=False,
                pad_token_id=self.nlp.tokenizer.eos_token_id,
            )
        gen = self.nlp.tokenizer.decode(
            out[0][inputs["input_ids"].shape[1] :],
            skip_special_tokens=True,
        )
        raw_lmd = parse_lmd_output(gen, consistent_query, max_boxes=None)

        return bind_entity_dict_to_lmd(raw_lmd, style_anchor, char_dict, actions, setting)
