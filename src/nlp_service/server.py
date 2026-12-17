import logging
import os
import sys
from concurrent import futures
from pathlib import Path

import grpc

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import nlp_pb2
import nlp_pb2_grpc
from src.nlp_service.config import nlp_config
from src.nlp_service.engine import QwenNLPEngine
from src.nlp_service.schemas import CharacterInput, StoryAnalyzeInput

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("NLPServiceServer")


class NLPService(nlp_pb2_grpc.NLPServicer):
    def __init__(self, engine: QwenNLPEngine):
        self.engine = engine

    def Generate_scenes(self, request: nlp_pb2.GenerateRequest, context) -> nlp_pb2.GenerateResponse:
        logger.info(
            "Получен gRPC запрос Generate_scenes: story_id='%s', prompt='%s...'",
            request.story_id,
            request.prompt[:60],
        )
        try:
            style_anchor, characters_dict, scenes = self.engine.generate_scenes(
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

            logger.info(
                "Сформировано %d сцен для истории '%s' (style_anchor='%s')",
                len(scenes),
                request.story_id,
                style_anchor,
            )

            pb_characters = [
                nlp_pb2.Characters(name=k, description=v, id="")
                for k, v in characters_dict.items()
            ]
            pb_scenes = [
                nlp_pb2.SceneItem(
                    seq_num=sc.seq_num,
                    chunk_text=sc.chunk_text,
                    prompt=sc.prompt,
                    layout_json=sc.layout_json,
                )
                for sc in scenes
            ]
            return nlp_pb2.GenerateResponse(
                story_id=request.story_id,
                style_anchor=style_anchor,
                extracted_characters=pb_characters,
                scenes=pb_scenes,
            )

        except Exception as e:
            logger.error("Ошибка при обработке Generate_scenes: %s", e, exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Ошибка NLP генератора: {e}")


def serve():
    engine = QwenNLPEngine()
    engine.load()

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    nlp_pb2_grpc.add_NLPServicer_to_server(NLPService(engine), server)

    port = os.getenv("NLP_GRPC_PORT", str(nlp_config.grpc_port))
    server.add_insecure_port(f"{nlp_config.grpc_host}:{port}")
    server.start()
    logger.info("NLP gRPC Сервер запущен на порту %s", port)
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
