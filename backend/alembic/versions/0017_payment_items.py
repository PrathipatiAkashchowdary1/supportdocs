"""one payment can pay for several terms

A payment is one UPI transaction (one UTR). Its items say which terms it pays for, with each term's plan and amount; the
payment's amount is their total. Existing payments become one item each.

Revision ID: 0017
Revises: 0016
"""
import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_payment_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("payment_id", sa.Integer(), sa.ForeignKey("employee_payments.id"), nullable=False),
        sa.Column("employee_term_id", sa.Integer(), sa.ForeignKey("employee_terms.id"), nullable=False),
        sa.Column("plan_code", sa.String(32), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
    )
    op.create_index("ix_employee_payment_items_payment_id", "employee_payment_items", ["payment_id"])
    op.create_index("ix_employee_payment_items_employee_term_id", "employee_payment_items", ["employee_term_id"])
    op.execute(
        "INSERT INTO employee_payment_items (payment_id, employee_term_id, plan_code, amount) "
        "SELECT id, employee_term_id, plan_code, amount FROM employee_payments"
    )
    with op.batch_alter_table("employee_payments") as b:
        b.drop_constraint("fk_employee_payments_employee_term_id", type_="foreignkey")
        b.drop_index("ix_employee_payments_employee_term_id")
        b.drop_column("employee_term_id")
        b.drop_column("plan_code")


def downgrade() -> None:
    with op.batch_alter_table("employee_payments") as b:
        b.add_column(sa.Column("employee_term_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("plan_code", sa.String(32), nullable=True))
    # back to one term per payment: keep the first item
    first = "(SELECT i.{col} FROM employee_payment_items i WHERE i.payment_id = employee_payments.id ORDER BY i.id LIMIT 1)"
    op.execute(f"UPDATE employee_payments SET employee_term_id = {first.format(col='employee_term_id')}, "
               f"plan_code = {first.format(col='plan_code')}")
    with op.batch_alter_table("employee_payments") as b:
        b.alter_column("employee_term_id", existing_type=sa.Integer(), nullable=False)
        b.alter_column("plan_code", existing_type=sa.String(32), nullable=False)
        b.create_index("ix_employee_payments_employee_term_id", ["employee_term_id"])
        b.create_foreign_key("fk_employee_payments_employee_term_id", "employee_terms", ["employee_term_id"], ["id"])
    op.drop_index("ix_employee_payment_items_employee_term_id", table_name="employee_payment_items")
    op.drop_index("ix_employee_payment_items_payment_id", table_name="employee_payment_items")
    op.drop_table("employee_payment_items")
