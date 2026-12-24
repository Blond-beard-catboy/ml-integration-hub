import json
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ml_integration_hub.models.inference_task import TaskStatus


class TaskCreate(BaseModel):
    model_id: uuid.UUID | None = None
    model_key: str | None = Field(
        default=None,
        min_length=2,
        max_length=63,
        pattern=r"^[a-z0-9][a-z0-9._-]*$",
    )
    input_data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_model_selector(self) -> "TaskCreate":
        if (self.model_id is None) == (self.model_key is None):
            raise ValueError("Укажите ровно одно поле: model_id или model_key")
        return self

    @field_validator("input_data")
    @classmethod
    def limit_input_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > 1_048_576:
            raise ValueError("Размер input_data не должен превышать 1 MiB")
        return value


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_id: uuid.UUID
    status: TaskStatus
    correlation_id: str | None
    input_data: dict[str, Any]
    result: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class TaskList(BaseModel):
    items: list[TaskRead]
    total: int
    limit: int
    offset: int
