"""plans and payments per term

Every term now has its own plan and payment status, and every payment belongs to a term. Existing values move from the
employee to each of its terms; existing payments are linked to the employee's first term.

Revision ID: 0016
Revises: 0015
"""
import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("employee_terms") as b:
        b.add_column(sa.Column("plan_code", sa.String(32), nullable=True))
        b.add_column(sa.Column("payment_status", sa.String(16), nullable=False, server_default="UNPAID"))
        b.create_index("ix_employee_terms_payment_status", ["payment_status"])
    op.execute(
        "UPDATE employee_terms SET "
        "plan_code = (SELECT e.plan_code FROM employees e WHERE e.id = employee_terms.employee_id), "
        "payment_status = (SELECT e.payment_status FROM employees e WHERE e.id = employee_terms.employee_id)"
    )

    with op.batch_alter_table("employee_payments") as b:
        b.add_column(sa.Column("employee_term_id", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE employee_payments SET employee_term_id = "
        "(SELECT MIN(t.id) FROM employee_terms t WHERE t.employee_id = employee_payments.employee_id)"
    )
    with op.batch_alter_table("employee_payments") as b:
        b.alter_column("employee_term_id", existing_type=sa.Integer(), nullable=False)
        b.create_index("ix_employee_payments_employee_term_id", ["employee_term_id"])
        b.create_foreign_key("fk_employee_payments_employee_term_id", "employee_terms", ["employee_term_id"], ["id"])

    with op.batch_alter_table("employees") as b:
        b.drop_index("ix_employees_payment_status")
        b.drop_column("payment_status")
        b.drop_column("plan_code")


def downgrade() -> None:
    with op.batch_alter_table("employees") as b:
        b.add_column(sa.Column("plan_code", sa.String(32), nullable=True))
        b.add_column(sa.Column("payment_status", sa.String(16), nullable=False, server_default="UNPAID"))
        b.create_index("ix_employees_payment_status", ["payment_status"])
    # back to one value per employee: the latest term's
    latest = ("(SELECT t.{col} FROM employee_terms t WHERE t.employee_id = employees.id "
              "ORDER BY t.term_number DESC LIMIT 1)")
    op.execute(f"UPDATE employees SET plan_code = {latest.format(col='plan_code')}")
    op.execute(f"UPDATE employees SET payment_status = COALESCE({latest.format(col='payment_status')}, 'UNPAID')")

    with op.batch_alter_table("employee_payments") as b:
        b.drop_constraint("fk_employee_payments_employee_term_id", type_="foreignkey")
        b.drop_index("ix_employee_payments_employee_term_id")
        b.drop_column("employee_term_id")

    with op.batch_alter_table("employee_terms") as b:
        b.drop_index("ix_employee_terms_payment_status")
        b.drop_column("payment_status")
        b.drop_column("plan_code")
