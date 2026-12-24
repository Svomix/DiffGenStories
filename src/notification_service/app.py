from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect, status
import uvicorn

from src.config import settings
from src.notification_service.consumer import NotificationConsumer
from src.notification_service.manager import ConnectionManager
from src.services.auth import decode_access_token

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("NotificationService")

manager = ConnectionManager()
consumer = NotificationConsumer(manager=manager)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await consumer.start()
    yield
    await consumer.stop()


app = FastAPI(
    title="DiffGenStories Notification Service",
    description="Сервис real-time уведомлений на базе RabbitMQ и WebSocket",
    version="1.0.0",
    lifespan=lifespan,
)


def _extract_token(websocket: WebSocket, query_token: str | None) -> str | None:
    if query_token:
        return query_token
    auth_header = websocket.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip()
    return None


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "rabbitmq_connected": consumer.is_connected,
        "websocket": manager.get_stats(),
    }


@app.websocket("/ws/notifications")
async def notifications_ws(
    websocket: WebSocket,
    token: str | None = Query(default=None, description="JWT токен доступа"),
):
    raw_token = _extract_token(websocket, token)
    if not raw_token:
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Отсутствует JWT токен",
        )
        return

    payload = decode_access_token(raw_token)
    if not payload or not payload.get("sub"):
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Невалидный или просроченный JWT токен",
        )
        return

    user_id = str(payload["sub"])
    role = str(payload.get("role", "author"))

    await manager.connect(websocket, user_id=user_id, role=role)
    try:
        await websocket.send_json(
            {
                "event_type": "connection.established",
                "user_id": user_id,
                "role": role,
                "message": "Подключение к сервису уведомлений установлено.",
            }
        )

        while True:
            incoming = await websocket.receive_text()
            if incoming.strip().lower() == "ping":
                await websocket.send_json({"event_type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket, user_id=user_id, role=role)


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=settings.NOTIFICATION_HOST,
        port=settings.NOTIFICATION_PORT,
        reload=False,
    )
