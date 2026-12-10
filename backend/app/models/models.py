import enum
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.mysql import LONGBLOB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


def _enum(e: type[enum.Enum]) -> SAEnum:
    # VARCHAR-backed (portable across PostgreSQL / MySQL, easy to migrate)
    return SAEnum(e, native_enum=False, length=32, values_callable=lambda x: [m.value for m in x])


class Role(enum.StrEnum):
    ADMIN = "ADMIN"
    USER = "USER"
    CONSULTANCY = "CONSULTANCY"


class OwnerType(enum.StrEnum):
    USER = "USER"
    CONSULTANCY = "CONSULTANCY"


class RequestStatus(enum.StrEnum):
    SUBMITTED = "SUBMITTED"
    PENDING_ADMIN = "PENDING_ADMIN"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    ASSIGNED = "ASSIGNED"
    VALIDATING = "VALIDATING"
    REJECTED = "REJECTED"
    GENERATED = "GENERATED"
    AVAILABLE = "AVAILABLE"
    REGENERATION_REQUESTED = "REGENERATION_REQUESTED"
    CANCELLED = "CANCELLED"


class LetterStatus(enum.StrEnum):
    AVAILABLE = "AVAILABLE"
    SUPERSEDED = "SUPERSEDED"
    REVOKED = "REVOKED"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # bump = sign out everywhere
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tour_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # welcome tour seen
    checklist_dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Consultancy(TimestampMixin, Base):
    __tablename__ = "consultancies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(32), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)  # the single login account
    contact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    user: Mapped[User] = relationship(lazy="joined")

    @property
    def username(self) -> str:
        return self.user.username


