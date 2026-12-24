import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ml_integration_hub.models import InferenceTask, MLModel, OutboxEvent, TaskStatus
from ml_integration_hub.schemas.task import TaskCreate


class ModelNotFoundError(Exception):
    """The requested model does not exist."""


class ModelInactiveError(Exception):
    """The requested model is disabled."""


class IdempotencyConflictError(Exception):
    """An idempotency key was reused with a different request."""


class TaskManager:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def submit(
        self,
        payload: TaskCreate,
        idempotency_key: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[InferenceTask, bool]:
        if payload.model_key is not None:
            model = await self.session.scalar(
                select(MLModel).where(MLModel.model_key == payload.model_key)
            )
        else:
            model = await self.session.get(MLModel, payload.model_id)

        if model is None:
            raise ModelNotFoundError
        if not model.is_active:
            raise ModelInactiveError

        if idempotency_key:
            existing = await self._find_by_key(idempotency_key)
            if existing is not None:
                self._validate_duplicate(existing, payload, model.id)
                return existing, False

        task = InferenceTask(
            model_id=model.id,
            input_data=payload.input_data,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            status=TaskStatus.QUEUED.value,
        )
        self.session.add(task)
        await self.session.flush()
        self.session.add(
            OutboxEvent(
                event_type="inference.task.requested",
                payload={"task_id": str(task.id), "correlation_id": correlation_id},
            )
        )
        try:
            await self.session.commit()
            await self.session.refresh(task)
        except IntegrityError:
            await self.session.rollback()
            if idempotency_key:
                existing = await self._find_by_key(idempotency_key)
                if existing is not None:
                    self._validate_duplicate(existing, payload)
                    return existing, False
            raise
        return task, True

    async def _find_by_key(self, key: str) -> InferenceTask | None:
        return await self.session.scalar(
            select(InferenceTask).where(InferenceTask.idempotency_key == key)
        )

    @staticmethod
    def _canonical_input(value: dict[str, Any]) -> dict[str, Any]:
        normalized = dict(value)
        image = normalized.get("image")
        if isinstance(image, dict):
            image = dict(image)
            image.pop("storage_key", None)
            normalized["image"] = image
        return normalized

    @classmethod
    def _validate_duplicate(
        cls, task: InferenceTask, payload: TaskCreate, resolved_model_id: uuid.UUID
    ) -> None:
        if task.model_id != resolved_model_id or cls._canonical_input(
            task.input_data
        ) != cls._canonical_input(payload.input_data):
            raise IdempotencyConflictError

    async def get(self, task_id: uuid.UUID) -> InferenceTask | None:
        return await self.session.get(InferenceTask, task_id)

    async def list(
        self, limit: int, offset: int, status_filter: TaskStatus | None = None
    ) -> tuple[list[InferenceTask], int]:
        query = select(InferenceTask)
        count_query = select(func.count()).select_from(InferenceTask)
        if status_filter is not None:
            query = query.where(InferenceTask.status == status_filter.value)
            count_query = count_query.where(InferenceTask.status == status_filter.value)
        query = query.order_by(InferenceTask.created_at.desc()).limit(limit).offset(offset)
        items = list((await self.session.scalars(query)).all())
        total = int(await self.session.scalar(count_query) or 0)
        return items, total
