import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ml_integration_hub.api.v1.endpoints import health
from ml_integration_hub.api.v1.router import api_router
from ml_integration_hub.core.config import Settings, get_settings
from ml_integration_hub.core.logging import bind_log_context, configure_logging
from ml_integration_hub.observability.metrics import instrument_app

logger = logging.getLogger(__name__)
CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def create_app(
    settings: Settings | None = None,
    session_factory: async_sessionmaker | None = None,
) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)

    engine = None
    if session_factory is None:
        engine = create_async_engine(
            app_settings.database_url,
            echo=app_settings.sql_echo,
            pool_pre_ping=True,
        )
        session_factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app_settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        yield
        if engine is not None:
            await engine.dispose()

    app = FastAPI(
        title=app_settings.app_name,
        version="0.2.0",
        description=(
            "Единый API для регистрации ML/CV-моделей, загрузки изображений "
            "и асинхронной обработки задач."
        ),
        lifespan=lifespan,
    )
    app.state.session_factory = session_factory
    app.state.settings = app_settings

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        candidate = request.headers.get("X-Correlation-ID", "")
        correlation_id = (
            candidate if CORRELATION_ID_PATTERN.fullmatch(candidate) else str(uuid.uuid4())
        )
        started = time.perf_counter()
        with bind_log_context(correlation_id=correlation_id):
            try:
                response = await call_next(request)
            except Exception:
                logger.exception(
                    "http_request_failed",
                    extra={"method": request.method, "path": request.url.path},
                )
                raise
            response.headers["X-Correlation-ID"] = correlation_id
            logger.info(
                "http_request_completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            return response

    app.include_router(health.router)
    app.include_router(api_router, prefix=app_settings.api_v1_prefix)
    instrument_app(app)
    return app


app = create_app()
