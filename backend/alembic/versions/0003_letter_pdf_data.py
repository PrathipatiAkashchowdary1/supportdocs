"""store generated letter PDFs in the database

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-08
"""
from pathlib import Path

import sqlalchemy as sa

from alembic import op
from app.core.config import get_settings

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _safe_storage_path(root: Path, relative: str) -> Path | None:
    path = (root / relative).resolve()
    if path == root or root not in path.parents:
        return None
    return path


def upgrade() -> None:
    with op.batch_alter_table("letters") as batch_op:
        batch_op.add_column(sa.Column("pdf_data", sa.LargeBinary(), nullable=True))
        batch_op.alter_column("file_path", existing_type=sa.String(length=500), nullable=True)

    bind = op.get_bind()
    letters = sa.table(
        "letters",
        sa.column("id", sa.Integer),
        sa.column("file_path", sa.String(length=500)),
        sa.column("pdf_data", sa.LargeBinary),
    )
    root = get_settings().storage_root
    rows = bind.execute(sa.select(letters.c.id, letters.c.file_path).where(letters.c.file_path.is_not(None)))
    for letter_id, file_path in rows:
        path = _safe_storage_path(root, file_path)
        if path is not None and path.is_file():
            bind.execute(
                letters.update()
                .where(letters.c.id == letter_id)
                .values(pdf_data=path.read_bytes(), file_path=None)
            )


def downgrade() -> None:
    bind = op.get_bind()
    letters = sa.table(
        "letters",
        sa.column("id", sa.Integer),
        sa.column("file_path", sa.String(length=500)),
        sa.column("pdf_data", sa.LargeBinary),
    )
    root = get_settings().storage_root
    rows = bind.execute(sa.select(letters.c.id, letters.c.file_path, letters.c.pdf_data))
    for letter_id, file_path, pdf_data in rows:
        if pdf_data is not None and file_path is None:
            relative = f"generated_letters/db_migrated/{letter_id}.pdf"
            path = _safe_storage_path(root, relative)
            if path is None:
                raise RuntimeError("Unable to restore a letter PDF outside the configured storage root.")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pdf_data)
            bind.execute(letters.update().where(letters.c.id == letter_id).values(file_path=relative))

    with op.batch_alter_table("letters") as batch_op:
        batch_op.drop_column("pdf_data")
        batch_op.alter_column("file_path", existing_type=sa.String(length=500), nullable=False)
