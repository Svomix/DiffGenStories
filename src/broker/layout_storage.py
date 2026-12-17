import json
import logging
import os
import uuid
import zlib
from pathlib import Path
from typing import Any

logger = logging.getLogger("LayoutStorage")


def get_layouts_dir() -> Path:
    base = Path(os.getenv("LAYOUT_STORAGE_DIR", "shared_storage/layouts"))
    base.mkdir(parents=True, exist_ok=True)
    return base


def derive_story_seed(story_id: uuid.UUID | str) -> int:
    """Вычисляет детерминированный уникальный shared_seed для истории по ее UUID.
    У разных историй разные сиды, а у всех сцен одной истории — строго общий.
    """
    try:
        uid = story_id if isinstance(story_id, uuid.UUID) else uuid.UUID(str(story_id))
        seed = int(uid.int % 2_147_483_647)
    except (ValueError, AttributeError):
        seed = int(zlib.crc32(str(story_id).encode("utf-8")) & 0x7FFFFFFF)
    return seed if seed > 0 else 2026


def parse_layout_json(layout_json: str | None) -> dict[str, Any] | None:
    if not layout_json:
        return None
    try:
        parsed = json.loads(layout_json)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    return None


def save_scene_layout(
    scene_id: uuid.UUID | str,
    layout_json: str,
    style_anchor: str = "",
    extracted_characters: dict[str, str] | None = None,
) -> None:
    if not layout_json and not style_anchor and not extracted_characters:
        return
    path = get_layouts_dir() / f"{scene_id}.json"
    payload = {
        "layout_json": layout_json or "",
        "style_anchor": style_anchor or "",
        "extracted_characters": extracted_characters or {},
    }
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        logger.warning("Не удалось сохранить служебный layout для сцены %s: %s", scene_id, e)


def load_scene_metadata(scene_id: uuid.UUID | str) -> dict[str, Any]:
    path = get_layouts_dir() / f"{scene_id}.json"
    if not path.is_file():
        return {
            "layout_json": "",
            "lmd_layout": None,
            "style_anchor": "",
            "extracted_characters": {},
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            layout_str = str(data.get("layout_json", ""))
            chars = data.get("extracted_characters")
            return {
                "layout_json": layout_str,
                "lmd_layout": parse_layout_json(layout_str),
                "style_anchor": str(data.get("style_anchor", "")),
                "extracted_characters": chars if isinstance(chars, dict) else {},
            }
    except Exception as e:
        logger.warning("Не удалось прочитать служебный layout для сцены %s: %s", scene_id, e)
    return {
        "layout_json": "",
        "lmd_layout": None,
        "style_anchor": "",
        "extracted_characters": {},
    }


def load_scene_layout(scene_id: uuid.UUID | str) -> tuple[str, str]:
    meta = load_scene_metadata(scene_id)
    return meta["layout_json"], meta["style_anchor"]


def delete_scene_layout(scene_id: uuid.UUID | str) -> None:
    path = get_layouts_dir() / f"{scene_id}.json"
    try:
        if path.is_file():
            path.unlink()
    except Exception as e:
        logger.warning("Не удалось удалить служебный layout для сцены %s: %s", scene_id, e)
