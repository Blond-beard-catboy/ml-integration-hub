import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ml_integration_hub.db.session import get_session
from ml_integration_hub.schemas.model import ModelCreate, ModelList, ModelRead
from ml_integration_hub.services.model_registry import (
    DuplicateModelError,
    ModelRegistryService,
)

router = APIRouter(prefix="/models", tags=["models"])


@router.post(
    "",
    response_model=ModelRead,
    status_code=status.HTTP_201_CREATED,
    summary="Зарегистрировать ML/CV-модель",
)
async def register_model(
    payload: ModelCreate,
    session: AsyncSession = Depends(get_session),
) -> ModelRead:
    service = ModelRegistryService(session)
    try:
        model = await service.register(payload)
    except DuplicateModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Модель с таким именем и версией уже зарегистрирована",
        ) from exc
    return ModelRead.model_validate(model)


@router.get(
    "",
    response_model=ModelList,
    summary="Получить список зарегистрированных моделей",
)
async def list_models(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> ModelList:
    items, total = await ModelRegistryService(session).list(limit=limit, offset=offset)
    return ModelList(
        items=[ModelRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{model_id}",
    response_model=ModelRead,
    summary="Получить сведения о модели",
)
async def get_model(
    model_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> ModelRead:
    model = await ModelRegistryService(session).get(model_id)
    if model is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Модель не найдена",
        )
    return ModelRead.model_validate(model)
