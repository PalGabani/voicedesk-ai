"""add customer updated timestamp

Revision ID: c51d7a2c6f10
Revises: b6b5453c160e
Create Date: 2026-12-12 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c51d7a2c6f10"
down_revision: Union[str, None] = "b6b5453c160e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_column("customers", "updated_at")
