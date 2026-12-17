from pathlib import Path
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import logging
from src.broker import rabbitmq_broker
from src.api.adminAPI import router as admin_router
from src.api.characterAPI import router as character_router
from src.api.sceneAPI import router as scene_router
from src.api.storyAPI import router as story_router
from src.api.userAPI import router as user_router
from src.api.userAPI import secured_router as user_secured_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("APIApp")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await rabbitmq_broker.connect()
    except Exception as e:
        logger.warning(f"Не удалось подключиться к RabbitMQ при старте API: {e}")
    yield
    await rabbitmq_broker.close()

app = FastAPI(
    title="Stories API",
    description="REST API для сервиса историй и персонажей",
    version="1.0.0",
    lifespan=lifespan,
)

media_dir = Path("shared_storage/images")
media_dir.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(media_dir)), name="media")

app.include_router(user_router)
app.include_router(user_secured_router)
app.include_router(character_router)
app.include_router(story_router)
app.include_router(scene_router)
app.include_router(admin_router)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)
