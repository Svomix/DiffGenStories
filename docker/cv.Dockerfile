FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    CV_MODEL_PATH=/models/sd_xl_base_1.0.safetensors \
    CV_OUTPUT_DIR=/shared_storage/images \
    CV_URL_PREFIX=/media/ \
    CV_DEVICE=cuda \
    CV_GRPC_PORT=50052

WORKDIR /app

# Копируем зависимости и устанавливаем их
COPY requirements/requirements-cv.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --default-timeout=1000 -r requirements-cv.txt

# Копируем исходный код сервиса и сгенерированные proto-файлы
COPY src/ /app/src/
COPY cv_pb2.py cv_pb2.pyi cv_pb2_grpc.py /app/

RUN mkdir -p /shared_storage/images

EXPOSE 50052

CMD ["python", "src/cv_service/server.py"]
