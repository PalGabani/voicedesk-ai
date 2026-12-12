"""add agent knowledge base selection

Revision ID: b6b5453c160e
Revises: 8deeff89f740
Create Date: 2026-12-12 14:37:32.657553
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b6b5453c160e'
down_revision: Union[str, None] = '8deeff89f740'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'agents',
        sa.Column('knowledge_base_ids', sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
    )


def downgrade() -> None:
    op.drop_column('agents', 'knowledge_base_ids')
