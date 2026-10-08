import uuid

from sqlalchemy.orm import mapped_column, Mapped, relationship
from sqlalchemy import String, Enum, ForeignKey, Text, Integer

from db import Base, IdBase

role = Enum(
    'author', 'admin',
    name='Roles',
    native_enum=False,
    length=20
)


class User(IdBase):
    __tablename__ = 'users'
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    password: Mapped[str] = mapped_column("hashed_password", String(256), nullable=False)
    role: Mapped[str] = mapped_column(role, nullable=False, default='author', server_default='author')
    characters: Mapped[list["Character"]] = relationship(back_populates='user', cascade="all, delete-orphan", passive_deletes=True)
    stories: Mapped[list["Story"]] = relationship(back_populates='user', cascade="all, delete-orphan", passive_deletes=True)


class Character(IdBase):
    __tablename__ = 'characters'
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    user: Mapped["User"] = relationship(back_populates='characters')
    stories: Mapped[list["Story"]] = relationship(secondary='story_characters', back_populates='characters')


class Story(IdBase):
    __tablename__ = 'stories'
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete='CASCADE'), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='draft', server_default='draft')

    user: Mapped['User'] = relationship(back_populates='stories')
    scenes: Mapped[list["Scene"]] = relationship(
        back_populates='story',
        cascade="all, delete-orphan",
        order_by="Scene.seq_num",
        passive_deletes=True
    )
    characters: Mapped[list["Character"]] = relationship(secondary='story_characters', back_populates='stories')


class StoryCharacter(Base):
    __tablename__ = 'story_characters'
    story_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('stories.id', ondelete='CASCADE'), primary_key=True)
    character_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('characters.id', ondelete='CASCADE'), primary_key=True,
                                                    index=True)


class Scene(IdBase):
    __tablename__ = 'scenes'
    story_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('stories.id', ondelete='CASCADE'), nullable=False,
                                                index=True)
    seq_num: Mapped[int] = mapped_column("sequence_number", Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='pending', server_default='pending')
    story: Mapped["Story"] = relationship(back_populates='scenes')
    images: Mapped[list["Image"]] = relationship(back_populates='scene', cascade="all, delete-orphan", passive_deletes=True)


class Image(IdBase):
    __tablename__ = 'image_artifacts'
    scene_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('scenes.id', ondelete='CASCADE'), nullable=False, index=True)
    image_url: Mapped[str] = mapped_column(String(512), nullable=False)
    scene: Mapped["Scene"] = relationship(back_populates='images')
