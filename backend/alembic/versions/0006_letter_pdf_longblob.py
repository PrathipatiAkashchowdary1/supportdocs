"""Use LONGBLOB for generated PDFs on MySQL.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-13
"""
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "mysql":
        op.alter_column(
            "letters",
            "pdf_data",
            existing_type=sa.LargeBinary(),
            type_=mysql.LONGBLOB(),
            existing_nullable=True,
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "mysql":
        oversized_pdfs = op.get_bind().execute(
            sa.text("SELECT COUNT(*) FROM letters WHERE OCTET_LENGTH(pdf_data) > 65535")
        ).scalar_one()
        if oversized_pdfs:
            raise RuntimeError("Cannot downgrade pdf_data to BLOB while PDFs exceed the 64 KiB BLOB limit.")
        op.alter_column(
            "letters",
            "pdf_data",
            existing_type=mysql.LONGBLOB(),
            type_=sa.LargeBinary(),
            existing_nullable=True,
        )
