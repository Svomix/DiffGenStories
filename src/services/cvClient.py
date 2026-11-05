import logging
import os
from typing import Any, Dict, List, Optional

import grpc

import cv_pb2
import cv_pb2_grpc

logger = logging.getLogger("CVClient")


class CVClient:
    def __init__(self, host: Optional[str] = None, port: Optional[int] = None):
        self.host = host or os.getenv("CV_GRPC_HOST", "localhost")
        self.port = port or int(os.getenv("CV_GRPC_PORT", "50052"))
        self.target = f"{self.host}:{self.port}"

    async def generate_images(
            self,
            scenes: List[Dict[str, Any]],
    ) -> cv_pb2.GenerateResponse:
        logger.info(f"gRPC отправка батча из {len(scenes)} сцен в CV сервис ({self.target})")

        pb_items = []
        for sc in scenes:
            pb_items.append(
                cv_pb2.SceneImageRequest(
                    scene_id=str(sc.get("scene_id", "")),
                    prompt=str(sc.get("prompt", "")),
                    num_inference_steps=int(sc.get("num_inference_steps", 1)),
                    guidance_scale=float(sc.get("guidance_scale", 0.0)),
                    width=int(sc.get("width", 512)),
                    height=int(sc.get("height", 512)),
                )
            )

        request = cv_pb2.GenerateRequest(scenes=pb_items)

        async with grpc.aio.insecure_channel(self.target) as channel:
            stub = cv_pb2_grpc.CVStub(channel)
            response: cv_pb2.GenerateResponse = await stub.Generate(request)
            return response
