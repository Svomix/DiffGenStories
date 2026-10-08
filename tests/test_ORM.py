import uuid
from datetime import datetime

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from config import settings
from DAO import UserDAO, CharacterDAO, StoryDAO, SceneDAO, ImageDAO
from models import User, Character, Story, Scene, Image


@pytest_asyncio.fixture(scope='function')
async def create_engine():
    engine = create_async_engine(settings.DATABASE_URL_asyncpg, pool_size=5, max_overflow=10)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope='function')
def async_session_maker(create_engine):
    return async_sessionmaker(bind=create_engine, expire_on_commit=False)


@pytest_asyncio.fixture(scope="function")
async def create_session(async_session_maker) -> AsyncSession:
    async with async_session_maker() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture(scope="function")
async def default_user(create_session) -> User:
    dao = UserDAO()
    return await dao.create(
        create_session,
        username='fixture_user',
        email='fixture_user@test.com',
        password='fixture_password',
        role='author',
    )


@pytest_asyncio.fixture(scope="function")
async def default_story(create_session, default_user) -> Story:
    dao = StoryDAO()
    return await dao.create(
        create_session,
        user_id=default_user.id,
        title='Fixture Story',
        text='Fixture story text',
        status='draft',
    )


@pytest_asyncio.fixture(scope="function")
async def default_scene(create_session, default_story) -> Scene:
    dao = SceneDAO()
    return await dao.create(
        create_session,
        story_id=default_story.id,
        seq_num=1,
        chunk_text='Fixture scene text',
        prompt='Fixture scene prompt',
        status='pending',
    )


@pytest.mark.asyncio
class TestBD_Connection():
    async def test_bd_connection(self):
        engine = create_async_engine(
            url=settings.DATABASE_URL_asyncpg,
            echo=True,
            pool_size=5,
            max_overflow=10,
        )
        async with AsyncSession(engine) as session:
            res = await session.execute(text("SELECT 1"))
            assert res.scalar() == 1
        await engine.dispose()


