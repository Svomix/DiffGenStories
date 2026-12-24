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
        story_id: str = "",
        shared_seed: int = 2026,
        mode: str = "consistent",
        style_anchor: str = "",
    ) -> cv_pb2.GenerateResponse:
        logger.info(
            "gRPC отправка батча из %d сцен в CV сервис (%s) [mode=%s, seed=%d]",
            len(scenes),
            self.target,
            mode,
            shared_seed,
        )

        pb_items = []
        for sc in scenes:
            pb_items.append(
                cv_pb2.SceneImageRequest(
                    scene_id=str(sc.get("scene_id", "")),
                    prompt=str(sc.get("prompt", "")),
                    num_inference_steps=int(sc.get("num_inference_steps", 20)),
                    guidance_scale=float(sc.get("guidance_scale", 7.5)),
                    width=int(sc.get("width", 1024)),
                    height=int(sc.get("height", 1024)),
                    seed=int(sc.get("seed", shared_seed)),
                    mode=str(sc.get("mode", mode)),
                    layout_json=str(sc.get("layout_json", "")),
                    dry_run=bool(sc.get("dry_run", False)),
                )
            )

        request = cv_pb2.GenerateRequest(
            story_id=str(story_id),
            shared_seed=int(shared_seed),
            mode=str(mode),
            style_anchor=str(style_anchor),
            scenes=pb_items,
        )

        async with grpc.aio.insecure_channel(self.target) as channel:
            stub = cv_pb2_grpc.CVStub(channel)
            response: cv_pb2.GenerateResponse = await stub.Generate(
                request,
                wait_for_ready=True,
                timeout=600,
            )
            return response
