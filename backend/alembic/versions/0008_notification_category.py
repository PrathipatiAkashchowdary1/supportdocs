"""notification category

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("notifications") as batch:
        batch.add_column(sa.Column("category", sa.String(24), nullable=False, server_default="general"))
    op.execute("UPDATE notifications SET category = 'document' WHERE title LIKE 'Document%' OR title LIKE 'Documents%'")
    op.execute("UPDATE notifications SET category = 'request' WHERE category = 'general'")


def downgrade() -> None:
    with op.batch_alter_table("notifications") as batch:
        batch.drop_column("category")
