"""welcome tour / getting-started checklist state on users

Revision ID: 0012
Revises: 0011
"""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("tour_completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("checklist_dismissed_at", sa.DateTime(timezone=True), nullable=True))
    # Existing people have already been using the app: do not greet them with the tour.
    op.execute("UPDATE users SET tour_completed_at = created_at WHERE last_login_at IS NOT NULL")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("checklist_dismissed_at")
        batch.drop_column("tour_completed_at")
