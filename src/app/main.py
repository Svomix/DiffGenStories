from pathlib import Path
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.api.adminAPI import router as admin_router
from src.api.characterAPI import router as character_router
from src.api.sceneAPI import router as scene_router
from src.api.storyAPI import router as story_router
from src.api.userAPI import router as user_router
from src.api.userAPI import secured_router as user_secured_router

app = FastAPI(
    title="Stories API",
    description="REST API для сервиса историй и персонажей",
    version="1.0.0",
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
