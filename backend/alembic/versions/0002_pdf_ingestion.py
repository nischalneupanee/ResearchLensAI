"""Add M2 PDF ingestion fields, document_chunks, and processing_jobs

Revision ID: 0002_pdf_ingestion
Revises: 0001_initial_schema
Create Date: 2026-12-18
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_pdf_ingestion"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "document_versions", sa.Column("error_message", sa.Text(), nullable=True)
    )
    op.add_column(
        "document_versions",
        sa.Column(
            "pdf_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "document_versions",
        sa.Column("inferred_title", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "document_versions", sa.Column("inferred_abstract", sa.Text(), nullable=True)
    )
    op.add_column(
        "document_versions",
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "document_versions",
        sa.Column("processing_completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column(
            "section_name",
            sa.String(length=120),
            nullable=False,
            server_default=sa.text("'body'"),
        ),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "document_version_id", "chunk_index", name="uq_doc_chunks_version_index"
        ),
        sa.CheckConstraint(
            "page_start >= 1 AND page_end >= page_start",
            name="ck_doc_chunks_page_bounds",
        ),
    )
    op.create_index(
        "ix_document_chunks_user_version",
        "document_chunks",
        ["user_id", "document_version_id"],
    )

    op.create_table(
        "processing_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_type",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'pdf_ingestion'"),
        ),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'queued'"),
        ),
        sa.Column(
            "progress_pct",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_processing_jobs_user_status",
        "processing_jobs",
        ["user_id", "status", "created_at"],
    )
    op.create_index(
        "ix_processing_jobs_version_id", "processing_jobs", ["document_version_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_processing_jobs_version_id", table_name="processing_jobs")
    op.drop_index("ix_processing_jobs_user_status", table_name="processing_jobs")
    op.drop_table("processing_jobs")
    op.drop_index("ix_document_chunks_user_version", table_name="document_chunks")
    op.drop_table("document_chunks")
    op.drop_column("document_versions", "processing_completed_at")
    op.drop_column("document_versions", "processing_started_at")
    op.drop_column("document_versions", "inferred_abstract")
    op.drop_column("document_versions", "inferred_title")
    op.drop_column("document_versions", "pdf_metadata")
    op.drop_column("document_versions", "error_message")
