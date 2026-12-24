"""Add SSDLite adapter support, upload task correlation IDs.

Revision ID: 0003_ssdlite_uploads
Revises: 0002_tasks_outbox
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_ssdlite_uploads"
down_revision: str | None = "0002_tasks_outbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_ml_models_adapter_type_supported",
        "ml_models",
        type_="check",
    )
    op.create_check_constraint(
        "ck_ml_models_adapter_type_supported",
        "ml_models",
        "adapter_type IN ('http', 'demo_cv', 'ssdlite')",
    )
    op.add_column("inference_tasks", sa.Column("correlation_id", sa.String(length=128)))
    op.create_index(
        "ix_inference_tasks_correlation_id",
        "inference_tasks",
        ["correlation_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_inference_tasks_correlation_id", table_name="inference_tasks")
    op.drop_column("inference_tasks", "correlation_id")
    op.drop_constraint(
        "ck_ml_models_adapter_type_supported",
        "ml_models",
        type_="check",
    )
    op.create_check_constraint(
        "ck_ml_models_adapter_type_supported",
        "ml_models",
        "adapter_type IN ('http', 'demo_cv')",
    )
