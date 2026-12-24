import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ml_integration_hub.models import MLModel
from ml_integration_hub.schemas.model import ModelCreate


class ModelRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, payload: ModelCreate) -> MLModel:
        generated_key = re.sub(
            r"[^a-z0-9._-]+", "-", f"{payload.name[:40]}-{payload.version}".lower()
        )[:63].strip("-")
        model = MLModel(
            model_key=payload.model_key or generated_key,
            name=payload.name,
            version=payload.version,
            task_type=payload.task_type,
            adapter_type=payload.adapter_type,
            endpoint_url=str(payload.endpoint_url) if payload.endpoint_url else None,
            parameters=payload.parameters,
        )
        self.session.add(model)
        await self.session.flush()
        await self.session.refresh(model)
        return model

    async def get(self, model_id) -> MLModel | None:
        return await self.session.get(MLModel, model_id)

    async def get_by_key(self, model_key: str) -> MLModel | None:
        query = select(MLModel).where(MLModel.model_key == model_key)
        return await self.session.scalar(query)

    async def list(self, limit: int, offset: int) -> tuple[list[MLModel], int]:
        items_query = (
            select(MLModel)
            .order_by(MLModel.created_at.desc(), MLModel.name.asc())
            .limit(limit)
            .offset(offset)
        )
        count_query = select(func.count()).select_from(MLModel)
        items = list((await self.session.scalars(items_query)).all())
        total = int(await self.session.scalar(count_query) or 0)
        return items, total
