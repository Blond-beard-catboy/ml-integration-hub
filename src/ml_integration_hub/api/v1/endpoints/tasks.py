import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ml_integration_hub.db.session import get_session
from ml_integration_hub.models.inference_task import TaskStatus
from ml_integration_hub.schemas.task import TaskCreate, TaskList, TaskRead
from ml_integration_hub.services.task_manager import (
    IdempotencyConflictError,
    ModelInactiveError,
    ModelNotFoundError,
    TaskManager,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post(
    "",
    response_model=TaskRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Поставить ML/CV-задачу в очередь",
)
async def create_task(
    payload: TaskCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_session),
) -> TaskRead:
    if idempotency_key is not None and (
        not 1 <= len(idempotency_key) <= 128
        or not all(char.isalnum() or char in "._:-" for char in idempotency_key)
    ):
        raise HTTPException(status_code=422, detail="Invalid Idempotency-Key header")
    try:
        task, created = await TaskManager(session).submit(payload, idempotency_key)
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Модель не найдена") from exc
    except ModelInactiveError as exc:
        raise HTTPException(status_code=409, detail="Модель отключена") from exc
    except IdempotencyConflictError as exc:
        raise HTTPException(
            status_code=409, detail="Idempotency-Key уже использован для другого запроса"
        ) from exc
    response.status_code = status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK
    return TaskRead.model_validate(task)


@router.get("", response_model=TaskList, summary="Получить список задач")
async def list_tasks(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    session: AsyncSession = Depends(get_session),
) -> TaskList:
    items, total = await TaskManager(session).list(limit, offset, task_status)
    return TaskList(
        items=[TaskRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{task_id}", response_model=TaskRead, summary="Получить статус и результат задачи")
async def get_task(
    task_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> TaskRead:
    task = await TaskManager(session).get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return TaskRead.model_validate(task)
