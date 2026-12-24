import logging
import os
from typing import Any, List, Optional

import grpc

import nlp_pb2
import nlp_pb2_grpc

logger = logging.getLogger("NLPClient")


class NLPClient:
    def __init__(self, host: Optional[str] = None, port: Optional[int] = None):
        self.host = host or os.getenv("NLP_GRPC_HOST", "localhost")
        self.port = port or int(os.getenv("NLP_GRPC_PORT", "50051"))
        self.target = f"{self.host}:{self.port}"

    async def generate_scenes(
        self,
        story_id: str,
        prompt: str,
        characters: Optional[List[Any]] = None,
    ) -> nlp_pb2.GenerateResponse:
        logger.info("gRPC отправка запроса в NLP сервис (%s) для истории '%s'", self.target, story_id)

        pb_characters = []
        if characters:
            for char in characters:
                pb_characters.append(
                    nlp_pb2.Characters(
                        id=str(getattr(char, "id", "")),
                        name=str(getattr(char, "name", "")),
                        description=str(getattr(char, "description", "")),
                    )
                )

        request = nlp_pb2.GenerateRequest(
            story_id=str(story_id),
            prompt=prompt,
            characters=pb_characters,
        )

        async with grpc.aio.insecure_channel(self.target) as channel:
            stub = nlp_pb2_grpc.NLPStub(channel)
            response: nlp_pb2.GenerateResponse = await stub.Generate_scenes(
                request,
                wait_for_ready=True,
                timeout=300,
            )
            return response
