"""link runs to deployments; index runs by (project, created_at)

Revision ID: b0a7c0000006
Revises: e7a100000005
Create Date: 2026-12-01 03:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b0a7c0000006"
down_revision: str | None = "e7a100000005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("deployment_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_runs_deployment_id_deployments",
        "runs",
        "deployments",
        ["deployment_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_runs_deployment_id"), "runs", ["deployment_id"])
    op.create_index("ix_runs_project_id_created_at", "runs", ["project_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_runs_project_id_created_at", table_name="runs")
    op.drop_index(op.f("ix_runs_deployment_id"), table_name="runs")
    op.drop_constraint("fk_runs_deployment_id_deployments", "runs", type_="foreignkey")
    op.drop_column("runs", "deployment_id")
