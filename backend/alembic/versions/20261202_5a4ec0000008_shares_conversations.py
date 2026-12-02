"""public chat: deployment shares, conversations, messages; runs.channel

Revision ID: 5a4ec0000008
Revises: c5e0b1000007
Create Date: 2026-12-02 02:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "5a4ec0000008"
down_revision: str | None = "c5e0b1000007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _now() -> sa.TextClause:
    return sa.text("now()")


def _jsonb() -> postgresql.JSONB:
    return postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "deployment_shares",
        sa.Column("deployment_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("welcome_message", sa.String(length=500), nullable=False),
        sa.Column("starter_questions", _jsonb(), nullable=False),
        sa.Column("accent_color", sa.String(length=7), nullable=False),
        sa.Column("rate_limit_per_min", sa.Integer(), nullable=False),
        sa.Column("daily_message_cap", sa.Integer(), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["deployment_id"],
            ["deployments.id"],
            name=op.f("fk_deployment_shares_deployment_id_deployments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_deployment_shares_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deployment_shares")),
        sa.UniqueConstraint("deployment_id", name=op.f("uq_deployment_shares_deployment_id")),
        sa.UniqueConstraint("public_id", name=op.f("uq_deployment_shares_public_id")),
    )
    op.create_index(op.f("ix_deployment_shares_project_id"), "deployment_shares", ["project_id"])

    op.create_table(
        "deployment_conversations",
        sa.Column("deployment_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("share_id", sa.Uuid(), nullable=True),
        sa.Column("api_key_id", sa.Uuid(), nullable=True),
        sa.Column("external_user", sa.String(length=128), nullable=True),
        sa.Column("message_count", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column(
            "last_message_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["deployment_id"],
            ["deployments.id"],
            name=op.f("fk_deployment_conversations_deployment_id_deployments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_deployment_conversations_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["share_id"],
            ["deployment_shares.id"],
            name=op.f("fk_deployment_conversations_share_id_deployment_shares"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["api_key_id"],
            ["api_keys.id"],
            name=op.f("fk_deployment_conversations_api_key_id_api_keys"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deployment_conversations")),
    )
    op.create_index(
        op.f("ix_deployment_conversations_deployment_id"),
        "deployment_conversations",
        ["deployment_id"],
    )
    op.create_index(
        op.f("ix_deployment_conversations_project_id"), "deployment_conversations", ["project_id"]
    )
    op.create_index(
        op.f("ix_deployment_conversations_share_id"), "deployment_conversations", ["share_id"]
    )
    op.create_index(
        "ix_deployment_conversations_deployment_last",
        "deployment_conversations",
        ["deployment_id", "last_message_at"],
    )

    op.create_table(
        "deployment_messages",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("citations", _jsonb(), nullable=False),
        sa.Column("grounding", _jsonb(), nullable=True),
        sa.Column("feedback", sa.SmallInteger(), nullable=True),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["deployment_conversations.id"],
            name=op.f("fk_deployment_messages_conversation_id_deployment_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
            name=op.f("fk_deployment_messages_run_id_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deployment_messages")),
    )
    op.create_index(
        "ix_deployment_messages_conversation_created",
        "deployment_messages",
        ["conversation_id", "created_at"],
    )

    op.add_column("runs", sa.Column("channel", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "channel")
    op.drop_index("ix_deployment_messages_conversation_created", table_name="deployment_messages")
    op.drop_table("deployment_messages")
    op.drop_index(
        "ix_deployment_conversations_deployment_last", table_name="deployment_conversations"
    )
    op.drop_index(
        op.f("ix_deployment_conversations_share_id"), table_name="deployment_conversations"
    )
    op.drop_index(
        op.f("ix_deployment_conversations_project_id"), table_name="deployment_conversations"
    )
    op.drop_index(
        op.f("ix_deployment_conversations_deployment_id"), table_name="deployment_conversations"
    )
    op.drop_table("deployment_conversations")
    op.drop_index(op.f("ix_deployment_shares_project_id"), table_name="deployment_shares")
    op.drop_table("deployment_shares")
