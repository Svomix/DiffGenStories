import uuid
from typing import AsyncGenerator
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from src.DAO.characterDAO import CharacterDAO
from src.DAO.imageDAO import ImageDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.DAO.userDAO import UserDAO
from src.broker import RabbitMQBroker, rabbitmq_broker
from src.db import async_session_maker
from src.models import User, UserRole
from src.services.adminService import AdminService
from src.services.auth import decode_access_token
from src.services.characterService import CharacterService
from src.services.cvClient import CVClient
from src.services.nlpClient import NLPClient
from src.services.sceneService import SceneService
from src.services.storyService import StoryService
from src.services.userService import UserService


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_userDAO(session: AsyncSession = Depends(get_db_session)) -> UserDAO:
    return UserDAO(session)


def get_user_service(userDAO: UserDAO = Depends(get_userDAO)) -> UserService:
    return UserService(userDAO)


def get_character_dao(session: AsyncSession = Depends(get_db_session)) -> CharacterDAO:
    return CharacterDAO(session)


def get_character_service(characterDAO: CharacterDAO = Depends(get_character_dao)) -> CharacterService:
    return CharacterService(characterDAO)


def get_story_dao(session: AsyncSession = Depends(get_db_session)) -> StoryDAO:
    return StoryDAO(session)


def get_nlp_client() -> NLPClient:
    return NLPClient()


def get_broker() -> RabbitMQBroker:
    return rabbitmq_broker


def get_cv_client() -> CVClient:
    return CVClient()


def get_story_service(
        storyDAO: StoryDAO = Depends(get_story_dao),
        characterDAO: CharacterDAO = Depends(get_character_dao),
        nlp_client: NLPClient = Depends(get_nlp_client),
        broker: RabbitMQBroker = Depends(get_broker)
) -> StoryService:
    return StoryService(storyDAO=storyDAO, characterDAO=characterDAO, nlp_client=nlp_client, broker=broker)


def get_scene_dao(session: AsyncSession = Depends(get_db_session)) -> SceneDAO:
    return SceneDAO(session)


def get_image_dao(session: AsyncSession = Depends(get_db_session)) -> ImageDAO:
    return ImageDAO(session)


def get_scene_service(
        sceneDAO: SceneDAO = Depends(get_scene_dao),
        storyDAO: StoryDAO = Depends(get_story_dao),
        imageDAO: ImageDAO = Depends(get_image_dao),
        cv_client: CVClient = Depends(get_cv_client),
        broker: RabbitMQBroker = Depends(get_broker)
) -> SceneService:
    return SceneService(sceneDAO=sceneDAO, storyDAO=storyDAO, imageDAO=imageDAO, cv_client=cv_client, broker = broker)


security_bearer = HTTPBearer()


async def get_current_user(
        credentials: HTTPAuthorizationCredentials = Depends(security_bearer),
        userDAO: UserDAO = Depends(get_userDAO),
) -> User:
    token = credentials.credentials
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id_str: str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Не существует id")

    user = await userDAO.get_by_id(uuid.UUID(user_id_str))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    return user


async def validate_user_access(
        user_id: uuid.UUID,
        current_user: User = Depends(get_current_user),
        userDAO: UserDAO = Depends(get_userDAO),
) -> User:
    if current_user.id != user_id and current_user.role != UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для выполнения операции",
        )
    target_user = await userDAO.get_by_id(user_id)
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Пользователь не найден",
        )
    return target_user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав: требуется роль администратора",
        )
    return current_user


def get_admin_service(
        user_dao: UserDAO = Depends(get_userDAO),
        story_dao: StoryDAO = Depends(get_story_dao),
        scene_dao: SceneDAO = Depends(get_scene_dao),
        image_dao: ImageDAO = Depends(get_image_dao),
        character_dao: CharacterDAO = Depends(get_character_dao),
        broker: RabbitMQBroker = Depends(get_broker)
) -> AdminService:
    return AdminService(
        user_dao=user_dao,
        story_dao=story_dao,
        scene_dao=scene_dao,
        image_dao=image_dao,
        character_dao=character_dao,
        broker=broker
    )