@pytest.mark.asyncio
class Test_DAO_User():
    user_dao = UserDAO()

    @pytest.mark.parametrize("username, email, password, role", [
        ('new_user', 'asdasd@123', '12345', 'author'),
        ('admin_user', 'admin@example.com', 'admin_pass', 'admin'),
    ])
    async def test_create_user(self, create_session, username, email, password, role):
        new_user = await self.user_dao.create(
            create_session,
            username=username,
            password=password,
            email=email,
            role=role,
        )
        res = await create_session.execute(text("SELECT * FROM users WHERE email = :email"), {'email': email})
        db_user = res.mappings().first()
        assert db_user.username == username
        assert db_user.email == email
        assert db_user.role == role
        assert db_user.hashed_password == password
        assert isinstance(new_user.id, uuid.UUID)
        assert isinstance(db_user.created_at, datetime)

    async def test_create_user_with_invalid_role(self, create_session):
        with pytest.raises(SQLAlchemyError):
            await self.user_dao.create(
                create_session,
                username="new_user",
                password='asdasd@123',
                email='admin@example.com',
                role="asd"
            )

    @pytest.mark.parametrize("new_username, new_role", [
        ('updated_author', 'author'),
        ('updated_admin', 'admin'),
    ])
    async def test_update_user(self, create_session, default_user, new_username, new_role):
        updated = await self.user_dao.update(create_session, default_user.id, username=new_username, role=new_role)
        assert updated is not None
        assert updated.username == new_username
        assert updated.role == new_role
        res = await create_session.execute(text("SELECT * FROM users WHERE id = :id"), {'id': default_user.id})
        db_user = res.mappings().first()
        assert db_user.username == new_username
        assert db_user.role == new_role

    async def test_update_user_by_email(self, create_session, default_user):
        updated = await self.user_dao.update_by_email(create_session, default_user.email, username='updated_by_email')
        assert updated is not None
        assert updated.username == 'updated_by_email'
        res = await create_session.execute(text("SELECT * FROM users WHERE email = :email"), {'email': default_user.email})
        db_user = res.mappings().first()
        assert db_user.username == 'updated_by_email'

    async def test_delete_user(self, create_session, default_user):
        deleted = await self.user_dao.delete(create_session, default_user.id)
        assert deleted is not None
        assert deleted.id == default_user.id
        res = await create_session.execute(text("SELECT * FROM users WHERE id = :id"), {'id': default_user.id})
        assert res.mappings().first() is None

    async def test_delete_user_cascade(self, create_session, default_user):
        char_dao = CharacterDAO()
        story_dao = StoryDAO()
        char = await char_dao.create(create_session, user_id=default_user.id, name='CascadeChar', description='Desc')
        story = await story_dao.create(create_session, user_id=default_user.id, title='CascadeStory', text='Text')
        await self.user_dao.delete(create_session, default_user.id)
        res_char = await create_session.execute(text("SELECT * FROM characters WHERE id = :id"), {'id': char.id})
        assert res_char.mappings().first() is None
        res_story = await create_session.execute(text("SELECT * FROM stories WHERE id = :id"), {'id': story.id})
        assert res_story.mappings().first() is None

    async def test_create_user_with_characters_relationship(self, create_session):
        user = await self.user_dao.create(
            create_session,
            relationship_options=[selectinload(User.characters)],
            username='user_with_chars',
            email='user_chars@test.com',
            password='123',
            role='author',
            characters=[
                Character(name='Char 1', description='Desc 1'),
                Character(name='Char 2', description='Desc 2'),
            ],
        )
        assert len(user.characters) == 2
        assert user.characters[0].name == 'Char 1'
        assert user.characters[1].name == 'Char 2'
        res = await create_session.execute(
            text("SELECT * FROM characters WHERE user_id = :user_id"),
            {'user_id': user.id},
        )
        db_chars = res.mappings().all()
        assert len(db_chars) == 2

    async def test_create_user_with_stories_relationship(self, create_session):
        user = await self.user_dao.create(
            create_session,
            relationship_options=[selectinload(User.stories)],
            username='user_with_stories',
            email='user_stories@test.com',
            password='123',
            role='author',
            stories=[Story(title='Story Title', text='Story Text')],
        )
        assert len(user.stories) == 1
        assert user.stories[0].title == 'Story Title'
        res = await create_session.execute(
            text("SELECT * FROM stories WHERE user_id = :user_id"),
            {'user_id': user.id},
        )
        db_stories = res.mappings().all()
        assert len(db_stories) == 1

    async def test_get_user_with_characters(self, create_session, default_user):
        char_dao = CharacterDAO()
        await char_dao.create(create_session, user_id=default_user.id, name='UserChar', description='Desc')
        user = await self.user_dao.get_user_with_characters(create_session, default_user.id)
        assert user is not None
        assert len(user.characters) == 1
        assert user.characters[0].name == 'UserChar'

    async def test_get_user_with_stories_and_scenes(self, create_session, default_user):
        story_dao = StoryDAO()
        scene_dao = SceneDAO()
        story = await story_dao.create(create_session, user_id=default_user.id, title='Story S', text='Text S')
        await scene_dao.create(create_session, story_id=story.id, seq_num=1, chunk_text='c1', prompt='p1')
        user = await self.user_dao.get_user_with_stories_and_scenes(create_session, default_user.id)
        assert user is not None
        assert len(user.stories) == 1
        assert len(user.stories[0].scenes) == 1
        assert user.stories[0].scenes[0].chunk_text == 'c1'


