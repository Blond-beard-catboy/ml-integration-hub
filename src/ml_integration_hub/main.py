from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ml_integration_hub.api.v1.endpoints import health
from ml_integration_hub.api.v1.router import api_router
from ml_integration_hub.core.config import Settings, get_settings
from ml_integration_hub.core.logging import configure_logging
from ml_integration_hub.observability.metrics import instrument_app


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
        yield
        if engine is not None:
            await engine.dispose()

    app = FastAPI(
        title=app_settings.app_name,
        version="0.1.0",
        description=(
            "Единый API для регистрации ML/CV-моделей и последующей асинхронной обработки задач."
        ),
        lifespan=lifespan,
    )
    app.state.session_factory = session_factory
    app.include_router(health.router)
    app.include_router(api_router, prefix=app_settings.api_v1_prefix)
    instrument_app(app)
    return app


app = create_app()
