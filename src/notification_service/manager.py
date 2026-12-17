import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger("ConnectionManager")


class ConnectionManager:
    def __init__(self) -> None:
        self._user_connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._admin_connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, websocket: WebSocket, user_id: str, role: str) -> None:
        await websocket.accept()
        self._user_connections[user_id].add(websocket)
        if role == "admin":
            self._admin_connections[user_id].add(websocket)
        logger.info(
            "WebSocket подключен: user_id=%s role=%s (всего активных соединений: %d)",
            user_id,
            role,
            self.total_connections,
        )

    def disconnect(self, websocket: WebSocket, user_id: str, role: str) -> None:
        if user_id in self._user_connections:
            self._user_connections[user_id].discard(websocket)
            if not self._user_connections[user_id]:
                del self._user_connections[user_id]

        if role == "admin" and user_id in self._admin_connections:
            self._admin_connections[user_id].discard(websocket)
            if not self._admin_connections[user_id]:
                del self._admin_connections[user_id]

        logger.info(
            "WebSocket отключен: user_id=%s (всего активных соединений: %d)",
            user_id,
            self.total_connections,
        )

    @property
    def total_connections(self) -> int:
        return sum(len(sockets) for sockets in self._user_connections.values())

    def get_stats(self) -> dict[str, int]:
        return {
            "connected_users": len(self._user_connections),
            "connected_admins": len(self._admin_connections),
            "total_connections": self.total_connections,
        }

    async def _send_to_sockets(
        self,
        sockets: set[WebSocket],
        payload: dict[str, Any],
        user_id: str,
        role: str,
    ) -> int:
        delivered = 0
        dead_sockets: list[WebSocket] = []

        for ws in list(sockets):
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception as e:
                logger.warning("Ошибка отправки в WebSocket (user_id=%s): %s", user_id, e)
                dead_sockets.append(ws)

        for ws in dead_sockets:
            self.disconnect(ws, user_id, role)

        return delivered

    async def send_to_user(self, user_id: str, payload: dict[str, Any]) -> int:
        sockets = self._user_connections.get(user_id)
        if not sockets:
            return 0
        role = "admin" if user_id in self._admin_connections else "author"
        return await self._send_to_sockets(sockets, payload, user_id, role)

    async def broadcast_to_admins(
        self,
        payload: dict[str, Any],
        exclude_user_id: str | None = None,
    ) -> int:
        delivered = 0
        for admin_id, sockets in list(self._admin_connections.items()):
            if exclude_user_id and admin_id == exclude_user_id:
                continue
            delivered += await self._send_to_sockets(sockets, payload, admin_id, "admin")
        return delivered