@pytest.mark.asyncio
class Test_DAO_Character():
    character_dao = CharacterDAO()

    @pytest.mark.parametrize("name, description", [
        ('Arthur', 'King of Camelot'),
        ('Merlin', 'Court wizard'),
    ])
    async def test_create_character(self, create_session, default_user, name, description):
        new_char = await self.character_dao.create(
            create_session,
            user_id=default_user.id,
            name=name,
            description=description,
        )
        res = await create_session.execute(text("SELECT * FROM characters WHERE id = :id"), {'id': new_char.id})
        db_char = res.mappings().first()
        assert db_char.name == name
        assert db_char.description == description
        assert db_char.user_id == default_user.id
        assert isinstance(new_char.id, uuid.UUID)
        assert isinstance(db_char.created_at, datetime)

    @pytest.mark.parametrize("new_name, new_desc", [
        ('Sir Lancelot', 'First Knight'),
        ('Lancelot du Lac', 'Champion of the realm'),
    ])
    async def test_update_character(self, create_session, default_user, new_name, new_desc):
        char = await self.character_dao.create(create_session, user_id=default_user.id, name='Initial', description='Desc')
        updated = await self.character_dao.update(create_session, char.id, name=new_name, description=new_desc)
        assert updated is not None
        assert updated.name == new_name
        assert updated.description == new_desc
        res = await create_session.execute(text("SELECT * FROM characters WHERE id = :id"), {'id': char.id})
        db_char = res.mappings().first()
        assert db_char.name == new_name
        assert db_char.description == new_desc

    async def test_delete_character(self, create_session, default_user):
        char = await self.character_dao.create(create_session, user_id=default_user.id, name='To Delete', description='Desc')
        deleted = await self.character_dao.delete(create_session, char.id)
        assert deleted is not None
        assert deleted.id == char.id
        res = await create_session.execute(text("SELECT * FROM characters WHERE id = :id"), {'id': char.id})
        assert res.mappings().first() is None

    async def test_delete_character_cascade_story_link(self, create_session, default_user, default_story):
        char = await self.character_dao.create(create_session, user_id=default_user.id, name='Linked Char', description='Desc')
        await create_session.execute(
            text("INSERT INTO story_characters (story_id, character_id) VALUES (:s_id, :c_id)"),
            {'s_id': default_story.id, 'c_id': char.id},
        )
        await self.character_dao.delete(create_session, char.id)
        res = await create_session.execute(
            text("SELECT * FROM story_characters WHERE character_id = :c_id"),
            {'c_id': char.id},
        )
        assert res.mappings().first() is None

    async def test_create_character_with_user_relationship(self, create_session, default_user):
        char = await self.character_dao.create(
            create_session,
            relationship_options=[selectinload(Character.user)],
            user_id=default_user.id,
            name='Lancelot',
            description='Knight of Camelot',
        )
        assert char.user is not None
        assert char.user.id == default_user.id
        assert char.user.username == default_user.username

    async def test_get_by_user_id(self, create_session, default_user):
        await self.character_dao.create(create_session, user_id=default_user.id, name='C1', description='D1')
        await self.character_dao.create(create_session, user_id=default_user.id, name='C2', description='D2')
        chars = await self.character_dao.get_by_user_id(create_session, default_user.id)
        assert len(chars) == 2


