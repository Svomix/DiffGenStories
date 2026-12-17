import asyncio
import logging

from aio_pika.abc import AbstractIncomingMessage

from src.broker import NotificationEventMessage, RabbitMQBroker
from src.notification_service.manager import ConnectionManager

logger = logging.getLogger("NotificationConsumer")


class NotificationConsumer:
    def __init__(self, manager: ConnectionManager, broker: RabbitMQBroker | None = None):
        self.manager = manager
        self.broker = broker or RabbitMQBroker()
        self._task: asyncio.Task | None = None

    @property
    def is_connected(self) -> bool:
        return self.broker.is_connected

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._consume_loop(), name="notification-rmq-consumer")
        logger.info("Фоновый RabbitMQ consumer запущен.")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self.broker.close()
        logger.info("Фоновый RabbitMQ consumer остановлен.")

    async def _handle_message(self, message: AbstractIncomingMessage) -> None:
        async with message.process(requeue=False):
            try:
                event = NotificationEventMessage.model_validate_json(
                    message.body.decode("utf-8")
                )
            except Exception as e:
                logger.error("Некорректный формат события из RabbitMQ: %s", e)
                return

            payload = event.model_dump(mode="json")
            logger.info(
                "Получено событие из RabbitMQ: type=%s user_id=%s story_id=%s scene_id=%s",
                event.event_type,
                event.user_id,
                event.story_id,
                event.scene_id,
            )

            delivered_user = 0
            user_id_str = str(event.user_id) if event.user_id else None
            if user_id_str:
                delivered_user = await self.manager.send_to_user(user_id_str, payload)

            delivered_admins = 0
            if event.notify_admins:
                delivered_admins = await self.manager.broadcast_to_admins(
                    payload,
                    exclude_user_id=user_id_str,
                )

            total_delivered = delivered_user + delivered_admins
            if total_delivered > 0:
                logger.info(
                    "Уведомление '%s' доставлено по WebSocket (соединений: %d).",
                    event.event_type,
                    total_delivered,
                )
            else:
                logger.info(
                    "Уведомление '%s' не доставлено: получатель (user_id=%s) сейчас офлайн.",
                    event.event_type,
                    user_id_str,
                )

    async def _consume_loop(self) -> None:
        while True:
            try:
                queue = await self.broker.get_notification_events_queue(prefetch_count=10)
                logger.info("Подписка на очередь '%s' активна, ожидание событий...", queue.name)

                async with queue.iterator() as queue_iter:
                    async for message in queue_iter:
                        await self._handle_message(message)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(
                    "Потеряно соединение с RabbitMQ в NotificationConsumer: %s. Повтор через 3 сек...",
                    e,
                )
                await self.broker.close()
                await asyncio.sleep(3)
