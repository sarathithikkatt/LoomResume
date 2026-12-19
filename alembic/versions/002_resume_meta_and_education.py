"""Add education column on users and jd_session_id/lens/template columns on resume_outputs.

Revision ID: 002_resume_meta_and_education
Revises: 001_initial_schema
Create Date: 2026-12-19 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision = "002_resume_meta_and_education"
down_revision = "001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("education", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "resume_outputs",
        sa.Column("jd_session_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "resume_outputs",
        sa.Column("lens", sa.Text(), nullable=True),
    )
    op.add_column(
        "resume_outputs",
        sa.Column("template", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        "fk_resume_outputs_jd_session_id",
        "resume_outputs",
        "jd_sessions",
        ["jd_session_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_resume_outputs_jd_session_id", "resume_outputs", type_="foreignkey"
    )
    op.drop_column("resume_outputs", "template")
    op.drop_column("resume_outputs", "lens")
    op.drop_column("resume_outputs", "jd_session_id")
    op.drop_column("users", "education")
