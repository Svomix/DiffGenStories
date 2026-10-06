from datetime import datetime, timezone
import uuid

from sqlalchemy.orm import mapped_column, Mapped, relationship
from sqlalchemy import UUID, String, Enum, TIMESTAMP, ForeignKey, Text, Integer, func

from db import Base
from typing import Annotated

uuidpk = Annotated[uuid.UUID, mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)]

role = Enum(
    'author', 'admin',
    name='Roles',
    native_enum=False,
    length=20
)


class User(Base):
    __tablename__ = 'users'
    id: Mapped[uuidpk]
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    password: Mapped[str] = mapped_column("hashed_password", String(256), nullable=False)
    role: Mapped[str] = mapped_column(role, nullable=False, default='author')
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    characters: Mapped[list["Character"]] = relationship(back_populates='users')


class Character(Base):
    __tablename__ = 'characters'
    id: Mapped[uuidpk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    users: Mapped["User"] = relationship(back_populates='characters')


class Story(Base):
    __tablename__ = 'stories'
    id: Mapped[uuidpk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete='CASCADE'), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='draft')
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())


class StoryCharacter(Base):
    __tablename__ = 'story_characters'
    story_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('stories.id',ondelete='CASCADE'), nullable=False,
                                                primary_key=True)
    character_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('characters.id', ondelete='CASCADE'), nullable=False,
                                                    primary_key=True, index=True)


class Scene(Base):
    __tablename__ = 'scenes'
    id: Mapped[uuidpk]
    story_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('stories.id', ondelete='CASCADE'), nullable=False,
                                                index=True)
    seq_num: Mapped[int] = mapped_column("sequence_number", Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='pending')
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())


class Image(Base):
    __tablename__ = 'image_artifacts'
    id: Mapped[uuidpk]
    scene_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('scenes.id', ondelete='CASCADE'), nullable=False, index=True)
    image_url: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
