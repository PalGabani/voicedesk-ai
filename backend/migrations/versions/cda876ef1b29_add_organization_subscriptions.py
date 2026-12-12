"""add organization subscriptions and quota settings

Revision ID: cda876ef1b29
Revises: c51d7a2c6f10
Create Date: 2026-12-12 16:00:00.000000
"""
from datetime import datetime, timezone
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.config import get_settings


revision: str = "cda876ef1b29"
down_revision: Union[str, None] = "c51d7a2c6f10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("plan_name", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("voice_minutes_limit", sa.Integer(), nullable=False),
        sa.Column("max_concurrent_sessions", sa.Integer(), nullable=False),
        sa.Column("max_agents", sa.Integer(), nullable=False),
        sa.Column("usage_alert_threshold_percent", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", name="uq_subscription_organization"),
    )
    op.create_index(
        op.f("ix_subscriptions_organization_id"),
        "subscriptions",
        ["organization_id"],
        unique=False,
    )

    settings = get_settings()
    now = datetime.now(timezone.utc)
    connection = op.get_bind()
    organizations = sa.table("organizations", sa.column("id", sa.String(length=36)))
    subscriptions = sa.table(
        "subscriptions",
        sa.column("id", sa.String(length=36)),
        sa.column("organization_id", sa.String(length=36)),
        sa.column("plan_name", sa.String(length=40)),
        sa.column("status", sa.String(length=24)),
        sa.column("voice_minutes_limit", sa.Integer()),
        sa.column("max_concurrent_sessions", sa.Integer()),
        sa.column("max_agents", sa.Integer()),
        sa.column("usage_alert_threshold_percent", sa.Integer()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    for organization_id in connection.execute(sa.select(organizations.c.id)).scalars():
        connection.execute(
            subscriptions.insert().values(
                id=str(uuid.uuid4()),
                organization_id=organization_id,
                plan_name="starter",
                status="active",
                voice_minutes_limit=settings.voice_minutes_monthly_limit,
                max_concurrent_sessions=settings.max_concurrent_voice_sessions,
                max_agents=settings.max_agents_per_organization,
                usage_alert_threshold_percent=settings.usage_alert_threshold_percent,
                created_at=now,
                updated_at=now,
            )
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_subscriptions_organization_id"), table_name="subscriptions")
    op.drop_table("subscriptions")
