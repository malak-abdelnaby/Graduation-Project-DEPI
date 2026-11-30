"""Create cv_documents, job_targets, interview_sessions, session_questions, answers.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-16 12:02:00.636556
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cv_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=10), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("extracted", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reviewed", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("extraction_version", sa.String(length=40), nullable=False),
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
        sa.CheckConstraint(
            "file_type IN ('pdf','docx')", name=op.f("ck_cv_documents_file_type_valid")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_cv_documents_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cv_documents")),
        sa.UniqueConstraint("user_id", name=op.f("uq_cv_documents_user_id")),
    )
    op.create_table(
        "job_targets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("role_key", sa.String(length=50), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("analysis", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("analysis_version", sa.String(length=40), nullable=False),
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
        sa.CheckConstraint(
            "(source = 'pasted' AND description IS NOT NULL) OR (source = 'predefined' AND role_key IS NOT NULL)",
            name=op.f("ck_job_targets_source_fields_present"),
        ),
        sa.CheckConstraint(
            "source IN ('pasted','predefined')", name=op.f("ck_job_targets_source_valid")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_job_targets_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_targets")),
    )
    op.create_index(op.f("ix_job_targets_user_id"), "job_targets", ["user_id"], unique=False)
    op.create_table(
        "interview_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("job_target_id", sa.Uuid(), nullable=True),
        sa.Column("cv_document_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("interview_type", sa.String(length=20), nullable=False),
        sa.Column("num_questions", sa.Integer(), nullable=False),
        sa.Column("seniority", sa.String(length=20), nullable=True),
        sa.Column("job_title", sa.String(length=200), nullable=False),
        sa.Column("job_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("cv_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("bank_version", sa.String(length=40), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "interview_type IN ('technical','behavioral','mixed')",
            name=op.f("ck_interview_sessions_interview_type_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('draft','in_progress','completed','abandoned')",
            name=op.f("ck_interview_sessions_status_valid"),
        ),
        sa.CheckConstraint(
            "num_questions BETWEEN 3 AND 10", name=op.f("ck_interview_sessions_num_questions_range")
        ),
        sa.ForeignKeyConstraint(
            ["cv_document_id"],
            ["cv_documents.id"],
            name=op.f("fk_interview_sessions_cv_document_id_cv_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["job_target_id"],
            ["job_targets.id"],
            name=op.f("fk_interview_sessions_job_target_id_job_targets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_interview_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_sessions")),
    )
    op.create_index(
        "ix_interview_sessions_user_id_created_at",
        "interview_sessions",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "session_questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("bank_question_id", sa.String(length=40), nullable=True),
        sa.Column("question_type", sa.String(length=30), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("competencies", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("skills", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("rubric_points", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reference_answer", sa.Text(), nullable=True),
        sa.Column("selection_reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('main','follow_up')", name=op.f("ck_session_questions_kind_valid")
        ),
        sa.CheckConstraint(
            "source IN ('bank','template','follow_up')",
            name=op.f("ck_session_questions_source_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["session_questions.id"],
            name=op.f("fk_session_questions_parent_id_session_questions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["interview_sessions.id"],
            name=op.f("fk_session_questions_session_id_interview_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_questions")),
        sa.UniqueConstraint("session_id", "position", name="uq_session_questions_position"),
    )
    op.create_table(
        "answers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_question_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("evaluation_status", sa.String(length=20), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "evaluation_status IN ('pending','completed','failed')",
            name=op.f("ck_answers_evaluation_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["session_question_id"],
            ["session_questions.id"],
            name=op.f("fk_answers_session_question_id_session_questions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_answers")),
        sa.UniqueConstraint("session_question_id", name=op.f("uq_answers_session_question_id")),
    )


def downgrade() -> None:
    op.drop_table("answers")
    op.drop_table("session_questions")
    op.drop_index("ix_interview_sessions_user_id_created_at", table_name="interview_sessions")
    op.drop_table("interview_sessions")
    op.drop_index(op.f("ix_job_targets_user_id"), table_name="job_targets")
    op.drop_table("job_targets")
    op.drop_table("cv_documents")
