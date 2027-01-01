"""which dialect a Catawba word belongs to

Revision ID: 015_catawba_dialect
Revises: 014_catawba_answers
Create Date: 2026-12-30

"""
from alembic import op
import sqlalchemy as sa

revision = "015_catawba_dialect"
down_revision = "014_catawba_answers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pending_catawba_lexicon", sa.Column("dialect", sa.String(16), nullable=True))
    op.add_column("pending_catawba_lexicon", sa.Column("dialect_why", sa.String(256), nullable=True))


def downgrade() -> None:
    op.drop_column("pending_catawba_lexicon", "dialect_why")
    op.drop_column("pending_catawba_lexicon", "dialect")
