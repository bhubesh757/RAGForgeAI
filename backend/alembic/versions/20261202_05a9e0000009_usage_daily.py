"""usage_daily counters and api_keys.rate_limit_per_minute

Revision ID: 05a9e0000009
Revises: 5a4ec0000008
Create Date: 2026-12-02 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "05a9e0000009"
down_revision: str | None = "5a4ec0000008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NIL = "00000000-0000-0000-0000-000000000000"


def upgrade() -> None:
    op.add_column("api_keys", sa.Column("rate_limit_per_minute", sa.Integer(), nullable=True))
    op.create_table(
        "usage_daily",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("deployment_id", sa.Uuid(), nullable=True),
        sa.Column("api_key_id", sa.Uuid(), nullable=True),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_usage_daily_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["deployment_id"],
            ["deployments.id"],
            name=op.f("fk_usage_daily_deployment_id_deployments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["api_key_id"],
            ["api_keys.id"],
            name=op.f("fk_usage_daily_api_key_id_api_keys"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usage_daily")),
    )
    op.create_index(op.f("ix_usage_daily_project_id"), "usage_daily", ["project_id"])
    op.create_index(op.f("ix_usage_daily_deployment_id"), "usage_daily", ["deployment_id"])
    # NULL deployment/key must collide (one row per combination): COALESCE expression index.
    op.execute(
        "CREATE UNIQUE INDEX uq_usage_daily_counter ON usage_daily "
        f"(project_id, COALESCE(deployment_id, '{_NIL}'::uuid), "
        f"COALESCE(api_key_id, '{_NIL}'::uuid), channel, day)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX uq_usage_daily_counter")
    op.drop_index(op.f("ix_usage_daily_deployment_id"), table_name="usage_daily")
    op.drop_index(op.f("ix_usage_daily_project_id"), table_name="usage_daily")
    op.drop_table("usage_daily")
    op.drop_column("api_keys", "rate_limit_per_minute")
