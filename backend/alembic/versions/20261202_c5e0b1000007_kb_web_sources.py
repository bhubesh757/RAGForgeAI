"""website sources for knowledge bases; documents link to their source page

Revision ID: c5e0b1000007
Revises: b0a7c0000006
Create Date: 2026-12-02 01:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c5e0b1000007"
down_revision: str | None = "b0a7c0000006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def _jsonb() -> postgresql.JSONB:
    return postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "kb_sources",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("knowledge_base_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("max_pages", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", _jsonb(), nullable=True),
        sa.Column("last_report", _jsonb(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_kb_sources_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name=op.f("fk_kb_sources_knowledge_base_id_knowledge_bases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_kb_sources_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kb_sources")),
        sa.UniqueConstraint(
            "knowledge_base_id", "url", name=op.f("uq_kb_sources_knowledge_base_id")
        ),
    )
    op.create_index(op.f("ix_kb_sources_project_id"), "kb_sources", ["project_id"])
    op.create_index(op.f("ix_kb_sources_knowledge_base_id"), "kb_sources", ["knowledge_base_id"])

    op.add_column("documents", sa.Column("source_id", sa.Uuid(), nullable=True))
    op.add_column("documents", sa.Column("source_url", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_documents_source_id_kb_sources",
        "documents",
        "kb_sources",
        ["source_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_documents_source_id"), "documents", ["source_id"])
    op.create_index(
        "uq_documents_source_id_source_url",
        "documents",
        ["source_id", "source_url"],
        unique=True,
        postgresql_where=sa.text("source_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_documents_source_id_source_url", table_name="documents")
    op.drop_index(op.f("ix_documents_source_id"), table_name="documents")
    op.drop_constraint("fk_documents_source_id_kb_sources", "documents", type_="foreignkey")
    op.drop_column("documents", "source_url")
    op.drop_column("documents", "source_id")
    op.drop_index(op.f("ix_kb_sources_knowledge_base_id"), table_name="kb_sources")
    op.drop_index(op.f("ix_kb_sources_project_id"), table_name="kb_sources")
    op.drop_table("kb_sources")
