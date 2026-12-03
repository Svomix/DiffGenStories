import asyncio
import logging
from typing import Any

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from aio_pika.abc import (
    AbstractChannel,
    AbstractExchange,
    AbstractQueue,
    AbstractRobustConnection,
)

from src.broker.constants import (
    CV_GENERATE_ROUTING_KEY,
    CV_TASKS_QUEUE,
    EVENTS_EXCHANGE,
    MANAGED_QUEUES,
    NOTIFICATION_BINDING_KEY,
    NOTIFICATION_EVENTS_QUEUE,
    TASKS_EXCHANGE,
)
from src.broker.DTO import CVTaskMessage, NotificationEventMessage
from src.config import settings

logger = logging.getLogger("RabbitMQBroker")


class RabbitMQBroker:
    def __init__(self, url: str | None = None):
        self.url = url or settings.RABBITMQ_URL
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractChannel | None = None
        self._tasks_exchange: AbstractExchange | None = None
        self._events_exchange: AbstractExchange | None = None
        self._cv_queue: AbstractQueue | None = None
        self._notification_queue: AbstractQueue | None = None
        self._lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        return (
            self._connection is not None
            and not self._connection.is_closed
            and self._channel is not None
            and not self._channel.is_closed
        )

    async def connect(self, prefetch_count: int | None = None) -> None:
        async with self._lock:
            if self.is_connected:
                return

            logger.info(
                "Подключение к RabbitMQ (%s:%s)...",
                settings.RABBITMQ_HOST,
                settings.RABBITMQ_PORT,
            )
            self._connection = await aio_pika.connect_robust(self.url)
            self._channel = await self._connection.channel()

            if prefetch_count is not None:
                await self._channel.set_qos(prefetch_count=prefetch_count)

            await self._setup_topology()
            logger.info("Подключение к RabbitMQ установлено, топология объявлена.")

    async def _setup_topology(self) -> None:
        assert self._channel is not None

        self._tasks_exchange = await self._channel.declare_exchange(
            TASKS_EXCHANGE,
            ExchangeType.DIRECT,
            durable=True,
        )
        self._events_exchange = await self._channel.declare_exchange(
            EVENTS_EXCHANGE,
            ExchangeType.TOPIC,
            durable=True,
        )

        self._cv_queue = await self._channel.declare_queue(
            CV_TASKS_QUEUE,
            durable=True,
        )
        await self._cv_queue.bind(self._tasks_exchange, routing_key=CV_GENERATE_ROUTING_KEY)

        self._notification_queue = await self._channel.declare_queue(
            NOTIFICATION_EVENTS_QUEUE,
            durable=True,
        )
        await self._notification_queue.bind(
            self._events_exchange,
            routing_key=NOTIFICATION_BINDING_KEY,
        )

    async def ensure_connected(self, prefetch_count: int | None = None) -> None:
        if not self.is_connected:
            await self.connect(prefetch_count=prefetch_count)

    async def close(self) -> None:
        async with self._lock:
            if self._channel and not self._channel.is_closed:
                await self._channel.close()
            if self._connection and not self._connection.is_closed:
                await self._connection.close()
            self._channel = None
            self._connection = None
            self._tasks_exchange = None
            self._events_exchange = None
            self._cv_queue = None
            self._notification_queue = None
            logger.info("Соединение с RabbitMQ закрыто.")

    async def get_cv_tasks_queue(self, prefetch_count: int = 1) -> AbstractQueue:
        await self.ensure_connected(prefetch_count=prefetch_count)
        assert self._cv_queue is not None
        return self._cv_queue

    async def get_notification_events_queue(self, prefetch_count: int = 10) -> AbstractQueue:
        await self.ensure_connected(prefetch_count=prefetch_count)
        assert self._notification_queue is not None
        return self._notification_queue

    async def publish_cv_task(self, task: CVTaskMessage) -> None:
        await self.ensure_connected()
        assert self._tasks_exchange is not None

        payload = task.model_dump_json().encode("utf-8")
        message = Message(
            body=payload,
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
            message_id=str(task.task_id),
        )
        await self._tasks_exchange.publish(message, routing_key=CV_GENERATE_ROUTING_KEY)
        logger.info(
            "Задача CV опубликована [%s -> %s]: task_id=%s scene_id=%s",
            TASKS_EXCHANGE,
            CV_GENERATE_ROUTING_KEY,
            task.task_id,
            task.scene_id,
        )

    async def publish_event(self, event: NotificationEventMessage) -> None:
        await self.ensure_connected()
        assert self._events_exchange is not None

        payload = event.model_dump_json().encode("utf-8")
        message = Message(
            body=payload,
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
            message_id=str(event.event_id),
        )
        await self._events_exchange.publish(message, routing_key=event.event_type)
        logger.info(
            "Событие опубликовано [%s -> %s]: event_id=%s user_id=%s",
            EVENTS_EXCHANGE,
            event.event_type,
            event.event_id,
            event.user_id,
        )

    async def get_queues_stats(self) -> list[dict[str, Any]]:
        await self.ensure_connected()
        assert self._connection is not None

        stats: list[dict[str, Any]] = []
        async with self._connection.channel() as ch:
            for queue_name in MANAGED_QUEUES:
                q = await ch.declare_queue(queue_name, passive=True)
                stats.append(
                    {
                        "name": queue_name,
                        "messages": q.declaration_result.message_count or 0,
                        "consumers": q.declaration_result.consumer_count or 0,
                    }
                )
        return stats

    async def purge_queue(self, queue_name: str) -> int:
        if queue_name not in MANAGED_QUEUES:
            raise ValueError(
                f"Неизвестная очередь '{queue_name}'. Допустимые: {', '.join(MANAGED_QUEUES)}"
            )

        await self.ensure_connected()
        assert self._connection is not None

        async with self._connection.channel() as ch:
            q = await ch.declare_queue(queue_name, passive=True)
            res = await q.purge()
            purged = res.message_count or 0
            logger.warning("Очередь '%s' очищена: удалено %d сообщений", queue_name, purged)
            return purged


rabbitmq_broker = RabbitMQBroker()