from fastapi import APIRouter

from ml_integration_hub.api.v1.endpoints import models, tasks

api_router = APIRouter()
api_router.include_router(models.router)
api_router.include_router(tasks.router)
