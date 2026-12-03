import asyncio
import logging

from aio_pika.abc import AbstractIncomingMessage

from src.DAO.imageDAO import ImageDAO
from src.DAO.sceneDAO import SceneDAO
from src.DAO.storyDAO import StoryDAO
from src.broker import (
    CVTaskMessage,
    EVENT_SCENE_FAILED,
    EVENT_SCENE_READY,
    EVENT_STORY_COMPLETED,
    NotificationEventMessage,
    RabbitMQBroker,
)
from src.broker.layout_storage import parse_layout_json
from src.config import settings
from src.db import async_session_maker, engine
from src.models import SceneStatus, StoryStatus
from src.services.cvClient import CVClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("CVWorker")


async def _mark_scene_failed(scene_id) -> None:
    try:
        async with async_session_maker() as session:
            scene_dao = SceneDAO(session)
            await scene_dao.update(id=scene_id, status=SceneStatus.failed)
            await session.commit()
    except Exception as db_err:
        logger.error("Не удалось обновить статус сцены %s на failed: %s", scene_id, db_err)


async def handle_cv_message(
    message: AbstractIncomingMessage,
    broker: RabbitMQBroker,
    cv_client: CVClient,
) -> None:
    async with message.process(requeue=False):
        task: CVTaskMessage | None = None
        try:
            task = CVTaskMessage.model_validate_json(message.body.decode("utf-8"))
            logger.info(
                "Получена задача CV: task_id=%s story_id=%s scene_id=%s (сцена №%d)",
                task.task_id,
                task.story_id,
                task.scene_id,
                task.seq_num,
            )

            cv_response = await cv_client.generate_images(
                [
                    {
                        "scene_id": str(task.scene_id),
                        "prompt": task.prompt,
                        "num_inference_steps": task.num_inference_steps,
                        "guidance_scale": task.guidance_scale,
                        "width": task.width,
                        "height": task.height,
                        "seed": task.shared_seed,
                        "mode": task.mode,
                        "layout_json": task.layout_json,
                        "dry_run": task.dry_run,
                    }
                ],
                story_id=str(task.story_id),
                shared_seed=task.shared_seed,
                mode=task.mode,
                style_anchor=task.style_anchor,
            )
            if not cv_response.scenes:
                raise RuntimeError("CV сервис вернул пустой ответ")

            generated = cv_response.scenes[0]
            image_url = generated.image_url
            generation_time_ms = generated.generation_time_ms

            story_completed = False
            story_title = ""
            async with async_session_maker() as session:
                image_dao = ImageDAO(session)
                scene_dao = SceneDAO(session)
                story_dao = StoryDAO(session)

                await image_dao.create(scene_id=task.scene_id, image_url=image_url)
                await scene_dao.update(id=task.scene_id, status=SceneStatus.ready)

                story = await story_dao.get_story_with_scenes(task.story_id)
                if story and story.scenes and all(s.status == SceneStatus.ready for s in story.scenes):
                    await story_dao.update(id=task.story_id, status=StoryStatus.completed)
                    story_completed = True
                    story_title = story.title

                await session.commit()

            logger.info(
                "Сцена %s (№%d) готова за %d мс: %s",
                task.scene_id,
                task.seq_num,
                generation_time_ms,
                image_url,
            )

            await broker.publish_event(
                NotificationEventMessage(
                    event_type=EVENT_SCENE_READY,
                    user_id=task.user_id,
                    story_id=task.story_id,
                    scene_id=task.scene_id,
                    seq_num=task.seq_num,
                    status=SceneStatus.ready.value,
                    image_url=image_url,
                    generation_time_ms=generation_time_ms,
                    message=f"Изображение для сцены №{task.seq_num} готово ({generation_time_ms} мс).",
                    details={
                        "shared_seed": task.shared_seed,
                        "mode": task.mode,
                        "style_anchor": task.style_anchor,
                        "prompt": task.prompt,
                        "lmd_layout": parse_layout_json(task.layout_json),
                    },
                )
            )

            if story_completed:
                logger.info("История %s («%s») полностью сгенерирована!", task.story_id, story_title)
                await broker.publish_event(
                    NotificationEventMessage(
                        event_type=EVENT_STORY_COMPLETED,
                        user_id=task.user_id,
                        story_id=task.story_id,
                        status=StoryStatus.completed.value,
                        message=f"Все иллюстрации истории «{story_title}» успешно сгенерированы!",
                    )
                )

        except Exception as e:
            logger.error("Ошибка обработки задачи CV: %s", e, exc_info=True)
            if task is not None:
                await _mark_scene_failed(task.scene_id)
                try:
                    await broker.publish_event(
                        NotificationEventMessage(
                            event_type=EVENT_SCENE_FAILED,
                            user_id=task.user_id,
                            story_id=task.story_id,
                            scene_id=task.scene_id,
                            seq_num=task.seq_num,
                            status=SceneStatus.failed.value,
                            message=f"Ошибка генерации кадра для сцены №{task.seq_num}: {e}",
                            notify_admins=True,
                        )
                    )
                except Exception as pub_err:
                    logger.error("Не удалось отправить событие scene.failed: %s", pub_err)


async def run_worker() -> None:
    broker = RabbitMQBroker()
    cv_client = CVClient(host=settings.CV_GRPC_HOST, port=settings.CV_GRPC_PORT)

    try:
        queue = await broker.get_cv_tasks_queue(prefetch_count=1)
        logger.info(
            "CV Worker запущен и слушает очередь '%s' (CV gRPC: %s:%s)...",
            queue.name,
            settings.CV_GRPC_HOST,
            settings.CV_GRPC_PORT,
        )

        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                await handle_cv_message(message, broker, cv_client)
    finally:
        await broker.close()
        await engine.dispose()
        logger.info("CV Worker остановлен.")


if __name__ == "__main__":
    try:
        asyncio.run(run_worker())
    except KeyboardInterrupt:
        logger.info("Получен сигнал остановки (Ctrl+C).")