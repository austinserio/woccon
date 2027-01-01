"""who decided what on each Catawba word

Revision ID: 014_catawba_answers
Revises: 013_word_review
Create Date: 2026-12-30

"""
from alembic import op
import sqlalchemy as sa

revision = "014_catawba_answers"
down_revision = "013_word_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catawba_answers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entry_id", sa.String(36), nullable=False),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("before_json", sa.Text(), nullable=False),
        sa.Column("catawba", sa.String(512), nullable=False),
        sa.Column("english", sa.String(1024), nullable=False),
        sa.Column("options_json", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_catawba_answers_entry_id", "catawba_answers", ["entry_id"])
    op.create_index("ix_catawba_answers_source_document_id", "catawba_answers", ["source_document_id"])


def downgrade() -> None:
    op.drop_table("catawba_answers")
