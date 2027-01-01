"""answers and decisions on the reconstruction page

Revision ID: 013_word_review
Revises: 012_catawba_verification
Create Date: 2026-12-30

"""
from alembic import op
import sqlalchemy as sa

revision = "013_word_review"
down_revision = "012_catawba_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "word_review_answers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("item_id", sa.String(128), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("first_verdict", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("reading", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("item_version", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("item_id", "user_id"),
    )
    op.create_index("ix_word_review_answers_item_id", "word_review_answers", ["item_id"])
    op.create_index("ix_word_review_answers_user_id", "word_review_answers", ["user_id"])
    op.create_table(
        "suggested_word_decisions",
        sa.Column("item_id", sa.String(128), primary_key=True),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("form", sa.String(512), nullable=False),
        sa.Column("item_version", sa.String(16), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("suggested_word_decisions")
    op.drop_table("word_review_answers")
