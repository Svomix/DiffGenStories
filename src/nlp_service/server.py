import logging
import os
from concurrent import futures
import grpc
import nlp_pb2
import nlp_pb2_grpc
from src.nlp_service.engine import QwenNLPEngine
from src.nlp_service.schemas import CharacterInput, StoryAnalyzeInput

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("NLPServiceServer")


class NLPService(nlp_pb2_grpc.NLPServicer):
    def __init__(self, engine: QwenNLPEngine):
        self.engine = engine

    def Generate_scenes(self, request: nlp_pb2.GenerateRequest, context) -> nlp_pb2.GenerateResponse:
        logger.info(
            f"Получен gRPC запрос Generate_scenes: story_id='{request.story_id}', prompt='{request.prompt[:50]}...'"
        )
        try:
            scenes = self.engine.generate_scenes(
                StoryAnalyzeInput(
                    story_id=request.story_id,
                    text=request.prompt,
                    characters=[
                        CharacterInput(name=char.name, description=char.description, id=char.id)
                        for char in request.characters
                    ],
                )
            )
            if not scenes:
                context.abort(grpc.StatusCode.INTERNAL, "Qwen не сгенерировал сцены для истории")

            logger.info(f"Сформировано {len(scenes)} сцен для истории '{request.story_id}'")

            pb_scenes = [
                nlp_pb2.SceneItem(
                    seq_num=sc.seq_num,
                    chunk_text=sc.chunk_text,
                    prompt=sc.prompt,
                )
                for sc in scenes
            ]
            return nlp_pb2.GenerateResponse(scenes=pb_scenes)

        except Exception as e:
            logger.error(f"Ошибка при обработке Generate_scenes: {e}", exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Ошибка NLP генератора: {e}")


def serve():
    engine = QwenNLPEngine()
    engine.load()

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    nlp_pb2_grpc.add_NLPServicer_to_server(NLPService(engine), server)

    port = os.getenv("NLP_GRPC_PORT", "50051")
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    logger.info(f"NLP gRPC Сервер запущен на порту {port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
