"""add indexes for commonly filtered letter lists

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-08
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_letter_requests_assigned_company_id", "letter_requests", ["assigned_company_id"])
    op.create_index("ix_letter_requests_requested_at", "letter_requests", ["requested_at"])
    op.create_index("ix_letter_requests_requested_by_user_id", "letter_requests", ["requested_by_user_id"])
    op.create_index("ix_letters_company_id", "letters", ["company_id"])
    op.create_index("ix_letters_letter_date", "letters", ["letter_date"])


def downgrade() -> None:
    op.drop_index("ix_letters_letter_date", table_name="letters")
    op.drop_index("ix_letters_company_id", table_name="letters")
    op.drop_index("ix_letter_requests_requested_by_user_id", table_name="letter_requests")
    op.drop_index("ix_letter_requests_requested_at", table_name="letter_requests")
    op.drop_index("ix_letter_requests_assigned_company_id", table_name="letter_requests")
