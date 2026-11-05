import logging
import os
import sys
from concurrent import futures
from pathlib import Path

import grpc

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent.parent
for p in (str(ROOT_DIR), str(BASE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import cv_pb2
import cv_pb2_grpc

try:
    from src.cv_service.config import cv_config
    from src.cv_service.engine import DiffusionEngine
    from src.cv_service.schemas import GenerateBatchInput, GenerateImageInput
except ImportError:
    from config import cv_config
    from engine import DiffusionEngine
    from schemas import GenerateBatchInput, GenerateImageInput

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("CVServiceServer")


class CVService(cv_pb2_grpc.CVServicer):
    def __init__(self, engine: DiffusionEngine):
        self.engine = engine

    def Generate(self, request: cv_pb2.GenerateRequest, context) -> cv_pb2.GenerateResponse | None:
        logger.info(f"Получен пакетный gRPC запрос Generate на {len(request.scenes)} сцен(ы)")

        try:
            batch_items = []
            for sc in request.scenes:
                batch_items.append(
                    GenerateImageInput(
                        scene_id=str(sc.scene_id),
                        prompt=sc.prompt,
                        num_inference_steps=sc.num_inference_steps or 1,
                        guidance_scale=sc.guidance_scale or 0.0,
                        width=sc.width or 512,
                        height=sc.height or 512,
                    )
                )

            batch_result = self.engine.generate_batch(GenerateBatchInput(scenes=batch_items))

            pb_responses = [
                cv_pb2.SceneImageResponse(
                    scene_id=res.scene_id,
                    image_url=res.image_url,
                    file_path=res.file_path,
                    generation_time_ms=res.generation_time_ms,
                )
                for res in batch_result.scenes
            ]

            logger.info(f"Пакетная генерация завершена: создано {len(pb_responses)} изображений")
            return cv_pb2.GenerateResponse(scenes=pb_responses)

        except Exception as e:
            logger.error(f"Ошибка при обработке Generate: {e}", exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Ошибка CV генератора: {e}")


def serve():
    engine = DiffusionEngine()
    engine.load()

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    cv_pb2_grpc.add_CVServicer_to_server(CVService(engine), server)

    port = os.getenv("CV_GRPC_PORT", "50052")
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    logger.info(f"CV gRPC Сервер запущен на порту {port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
