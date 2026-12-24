FROM python:3.14-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/app \
    TORCH_HOME=/home/app/.cache/torch

WORKDIR /app

RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --home-dir /home/app --create-home app

COPY pyproject.toml README.md ./
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./

RUN pip install --no-cache-dir .

RUN mkdir -p /app/data/uploads /home/app/.cache/torch && chown -R app:app /app/data /home/app

USER app

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn ml_integration_hub.main:app --host 0.0.0.0 --port 8000"]


FROM base AS cv-worker

USER root

RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    --extra-index-url https://pypi.org/simple \
    torch==2.10.0 torchvision==0.25.0

RUN TORCH_HOME=/home/app/.cache/torch python -c "from torchvision.models.detection import SSDLite320_MobileNet_V3_Large_Weights; import torch; weights = SSDLite320_MobileNet_V3_Large_Weights.DEFAULT; torch.hub.load_state_dict_from_url(weights.url, model_dir='/home/app/.cache/torch/hub/checkpoints', progress=True)" \
    && chown -R app:app /home/app/.cache

ENV OMP_NUM_THREADS=1 MKL_NUM_THREADS=1

USER app

CMD ["celery", "-A", "ml_integration_hub.workers.celery_app:celery_app", "worker", "--loglevel=INFO", "--concurrency=1"]