@pytest.mark.asyncio
class Test_DAO_Story():
    story_dao = StoryDAO()

    @pytest.mark.parametrize("title, text_val, status", [
        ('Epic Story', 'Once upon a time...', 'draft'),
        ('Short Tale', 'In a distant galaxy...', 'published'),
    ])
    async def test_create_story(self, create_session, default_user, title, text_val, status):
        new_story = await self.story_dao.create(
            create_session,
            user_id=default_user.id,
            title=title,
            text=text_val,
            status=status,
        )
        res = await create_session.execute(text("SELECT * FROM stories WHERE id = :id"), {'id': new_story.id})
        db_story = res.mappings().first()
        assert db_story.title == title
        assert db_story.text == text_val
        assert db_story.status == status
        assert db_story.user_id == default_user.id
        assert isinstance(new_story.id, uuid.UUID)
        assert isinstance(db_story.created_at, datetime)

    @pytest.mark.parametrize("new_title, new_status", [
        ('Story Revision 1', 'draft'),
        ('Story Final', 'published'),
    ])
    async def test_update_story(self, create_session, default_story, new_title, new_status):
        updated = await self.story_dao.update(create_session, default_story.id, title=new_title, status=new_status)
        assert updated is not None
        assert updated.title == new_title
        assert updated.status == new_status
        res = await create_session.execute(text("SELECT * FROM stories WHERE id = :id"), {'id': default_story.id})
        db_story = res.mappings().first()
        assert db_story.title == new_title
        assert db_story.status == new_status

    async def test_delete_story(self, create_session, default_user):
        story = await self.story_dao.create(create_session, user_id=default_user.id, title='To Delete', text='Text')
        deleted = await self.story_dao.delete(create_session, story.id)
        assert deleted is not None
        assert deleted.id == story.id
        res = await create_session.execute(text("SELECT * FROM stories WHERE id = :id"), {'id': story.id})
        assert res.mappings().first() is None

    async def test_delete_story_cascade_scenes(self, create_session, default_user):
        scene_dao = SceneDAO()
        story = await self.story_dao.create(create_session, user_id=default_user.id, title='Cascade Story', text='Text')
        scene = await scene_dao.create(create_session, story_id=story.id, seq_num=1, chunk_text='Chunk', prompt='Prompt')
        await self.story_dao.delete(create_session, story.id)
        res = await create_session.execute(text("SELECT * FROM scenes WHERE id = :id"), {'id': scene.id})
        assert res.mappings().first() is None

    async def test_create_story_with_user_relationship(self, create_session, default_user):
        story = await self.story_dao.create(
            create_session,
            relationship_options=[selectinload(Story.user)],
            user_id=default_user.id,
            title='User Story',
            text='Story text',
        )
        assert story.user is not None
        assert story.user.id == default_user.id

    async def test_create_story_with_scenes_relationship(self, create_session, default_user):
        story = await self.story_dao.create(
            create_session,
            relationship_options=[selectinload(Story.scenes)],
            user_id=default_user.id,
            title='Story with Scenes',
            text='Scenes text',
            scenes=[
                Scene(seq_num=1, chunk_text='Part 1', prompt='Prompt 1'),
                Scene(seq_num=2, chunk_text='Part 2', prompt='Prompt 2'),
            ],
        )
        assert len(story.scenes) == 2
        assert story.scenes[0].seq_num == 1
        assert story.scenes[1].seq_num == 2
        res = await create_session.execute(
            text("SELECT * FROM scenes WHERE story_id = :story_id ORDER BY sequence_number"),
            {'story_id': story.id},
        )
        db_scenes = res.mappings().all()
        assert len(db_scenes) == 2
        assert db_scenes[0].sequence_number == 1
        assert db_scenes[1].sequence_number == 2

    @pytest.mark.parametrize("char_count", [1, 2])
    async def test_create_story_with_characters_relationship(self, create_session, default_user, char_count):
        char_dao = CharacterDAO()
        chars = [
            await char_dao.create(create_session, user_id=default_user.id, name=f'Hero_{i}', description=f'Desc_{i}')
            for i in range(char_count)
        ]
        story = await self.story_dao.create(
            create_session,
            relationship_options=[selectinload(Story.characters)],
            user_id=default_user.id,
            title=f'Story with {char_count} chars',
            text='Adventures of heroes',
            characters=chars,
        )
        assert len(story.characters) == char_count
        res = await create_session.execute(
            text("SELECT * FROM story_characters WHERE story_id = :story_id"),
            {'story_id': story.id},
        )
        db_links = res.mappings().all()
        assert len(db_links) == char_count

    async def test_get_story_with_scenes_and_images(self, create_session, default_user):
        char_dao = CharacterDAO()
        scene_dao = SceneDAO()
        img_dao = ImageDAO()

        char = await char_dao.create(create_session, user_id=default_user.id, name='Warrior', description='Fighter')
        story = await self.story_dao.create(
            create_session,
            relationship_options=[selectinload(Story.characters)],
            user_id=default_user.id,
            title='Epic Saga',
            text='Saga text',
            characters=[char],
        )
        scene = await scene_dao.create(create_session, story_id=story.id, seq_num=1, chunk_text='Opening', prompt='Landscape')
        await img_dao.create(create_session, scene_id=scene.id, image_url='asdasd1')

        loaded_story = await self.story_dao.get_story_with_scenes_and_images(create_session, story.id)
        assert loaded_story is not None
        assert len(loaded_story.characters) == 1
        assert len(loaded_story.scenes) == 1
        assert len(loaded_story.scenes[0].images) == 1
        assert loaded_story.scenes[0].images[0].image_url == 'asdasd1'


