import logging
import os
import sys
from concurrent import futures
from pathlib import Path

import grpc

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import cv_pb2
import cv_pb2_grpc
from src.cv_service.config import cv_config
from src.cv_service.engine import DiffusionEngine
from src.cv_service.schemas import GenerateBatchInput, GenerateImageInput

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("CVServiceServer")


class CVService(cv_pb2_grpc.CVServicer):
    def __init__(self, engine: DiffusionEngine):
        self.engine = engine

    def Generate(self, request: cv_pb2.GenerateRequest, context) -> cv_pb2.GenerateResponse | None:
        mode = request.mode or "consistent"
        shared_seed = request.shared_seed or cv_config.default_seed
        logger.info(
            "Получен gRPC запрос Generate: story_id='%s', сцен=%d, mode='%s', shared_seed=%d",
            request.story_id,
            len(request.scenes),
            mode,
            shared_seed,
        )

        try:
            batch_items = []
            for sc in request.scenes:
                batch_items.append(
                    GenerateImageInput(
                        scene_id=str(sc.scene_id),
                        prompt=sc.prompt,
                        num_inference_steps=sc.num_inference_steps or cv_config.num_inference_steps,
                        guidance_scale=sc.guidance_scale if sc.guidance_scale > 0 else cv_config.guidance_scale,
                        width=sc.width or cv_config.width,
                        height=sc.height or cv_config.height,
                        seed=sc.seed or shared_seed,
                        mode=sc.mode or mode,
                        layout_json=sc.layout_json,
                        dry_run=sc.dry_run,
                    )
                )

            batch_result = self.engine.generate_batch(
                GenerateBatchInput(
                    story_id=request.story_id,
                    shared_seed=shared_seed,
                    mode=mode,
                    style_anchor=request.style_anchor,
                    scenes=batch_items,
                )
            )

            pb_responses = [
                cv_pb2.SceneImageResponse(
                    scene_id=res.scene_id,
                    image_url=res.image_url,
                    file_path=res.file_path,
                    generation_time_ms=res.generation_time_ms,
                )
                for res in batch_result.scenes
            ]

            logger.info(
                "Генерация завершена: создано %d изображений за %d мс",
                len(pb_responses),
                batch_result.total_time_ms,
            )
            return cv_pb2.GenerateResponse(
                story_id=request.story_id,
                scenes=pb_responses,
                total_time_ms=batch_result.total_time_ms,
            )

        except Exception as e:
            logger.error("Ошибка при обработке Generate: %s", e, exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Ошибка CV генератора: {e}")


def serve():
    engine = DiffusionEngine()
    engine.load()

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    cv_pb2_grpc.add_CVServicer_to_server(CVService(engine), server)

    port = os.getenv("CV_GRPC_PORT", str(cv_config.grpc_port))
    server.add_insecure_port(f"{cv_config.grpc_host}:{port}")
    server.start()
    logger.info("CV gRPC Сервер запущен на порту %s", port)
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
