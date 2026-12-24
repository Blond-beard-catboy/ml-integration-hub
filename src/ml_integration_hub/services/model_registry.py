from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ml_integration_hub.models import MLModel
from ml_integration_hub.repositories.model_repository import ModelRepository
from ml_integration_hub.schemas.model import ModelCreate


class DuplicateModelError(Exception):
    """Raised when the model name/version pair is already registered."""


class ModelRegistryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ModelRepository(session)

    async def register(self, payload: ModelCreate) -> MLModel:
        try:
            model = await self.repository.create(payload)
            await self.session.commit()
            await self.session.refresh(model)
            return model
        except IntegrityError as exc:
            await self.session.rollback()
            raise DuplicateModelError from exc

    async def get(self, model_id) -> MLModel | None:
        return await self.repository.get(model_id)

    async def get_by_key(self, model_key: str) -> MLModel | None:
        return await self.repository.get_by_key(model_key)

    async def list(self, limit: int, offset: int) -> tuple[list[MLModel], int]:
        return await self.repository.list(limit=limit, offset=offset)