@pytest.mark.asyncio
class Test_DAO_Scene():
    scene_dao = SceneDAO()

    @pytest.mark.parametrize("seq_num, chunk_text, prompt, status", [
        (1, 'Scene chunk 1', 'Scene prompt 1', 'pending'),
        (2, 'Scene chunk 2', 'Scene prompt 2', 'completed'),
    ])
    async def test_create_scene(self, create_session, default_story, seq_num, chunk_text, prompt, status):
        new_scene = await self.scene_dao.create(
            create_session,
            story_id=default_story.id,
            seq_num=seq_num,
            chunk_text=chunk_text,
            prompt=prompt,
            status=status,
        )
        res = await create_session.execute(text("SELECT * FROM scenes WHERE id = :id"), {'id': new_scene.id})
        db_scene = res.mappings().first()
        assert db_scene.sequence_number == seq_num
        assert db_scene.chunk_text == chunk_text
        assert db_scene.prompt == prompt
        assert db_scene.status == status
        assert db_scene.story_id == default_story.id
        assert isinstance(new_scene.id, uuid.UUID)
        assert isinstance(db_scene.created_at, datetime)

    @pytest.mark.parametrize("new_chunk, new_status", [
        ('Updated scene chunk', 'completed'),
        ('Failed scene chunk', 'failed'),
    ])
    async def test_update_scene(self, create_session, default_scene, new_chunk, new_status):
        updated = await self.scene_dao.update(create_session, default_scene.id, chunk_text=new_chunk, status=new_status)
        assert updated is not None
        assert updated.chunk_text == new_chunk
        assert updated.status == new_status
        res = await create_session.execute(text("SELECT * FROM scenes WHERE id = :id"), {'id': default_scene.id})
        db_scene = res.mappings().first()
        assert db_scene.chunk_text == new_chunk
        assert db_scene.status == new_status

    async def test_delete_scene(self, create_session, default_story):
        scene = await self.scene_dao.create(create_session, story_id=default_story.id, seq_num=99, chunk_text='Chunk', prompt='Prompt')
        deleted = await self.scene_dao.delete(create_session, scene.id)
        assert deleted is not None
        assert deleted.id == scene.id
        res = await create_session.execute(text("SELECT * FROM scenes WHERE id = :id"), {'id': scene.id})
        assert res.mappings().first() is None

    async def test_delete_scene_cascade_images(self, create_session, default_story):
        img_dao = ImageDAO()
        scene = await self.scene_dao.create(create_session, story_id=default_story.id, seq_num=99, chunk_text='Chunk', prompt='Prompt')
        img = await img_dao.create(create_session, scene_id=scene.id, image_url='asdasd1')
        await self.scene_dao.delete(create_session, scene.id)
        res = await create_session.execute(text("SELECT * FROM image_artifacts WHERE id = :id"), {'id': img.id})
        assert res.mappings().first() is None

    async def test_create_scene_with_story_relationship(self, create_session, default_story):
        scene = await self.scene_dao.create(
            create_session,
            relationship_options=[selectinload(Scene.story)],
            story_id=default_story.id,
            seq_num=1,
            chunk_text='Text',
            prompt='Prompt',
        )
        assert scene.story is not None
        assert scene.story.id == default_story.id
        assert scene.story.title == default_story.title

    @pytest.mark.parametrize("image_urls", [
        (['asdasd1']),
        (['asdasd2', 'asdasd3']),
    ])
    async def test_create_scene_with_images_relationship(self, create_session, default_story, image_urls):
        scene = await self.scene_dao.create(
            create_session,
            relationship_options=[selectinload(Scene.images)],
            story_id=default_story.id,
            seq_num=10,
            chunk_text='Scene with images',
            prompt='Visual prompt',
            images=[Image(image_url=url) for url in image_urls],
        )
        assert len(scene.images) == len(image_urls)
        for i, url in enumerate(image_urls):
            assert scene.images[i].image_url == url
        res = await create_session.execute(
            text("SELECT * FROM image_artifacts WHERE scene_id = :scene_id"),
            {'scene_id': scene.id},
        )
        db_images = res.mappings().all()
        assert len(db_images) == len(image_urls)

    async def test_get_by_story_id(self, create_session, default_story):
        await self.scene_dao.create(create_session, story_id=default_story.id, seq_num=1, chunk_text='A', prompt='P1')
        await self.scene_dao.create(create_session, story_id=default_story.id, seq_num=2, chunk_text='B', prompt='P2')
        scenes = await self.scene_dao.get_by_story_id(create_session, default_story.id)
        assert len(scenes) == 2
        assert scenes[0].seq_num == 1
        assert scenes[1].seq_num == 2


