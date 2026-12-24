import logging
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ml_integration_hub.core.logging import current_correlation_id
from ml_integration_hub.db.session import get_session
from ml_integration_hub.integrations.image_storage import ImageStorage, ImageValidationError
from ml_integration_hub.models.inference_task import TaskStatus
from ml_integration_hub.schemas.task import TaskCreate, TaskList, TaskRead
from ml_integration_hub.services.model_registry import ModelRegistryService
from ml_integration_hub.services.task_manager import (
    IdempotencyConflictError,
    ModelInactiveError,
    ModelNotFoundError,
    TaskManager,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/tasks", tags=["tasks"])


def validate_idempotency_key(value: str | None) -> None:
    if value is not None and (
        not 1 <= len(value) <= 128 or not all(char.isalnum() or char in "._:-" for char in value)
    ):
        raise HTTPException(status_code=422, detail="Invalid Idempotency-Key header")


def translate_task_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, ModelNotFoundError):
        return HTTPException(status_code=404, detail="Модель не найдена")
    if isinstance(exc, ModelInactiveError):
        return HTTPException(status_code=409, detail="Модель отключена")
    if isinstance(exc, IdempotencyConflictError):
        return HTTPException(
            status_code=409, detail="Idempotency-Key уже использован для другого запроса"
        )
    return HTTPException(status_code=500, detail="Не удалось создать задачу")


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
    validate_idempotency_key(idempotency_key)
    try:
        task, created = await TaskManager(session).submit(
            payload, idempotency_key, current_correlation_id()
        )
    except (ModelNotFoundError, ModelInactiveError, IdempotencyConflictError) as exc:
        raise translate_task_errors(exc) from exc
    if created:
        logger.info(
            "inference_task_accepted",
            extra={"task_id": str(task.id), "event": "task_accepted"},
        )
    response.status_code = status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK
    return TaskRead.model_validate(task)


@router.post(
    "/image",
    response_model=TaskRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Загрузить изображение и поставить SSDLite inference в очередь",
)
async def create_image_task(
    request: Request,
    response: Response,
    model_key: str = Form(
        ...,
        min_length=2,
        max_length=63,
        pattern=r"^[a-z0-9][a-z0-9._-]*$",
    ),
    image: UploadFile = File(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_session),
) -> TaskRead:
    validate_idempotency_key(idempotency_key)
    model = await ModelRegistryService(session).get_by_key(model_key)
    if model is None:
        raise HTTPException(status_code=404, detail="Модель с таким ключом не найдена")
    if not model.is_active:
        raise HTTPException(status_code=409, detail="Модель отключена")
    if model.adapter_type != "ssdlite":
        raise HTTPException(status_code=422, detail="Для загрузки изображений нужна модель ssdlite")

    settings = request.app.state.settings
    content = await image.read(settings.max_image_upload_bytes + 1)
    if len(content) > settings.max_image_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Размер изображения превышает {settings.max_image_upload_bytes} байт",
        )
    storage = ImageStorage(settings.uploads_dir)
    try:
        image_format, media_type, width, height = storage.inspect(
            content, settings.max_image_pixels
        )
    except ImageValidationError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    if image.content_type not in (None, "application/octet-stream", media_type):
        raise HTTPException(
            status_code=415, detail="Content-Type не соответствует формату изображения"
        )

    storage_key = await storage.save(content, image_format)
    payload = TaskCreate(
        model_id=model.id,
        input_data={
            "image": {
                "storage_key": storage_key,
                "sha256": storage.sha256(content),
                "media_type": media_type,
                "width": width,
                "height": height,
                "size_bytes": len(content),
            }
        },
    )
    try:
        task, created = await TaskManager(session).submit(
            payload, idempotency_key, current_correlation_id()
        )
    except (ModelNotFoundError, ModelInactiveError, IdempotencyConflictError) as exc:
        await storage.delete(storage_key)
        raise translate_task_errors(exc) from exc
    except Exception:
        await storage.delete(storage_key)
        raise
    if not created:
        await storage.delete(storage_key)
    else:
        logger.info(
            "image_task_accepted",
            extra={
                "task_id": str(task.id),
                "image_width": width,
                "image_height": height,
                "image_bytes": len(content),
                "event": "image_upload",
            },
        )
    response.status_code = status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK
    await image.close()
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
