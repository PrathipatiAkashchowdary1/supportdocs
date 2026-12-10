"""registration plans and UPI payments

Revision ID: 0015
Revises: 0014
"""
import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("employees") as b:
        b.add_column(sa.Column("plan_code", sa.String(32), nullable=True))
        b.add_column(sa.Column("payment_status", sa.String(16), nullable=False, server_default="UNPAID"))
        b.create_index("ix_employees_payment_status", ["payment_status"])
    # Employees registered before plans existed keep working without a plan.
    op.execute("UPDATE employees SET payment_status = 'EXEMPT'")
    op.create_table(
        "employee_payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("plan_code", sa.String(32), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("utr_number", sa.String(32), nullable=True, unique=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_employee_payments_employee_id", "employee_payments", ["employee_id"])
    op.create_index("ix_employee_payments_status", "employee_payments", ["status"])


def downgrade() -> None:
    op.drop_index("ix_employee_payments_status", table_name="employee_payments")
    op.drop_index("ix_employee_payments_employee_id", table_name="employee_payments")
    op.drop_table("employee_payments")
    with op.batch_alter_table("employees") as b:
        b.drop_index("ix_employees_payment_status")
        b.drop_column("payment_status")
        b.drop_column("plan_code")