@pytest.mark.asyncio
class Test_DAO_Image():
    image_dao = ImageDAO()

    @pytest.mark.parametrize("image_url", [
        'asdasd1',
        'asdasd2',
    ])
    async def test_create_image(self, create_session, default_scene, image_url):
        new_image = await self.image_dao.create(
            create_session,
            scene_id=default_scene.id,
            image_url=image_url,
        )
        res = await create_session.execute(text("SELECT * FROM image_artifacts WHERE id = :id"), {'id': new_image.id})
        db_image = res.mappings().first()
        assert db_image.image_url == image_url
        assert db_image.scene_id == default_scene.id
        assert isinstance(new_image.id, uuid.UUID)
        assert isinstance(db_image.created_at, datetime)

    @pytest.mark.parametrize("new_url", [
        'asdasd1',
        'asdasd2',
    ])
    async def test_update_image(self, create_session, default_scene, new_url):
        img = await self.image_dao.create(create_session, scene_id=default_scene.id, image_url='asdasd0')
        updated = await self.image_dao.update(create_session, img.id, image_url=new_url)
        assert updated is not None
        assert updated.image_url == new_url
        res = await create_session.execute(text("SELECT * FROM image_artifacts WHERE id = :id"), {'id': img.id})
        db_img = res.mappings().first()
        assert db_img.image_url == new_url

    async def test_delete_image(self, create_session, default_scene):
        img = await self.image_dao.create(create_session, scene_id=default_scene.id, image_url='asdasd1')
        deleted = await self.image_dao.delete(create_session, img.id)
        assert deleted is not None
        assert deleted.id == img.id
        res = await create_session.execute(text("SELECT * FROM image_artifacts WHERE id = :id"), {'id': img.id})
        assert res.mappings().first() is None

    async def test_create_image_with_scene_relationship(self, create_session, default_scene):
        img = await self.image_dao.create(
            create_session,
            relationship_options=[selectinload(Image.scene)],
            scene_id=default_scene.id,
            image_url='asdasd1',
        )
        assert img.scene is not None
        assert img.scene.id == default_scene.id
        assert img.scene.chunk_text == default_scene.chunk_text

    async def test_get_by_scene_id(self, create_session, default_scene):
        await self.image_dao.create(create_session, scene_id=default_scene.id, image_url='asdasd1')
        await self.image_dao.create(create_session, scene_id=default_scene.id, image_url='asdasd2')
        images = await self.image_dao.get_by_scene_id(create_session, default_scene.id)
        assert len(images) == 2