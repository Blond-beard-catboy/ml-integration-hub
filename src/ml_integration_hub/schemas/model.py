import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator


class ModelCreate(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=63,
        pattern=r"^[a-z0-9][a-z0-9._-]*$",
        description="Уникальное имя модели в нижнем регистре.",
    )
    version: str = Field(min_length=1, max_length=40)
    task_type: str = Field(min_length=2, max_length=100)
    adapter_type: Literal["http", "demo_cv"]
    endpoint_url: AnyHttpUrl | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_adapter_configuration(self) -> "ModelCreate":
        if self.adapter_type == "http" and self.endpoint_url is None:
            raise ValueError("Для HTTP-адаптера необходимо указать endpoint_url")
        if self.adapter_type == "demo_cv" and self.endpoint_url is not None:
            raise ValueError("Для demo_cv endpoint_url не требуется")
        return self


class ModelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    version: str
    task_type: str
    adapter_type: str
    endpoint_url: str | None
    parameters: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ModelList(BaseModel):
    items: list[ModelRead]
    total: int
    limit: int
    offset: int
