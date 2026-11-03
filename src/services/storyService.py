import io
import json
import uuid
import zipfile
from typing import Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import selectinload

from src.DAO.characterDAO import CharacterDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.DTO.sceneDTO import SceneResponseDTO
from src.DTO.storyDTO import (
    StoryCreateDTO,
    StoryDetailResponseDTO,
    StoryResponseDTO,
    StoryUpdateDTO,
    StoryWithCharactersResponseDTO,
)
from src.models import SceneStatus, Story, StoryStatus, User, UserRole


class StoryService:
    def __init__(self, storyDAO: StoryDAO, characterDAO: CharacterDAO):
        self.storyDAO = storyDAO
        self.characterDAO = characterDAO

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
        return StoryDetailResponseDTO.model_validate(story)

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

    async def add_character(self, story_id: uuid.UUID, character_id: uuid.UUID, user: User) -> StoryWithCharactersResponseDTO:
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

    async def remove_character(self, story_id: uuid.UUID, character_id: uuid.UUID, user: User) -> StoryWithCharactersResponseDTO:
        story = await self.storyDAO.get_story_with_characters(story_id)
        if not story:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="История не найдена")
        if story.user_id != user.id and user.role != UserRole.admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

        character = await self.characterDAO.get_by_id(character_id)
        if not character:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Персонаж не найден")

        await self.storyDAO.remove_character(story, character)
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
            story_content = f"# {story.title}\n\n"
            story_content += f"Статус: {status_str}\n"
            story_content += f"Создано: {story.created_at}\n\n"
            if story.characters:
                story_content += "## Персонажи:\n"
                for c in story.characters:
                    story_content += f"- **{c.name}**: {c.description}\n"
                story_content += "\n"
            story_content += "## Исходный текст:\n\n"
            story_content += story.text + "\n"
            zip_file.writestr("story.md", story_content)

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
                "scenes": [
                    {
                        "seq_num": s.seq_num,
                        "chunk_text": s.chunk_text,
                        "prompt": s.prompt,
                        "status": s.status.value if hasattr(s.status, "value") else str(s.status),
                        "images": [img.image_url for img in s.images],
                    }
                    for s in sorted(story.scenes, key=lambda x: x.seq_num)
                ],
            }
            zip_file.writestr("metadata.json", json.dumps(export_data, ensure_ascii=False, indent=2))

            storyboard = f"# Раскадровка: {story.title}\n\n"
            for s in sorted(story.scenes, key=lambda x: x.seq_num):
                scene_status_str = s.status.value if hasattr(s.status, "value") else str(s.status)
                storyboard += f"### Сцена {s.seq_num}\n"
                storyboard += f"**Текст:** {s.chunk_text}\n\n"
                storyboard += f"**Промпт:** {s.prompt}\n\n"
                storyboard += f"**Статус:** {scene_status_str}\n\n"
                if s.images:
                    storyboard += "**Изображения:**\n"
                    for img in s.images:
                        storyboard += f"- {img.image_url}\n"
                storyboard += "\n---\n\n"
            zip_file.writestr("storyboard.md", storyboard)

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

        raw_chunks = [p.strip() for p in story.text.split("\n\n") if p.strip()]
        if not raw_chunks:
            raw_chunks = [p.strip() for p in story.text.split("\n") if p.strip()]
        if not raw_chunks:
            raw_chunks = [story.text.strip()]

        char_names = ", ".join(c.name for c in story.characters) if story.characters else "персонаж"

        created_scenes = []
        for i, chunk in enumerate(raw_chunks, start=1):
            prompt = f"Digital fantasy artwork, cinematic frame {i}: {char_names} in setting - {chunk[:120]}, 8k resolution"
            scene = await scene_dao.create(
                story_id=story.id,
                seq_num=i,
                chunk_text=chunk,
                prompt=prompt,
                status=SceneStatus.pending,
            )
            created_scenes.append(SceneResponseDTO.model_validate(scene))

        await self.storyDAO.update(id=story.id, status=StoryStatus.processing)
        return created_scenes
