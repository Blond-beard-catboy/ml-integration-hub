"""Add public model keys and keep the duplicate SSDLite record inactive.

Revision ID: 0004_model_keys
Revises: 0003_ssdlite_uploads
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_model_keys"
down_revision: str | None = "0003_ssdlite_uploads"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVE_SSDLITE_ID = "d8b998cd-f4f5-4900-a2c4-47b9d3f1c3b9"
DUPLICATE_SSDLITE_ID = "1b2d95a8-617e-4573-9295-162b87b4e157"


def upgrade() -> None:
    op.add_column("ml_models", sa.Column("model_key", sa.String(length=63), nullable=True))

    # Backfill a stable, readable key for every pre-existing registry entry.
    op.execute(
        """
        UPDATE ml_models
        SET model_key = LEFT(
            REGEXP_REPLACE(LOWER(name || '-' || version), '[^a-z0-9._-]+', '-', 'g'),
            63
        )
        """
    )
    op.execute(f"UPDATE ml_models SET model_key = 'ssdlite' WHERE id = '{ACTIVE_SSDLITE_ID}'")

    # A previous completed task references this duplicate row. Keep the row for
    # referential/history integrity, but make it unavailable for new inference.
    op.execute(f"UPDATE ml_models SET is_active = FALSE WHERE id = '{DUPLICATE_SSDLITE_ID}'")

    op.alter_column("ml_models", "model_key", nullable=False)
    op.create_unique_constraint("uq_ml_models_model_key", "ml_models", ["model_key"])


def downgrade() -> None:
    op.drop_constraint("uq_ml_models_model_key", "ml_models", type_="unique")
    op.drop_column("ml_models", "model_key")
    op.execute(f"UPDATE ml_models SET is_active = TRUE WHERE id = '{DUPLICATE_SSDLITE_ID}'")
