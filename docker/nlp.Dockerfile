FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    QWEN_MODEL_PATH=/models/qwen2.5-3b \
    NLP_DEVICE=cuda \
    NLP_GRPC_PORT=50051

WORKDIR /app

# Копируем зависимости и устанавливаем их
COPY requirements/requirements-nlp.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --default-timeout=1000 -r requirements-nlp.txt

# Копируем исходный код сервиса и сгенерированные proto-файлы
COPY src/ /app/src/
COPY nlp_pb2.py nlp_pb2.pyi nlp_pb2_grpc.py /app/

EXPOSE 50051

CMD ["python", "src/nlp_service/server.py"]