class Company(TimestampMixin, Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    logo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Employee(TimestampMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (
        # Exactly one owner, consistent with owner_type.
        CheckConstraint(
            "(owner_type = 'USER' AND user_id IS NOT NULL AND consultancy_id IS NULL) OR "
            "(owner_type = 'CONSULTANCY' AND consultancy_id IS NOT NULL AND user_id IS NULL)",
            name="ck_employee_owner",
        ),
        Index("ix_employees_consultancy", "consultancy_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(16), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    # the country the employee is going to (for the visa / background check the documents are for)
    destination_country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    designation: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department: Mapped[str | None] = mapped_column(String(200), nullable=True)
    employment_status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    owner_type: Mapped[OwnerType] = mapped_column(_enum(OwnerType))
    # unique => a USER owns at most ONE employee (NULLs are allowed many times)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)
    consultancy_id: Mapped[int | None] = mapped_column(ForeignKey("consultancies.id"), nullable=True)

    terms: Mapped[list["EmployeeTerm"]] = relationship(
        back_populates="employee", order_by="EmployeeTerm.term_number", cascade="all, delete-orphan"
    )
    consultancy: Mapped[Consultancy | None] = relationship(lazy="joined")

    @property
    def consultancy_name(self) -> str | None:
        return self.consultancy.name if self.consultancy else None

    # Plans and payments belong to each term. The employee shows the latest term's, as a summary for lists.
    @property
    def latest_term(self) -> "EmployeeTerm | None":
        return max(self.terms, key=lambda t: t.term_number, default=None)

    @property
    def plan_code(self) -> str | None:
        t = self.latest_term
        return t.plan_code if t else None

    @property
    def payment_status(self) -> str:
        t = self.latest_term
        return (t.payment_status or "UNPAID") if t else "UNPAID"


class EmployeePayment(TimestampMixin, Base):
    """One registration payment: one UPI transaction (UTR) that pays the plans of one or more terms of an employee.

    ``amount`` is the total of its items. An administrator verifies the UTR against the bank and approves or rejects it; the
    decision applies to every term in it. Rows are never deleted, so the history of attempts stays visible."""
    __tablename__ = "employee_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    utr_number: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)  # PENDING | APPROVED | REJECTED
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    employee: Mapped[Employee] = relationship(lazy="joined")
    items: Mapped[list["EmployeePaymentItem"]] = relationship(
        back_populates="payment", lazy="selectin", cascade="all, delete-orphan", order_by="EmployeePaymentItem.id"
    )
    submitter: Mapped[User] = relationship(lazy="joined", foreign_keys=[submitted_by])
    reviewer: Mapped[User | None] = relationship(lazy="joined", foreign_keys=[reviewed_by])

    @property
    def employee_name(self) -> str:
        return self.employee.full_name

    @property
    def consultancy_name(self) -> str | None:
        return self.employee.consultancy_name

    @property
    def submitted_by_username(self) -> str:
        return self.submitter.username

    @property
    def reviewed_by_username(self) -> str | None:
        return self.reviewer.username if self.reviewer else None

    @property
    def term_numbers(self) -> list[int]:
        return [i.term_number for i in self.items]

    @property
    def plan_label(self) -> str:
        return "; ".join(f"Term {i.term_number} · {i.plan_label}" for i in self.items)


class EmployeePaymentItem(Base):
    """One term paid for by a payment, with the plan and amount at the time of payment."""
    __tablename__ = "employee_payment_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("employee_payments.id"), index=True)
    employee_term_id: Mapped[int] = mapped_column(ForeignKey("employee_terms.id"), index=True)
    plan_code: Mapped[str] = mapped_column(String(32))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    payment: Mapped[EmployeePayment] = relationship(back_populates="items")
    term: Mapped["EmployeeTerm"] = relationship(lazy="joined")

    @property
    def term_number(self) -> int:
        return self.term.term_number

    @property
    def plan_label(self) -> str:
        from app.services import plans

        return plans.label(self.plan_code)


class EmployeeTerm(TimestampMixin, Base):
    __tablename__ = "employee_terms"
    __table_args__ = (UniqueConstraint("employee_id", "term_number", name="uq_employee_term_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    term_number: Mapped[int] = mapped_column(Integer)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    employee_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    designation: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department: Mapped[str | None] = mapped_column(String(200), nullable=True)
    joining_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    leaving_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    employment_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    salary: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    additional_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # Registration plan for this term and its payment state (see services/plans.py). The plan decides which documents can be
    # requested for this term once an administrator has verified the payment.
    plan_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payment_status: Mapped[str] = mapped_column(String(16), default="UNPAID", server_default="UNPAID", index=True)

    employee: Mapped[Employee] = relationship(back_populates="terms")
    company: Mapped[Company | None] = relationship(lazy="joined")

    @property
    def company_name(self) -> str | None:
        return self.company.name if self.company else None

    @property
    def allowed_letter_types(self) -> list[str] | None:
        from app.services import plans

        return plans.allowed_letter_types(self.plan_code, self.payment_status or "UNPAID")


class LetterTemplate(TimestampMixin, Base):
    __tablename__ = "letter_templates"
    __table_args__ = (
        UniqueConstraint("company_id", "letter_type", "name", "version", name="uq_template_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    letter_type: Mapped[str] = mapped_column(String(100), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    file_path: Mapped[str] = mapped_column(String(500))  # relative to storage root; never sent to clients
    version: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    required_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    company: Mapped[Company] = relationship(lazy="joined")

    @property
    def company_name(self) -> str:
        return self.company.name


class LetterRequest(TimestampMixin, Base):
    __tablename__ = "letter_requests"
    __table_args__ = (
        Index("ix_letter_requests_assigned_company_id", "assigned_company_id"),
        Index("ix_letter_requests_requested_at", "requested_at"),
        Index("ix_letter_requests_requested_by_user_id", "requested_by_user_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    request_number: Mapped[str] = mapped_column(String(32), unique=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    employee_term_id: Mapped[int] = mapped_column(ForeignKey("employee_terms.id"))
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    requested_by_consultancy_id: Mapped[int | None] = mapped_column(ForeignKey("consultancies.id"), nullable=True)
    letter_type: Mapped[str] = mapped_column(String(100))
    requested_template_id: Mapped[int | None] = mapped_column(ForeignKey("letter_templates.id"), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[RequestStatus] = mapped_column(_enum(RequestStatus), default=RequestStatus.PENDING_ADMIN, index=True)
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Admin assignment (stored before generation) + request-specific parameters (e.g. payslip month)
    assigned_company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    assigned_template_id: Mapped[int | None] = mapped_column(ForeignKey("letter_templates.id"), nullable=True)
    letter_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    params: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    batch_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)  # groups bulk submissions

    employee: Mapped[Employee] = relationship(lazy="joined")
    employee_term: Mapped[EmployeeTerm] = relationship(lazy="joined")
    assigned_company: Mapped[Company | None] = relationship(lazy="joined", foreign_keys=[assigned_company_id])
    assigned_template: Mapped[LetterTemplate | None] = relationship(
        lazy="joined", foreign_keys=[assigned_template_id]
    )

    @property
    def employee_name(self) -> str:
        return self.employee.full_name

    @property
    def term_number(self) -> int:
        return self.employee_term.term_number

    @property
    def assigned_company_name(self) -> str | None:
        return self.assigned_company.name if self.assigned_company else None

    @property
    def assigned_template_name(self) -> str | None:
        return self.assigned_template.name if self.assigned_template else None


class Letter(Base):
    __tablename__ = "letters"
    __table_args__ = (
        Index("ix_letters_company_id", "company_id"),
        Index("ix_letters_letter_date", "letter_date"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    letter_number: Mapped[str] = mapped_column(String(32), unique=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("letter_requests.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    employee_term_id: Mapped[int] = mapped_column(ForeignKey("employee_terms.id"))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    template_id: Mapped[int] = mapped_column(ForeignKey("letter_templates.id"))
    template_version: Mapped[int] = mapped_column(Integer)
    letter_type: Mapped[str] = mapped_column(String(100))
    letter_date: Mapped[date] = mapped_column(Date)  # persisted, never recomputed
    pdf_data: Mapped[bytes | None] = mapped_column(
        LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=True, deferred=True
    )
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)  # legacy PDF files during storage migration
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    generated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[LetterStatus] = mapped_column(_enum(LetterStatus), default=LetterStatus.AVAILABLE, index=True)
    supersedes_letter_id: Mapped[int | None] = mapped_column(ForeignKey("letters.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    employee: Mapped[Employee] = relationship(lazy="joined")
    company: Mapped[Company] = relationship(lazy="joined")
    template: Mapped[LetterTemplate] = relationship(lazy="joined")

    @property
    def employee_name(self) -> str:
        return self.employee.full_name

    @property
    def company_name(self) -> str:
        return self.company.name

    @property
    def template_name(self) -> str:
        return self.template.name


class RequestStatusHistory(Base):
    """Append-only timeline of every status change of a letter request."""
    __tablename__ = "request_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("letter_requests.id"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32))
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    actor: Mapped[User | None] = relationship(lazy="joined")

    @property
    def actor_username(self) -> str | None:
        return self.actor.username if self.actor else None


class Notification(Base):
    """In-app notification for one user (no e-mail is ever sent)."""
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "is_read"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="info")  # info | success | warning | error
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    link: Mapped[str | None] = mapped_column(String(200), nullable=True)  # role-relative, e.g. "requests/12"
    category: Mapped[str] = mapped_column(String(24), default="general")  # request | document | employee | general
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class PdfJob(Base):
    """One PDF conversion attempt (document, preview or self-test): feeds the health dashboard's success rate and latency."""
    __tablename__ = "pdf_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))  # letter | preview | selftest
    ok: Mapped[bool] = mapped_column(Boolean)
    duration_ms: Mapped[int] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ReportPreset(Base):
    """A named set of report filters that one user saved to reopen later (private to that user)."""
    __tablename__ = "report_presets"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_report_preset_name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    filters: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Inquiry(TimestampMixin, Base):
    """A message sent through the public registration / contact form. Admins read and answer these in the portal."""
    __tablename__ = "inquiries"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)  # new | in_progress | resolved
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class SiteContent(Base):
    """Admin-editable text for the public website (pricing, consultancy information, contact details), one JSON document per key."""
    __tablename__ = "site_content"
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class AppSetting(Base):
    """One admin-editable setting (see services/app_settings.py for the registry and defaults)."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class NumberSequence(Base):
    __tablename__ = "number_sequences"
    name: Mapped[str] = mapped_column(String(32), primary_key=True)  # e.g. "LTR-2026"
    value: Mapped[int] = mapped_column(Integer, default=0)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    user: Mapped[User | None] = relationship(lazy="joined")

    @property
    def username(self) -> str | None:
        return self.user.username if self.user else None
