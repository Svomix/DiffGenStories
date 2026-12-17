import io
import json
import logging
import os
import uuid
import zipfile
from pathlib import Path
from typing import Optional, Sequence, Any

from fastapi import HTTPException, status
from sqlalchemy.orm import selectinload

from src.DAO.characterDAO import CharacterDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.DTO.sceneDTO import GenerationAcceptedResponseDTO, SceneResponseDTO
from src.DTO.storyDTO import (
    StoryCreateDTO,
    StoryDetailResponseDTO,
    StoryResponseDTO,
    StoryUpdateDTO,
    StoryWithCharactersResponseDTO,
)
from src.broker import EVENT_STORY_ANALYZED, NotificationEventMessage, RabbitMQBroker
from src.broker.layout_storage import (
    derive_story_seed,
    load_scene_metadata,
    parse_layout_json,
    save_scene_layout,
)
from src.models import SceneStatus, Story, StoryStatus, User, UserRole
from src.services.nlpClient import NLPClient
from src.services.sceneService import SceneService

logger = logging.getLogger("StoryService")


class StoryService:
    def __init__(
            self,
            storyDAO: StoryDAO,
            characterDAO: CharacterDAO,
            broker: RabbitMQBroker,
            nlp_client: Optional[NLPClient] = None,
    ):
        self.storyDAO = storyDAO
        self.characterDAO = characterDAO
        self.nlp_client = nlp_client
        self.broker = broker

    @staticmethod
    def _read_image_bytes(image_url: str) -> Optional[bytes]:
        filename = os.path.basename(image_url)
        search_dirs = Path(os.getenv("SHARED_STORAGE_DIR", "/shared_storage/images"))
        p = search_dirs / filename
        if p.is_file():
            try:
                return p.read_bytes()
            except Exception as e:
                logger.warning(f"Ошибка чтения файла изображения {p}: {e}")
        return None

    async def create(self, dto: StoryCreateDTO, user: User) -> StoryWithCharactersResponseDTO:
        characters = []
        if dto.character_ids:
            uid = user.id if user.role != UserRole.admin else None
            characters = await self.characterDAO.get_by_ids(dto.character_ids, user_id=uid)
            if len(characters) != len(dto.character_ids):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Некоторые персонажи не найдены или вам не принадлежат",
                )

        story_data = dto.model_dump(exclude={"character_ids"})
        story_data["user_id"] = user.id
        story_data["characters"] = list(characters)

        new_story = await self.storyDAO.create(
            relationship_options=[selectinload(Story.characters)],
            **story_data,
        )
        return StoryWithCharactersResponseDTO.model_validate(new_story)

    async def get_all(
            self,
            user: User,
            status: StoryStatus | None = None,
            limit: int = 50,
            offset: int = 0,
    ) -> Sequence[StoryWithCharactersResponseDTO]:
        status_val = status.value if status is not None else None
        stories = await self.storyDAO.get_by_user_id(
            user.id, status=status_val, limit=limit, offset=offset
        )
        return [StoryWithCharactersResponseDTO.model_validate(s) for s in stories]

    async def get_by_id(self, story_id: uuid.UUID, user: User) -> StoryDetailResponseDTO:
        story = await self.storyDAO.get_story_with_scenes_and_images(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        if (
                story.status == StoryStatus.processing
                and story.scenes
                and all(s.status == SceneStatus.ready for s in story.scenes)
        ):
            await self.storyDAO.update(id=story.id, status=StoryStatus.completed)
            story.status = StoryStatus.completed

        story_dto = StoryDetailResponseDTO.model_validate(story)
        shared_seed = derive_story_seed(story.id)
        story_dto.shared_seed = shared_seed
        for sc_dto in story_dto.scenes:
            meta = load_scene_metadata(sc_dto.id)
            sc_dto.shared_seed = shared_seed
            sc_dto.style_anchor = meta["style_anchor"] or None
            sc_dto.extracted_characters = meta["extracted_characters"] or None
            sc_dto.lmd_layout = meta["lmd_layout"]
            if not story_dto.style_anchor and meta["style_anchor"]:
                story_dto.style_anchor = meta["style_anchor"]
            if not story_dto.extracted_characters and meta["extracted_characters"]:
                story_dto.extracted_characters = meta["extracted_characters"]
        return story_dto

    async def update(self, story_id: uuid.UUID, dto: StoryUpdateDTO, user: User) -> StoryWithCharactersResponseDTO:
        story = await self.storyDAO.get_story_with_characters(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        if dto.character_ids is not None:
            uid = user.id if user.role != UserRole.admin else None
            characters = await self.characterDAO.get_by_ids(dto.character_ids, user_id=uid)
            if len(characters) != len(dto.character_ids):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Некоторые персонажи не найдены или вам не принадлежат",
                )
            await self.storyDAO.update_characters(story, characters)

        scalar_data = dto.model_dump(exclude={"character_ids"}, exclude_unset=True)
        if scalar_data:
            await self.storyDAO.update(id=story_id, **scalar_data)

        updated_story = await self.storyDAO.get_story_with_characters(story_id)
        return StoryWithCharactersResponseDTO.model_validate(updated_story)

    async def delete(self, story_id: uuid.UUID, user: User) -> StoryResponseDTO:
        story = await self.storyDAO.get_by_id(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        deleted_story = await self.storyDAO.delete(story_id)
        return StoryResponseDTO.model_validate(deleted_story)

    async def add_character(self, story_id: uuid.UUID, character_id: uuid.UUID,
                            user: User) -> StoryWithCharactersResponseDTO:
        story = await self.storyDAO.get_story_with_characters(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        character = await self.characterDAO.get_by_id(character_id)
        if not character:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Персонаж не найден")
        if character.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Вы не можете добавить чужого персонажа")

        await self.storyDAO.add_character(story, character)
        return StoryWithCharactersResponseDTO.model_validate(story)

    async def remove_character(self, story_id: uuid.UUID, character_id: uuid.UUID,
                               user: User) -> StoryWithCharactersResponseDTO:
        story = await self.storyDAO.get_story_with_characters(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        character = await self.characterDAO.get_by_id(character_id)
        if not character:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Персонаж не найден")

        new_story = await self.storyDAO.remove_character(story, character)
        if len(story.characters) == len(new_story.characters):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Такого персонажа нет в истории")
        return StoryWithCharactersResponseDTO.model_validate(story)

    async def export_archive(self, story_id: uuid.UUID, user: User) -> tuple[io.BytesIO, str]:
        story = await self.storyDAO.get_story_with_scenes_and_images(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            status_str = story.status.value if hasattr(story.status, "value") else str(story.status)
            story_lines = [
                f"Название: {story.title}",
                f"Статус: {status_str}",
                f"Создано: {story.created_at}",
                "",
            ]
            if story.characters:
                story_lines.append("Персонажи:")
                for c in story.characters:
                    story_lines.append(f"- {c.name}: {c.description}")
                story_lines.append("")
            story_lines.append("Исходный текст:")
            story_lines.append(story.text)
            story_lines.append("")
            zip_file.writestr("story.txt", "\n".join(story_lines))
            storyboard_lines = [
                f"Раскадровка: {story.title}",
                "=" * 50,
                "",
            ]

            scene_metadata_list = []
            for s in sorted(story.scenes, key=lambda x: x.seq_num):
                scene_status_str = s.status.value if hasattr(s.status, "value") else str(s.status)
                storyboard_lines.append(f"Сцена {s.seq_num}")
                storyboard_lines.append("-" * 30)
                storyboard_lines.append(f"Текст: {s.chunk_text}")
                storyboard_lines.append(f"Промпт: {s.prompt}")
                storyboard_lines.append(f"Статус: {scene_status_str}")

                scene_images_arc_paths = []
                if s.images:
                    storyboard_lines.append("Изображения:")
                    for idx, img in enumerate(s.images, start=1):
                        arc_image_name = f"images/scene_{s.seq_num}_{idx}.png"
                        scene_images_arc_paths.append(arc_image_name)

                        img_bytes = self._read_image_bytes(img.image_url)
                        if img_bytes is not None:
                            zip_file.writestr(arc_image_name, img_bytes)
                            storyboard_lines.append(f"- {arc_image_name}")
                        else:
                            storyboard_lines.append(f"- {arc_image_name} (файл недоступен в хранилище)")
                storyboard_lines.append("")

                scene_metadata_list.append(
                    {
                        "seq_num": s.seq_num,
                        "chunk_text": s.chunk_text,
                        "prompt": s.prompt,
                        "status": scene_status_str,
                        "images": scene_images_arc_paths,
                    }
                )

            zip_file.writestr("storyboard.txt", "\n".join(storyboard_lines))

            if user.role == UserRole.admin:
                export_data = {
                    "id": str(story.id),
                    "title": story.title,
                    "status": status_str,
                    "text": story.text,
                    "created_at": str(story.created_at),
                    "characters": [
                        {"id": str(c.id), "name": c.name, "description": c.description}
                        for c in story.characters
                    ],
                    "scenes": scene_metadata_list,
                }
                zip_file.writestr("metadata.json", json.dumps(export_data, ensure_ascii=False, indent=2))

        zip_buffer.seek(0)
        safe_title = "".join(c for c in story.title if c.isalnum() or c in (" ", "-", "_")).strip()
        filename = f"story_{safe_title or 'project'}_{str(story.id)[:8]}.zip"
        return zip_buffer, filename

    async def analyze_story(
            self, story_id: uuid.UUID, scene_dao: SceneDAO, user: User
    ) -> Sequence[SceneResponseDTO]:
        story = await self.storyDAO.get_story_with_characters(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")
        if not self.nlp_client:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="NLP клиент не инициализирован",
            )
        story.status = StoryStatus.processing
        try:
            nlp_res = await self.nlp_client.generate_scenes(
                story_id=str(story.id),
                prompt=story.text,
                characters=story.characters,
            )
            if not nlp_res or not nlp_res.scenes:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="NLP сервис не вернул сгенерированные сцены",
                )

            created_scenes = []
            ws_scenes_details = []
            shared_seed = derive_story_seed(story.id)
            style_anchor = getattr(nlp_res, "style_anchor", "") or ""
            extracted_characters = {
                c.name: c.description
                for c in getattr(nlp_res, "extracted_characters", [])
                if getattr(c, "name", "")
            }

            for item in nlp_res.scenes:
                scene = await scene_dao.create(
                    story_id=story.id,
                    seq_num=item.seq_num,
                    chunk_text=item.chunk_text,
                    prompt=item.prompt,
                    status=SceneStatus.pending,
                )
                layout_json = getattr(item, "layout_json", "") or ""
                parsed_layout = parse_layout_json(layout_json)
                if layout_json or style_anchor or extracted_characters:
                    save_scene_layout(
                        scene.id,
                        layout_json,
                        style_anchor=style_anchor,
                        extracted_characters=extracted_characters,
                    )
                scene_dto = SceneResponseDTO.model_validate(scene)
                scene_dto.shared_seed = shared_seed
                scene_dto.style_anchor = style_anchor or None
                scene_dto.extracted_characters = extracted_characters or None
                scene_dto.lmd_layout = parsed_layout
                created_scenes.append(scene_dto)
                ws_scenes_details.append(
                    {
                        "scene_id": str(scene.id),
                        "seq_num": scene.seq_num,
                        "chunk_text": scene.chunk_text,
                        "prompt": scene.prompt,
                        "lmd_layout": parsed_layout,
                    }
                )

            await self.storyDAO.update(id=story.id, status=StoryStatus.processing)

            if self.broker:
                try:
                    await self.broker.publish_event(
                        NotificationEventMessage(
                            event_type=EVENT_STORY_ANALYZED,
                            user_id=story.user_id,
                            story_id=story.id,
                            status=StoryStatus.processing.value,
                            message=f"История «{story.title}» проанализирована: создано {len(created_scenes)} сцен(ы).",
                            details={
                                "shared_seed": shared_seed,
                                "style_anchor": style_anchor,
                                "extracted_characters": extracted_characters,
                                "scenes": ws_scenes_details,
                            },
                        )
                    )
                except Exception as e:
                    logger.warning(f"Не удалось опубликовать событие story.analyzed: {e}")

            return created_scenes
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Ошибка генерации сцен NLP сервисом: {e}",
            )

    async def generate_scenes(
            self, story_id: uuid.UUID, scene_service: SceneService, user: User
    ) -> GenerationAcceptedResponseDTO:
        story = await self.storyDAO.get_story_with_scenes(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        if not story.scenes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="У истории нет созданных сцен для генерации. Сначала выполните анализ текста истории (/analyze).",
            )

        pending_scene_ids = [s.id for s in story.scenes if s.status != SceneStatus.ready]
        if not pending_scene_ids:
            pending_scene_ids = [s.id for s in story.scenes]

        return await scene_service.generate_images(pending_scene_ids, user)
