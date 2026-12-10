import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

from app.document_engine.context import ALLOWED_PARAMS
from app.models import LetterStatus, OwnerType, RequestStatus, Role
from app.services import audit_catalog

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth / users ----
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class UserOut(ORM):
    id: int
    username: str
    role: Role
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None = None


class UserCreate(BaseModel):
    username: str
    role: Literal["ADMIN", "USER"]
    password: str | None = Field(default=None, max_length=256)

    @field_validator("username")
    @classmethod
    def _u(cls, v: str) -> str:
        if not USERNAME_RE.match(v):
            raise ValueError("username must be 3-64 characters: letters, digits, _ . -")
        return v


class UserPatch(BaseModel):
    is_active: bool | None = None
    reset_password: bool = False
    revoke_sessions: bool = False
    username: str | None = None
    role: Literal["ADMIN", "USER"] | None = None

    @field_validator("username")
    @classmethod
    def _u(cls, v: str | None) -> str | None:
        if v is not None and not USERNAME_RE.match(v):
            raise ValueError("username must be 3-64 characters: letters, digits, _ . -")
        return v


class CredentialsOut(BaseModel):
    username: str
    temporary_password: str | None = None  # shown once


# ---- consultancies ----
class ConsultancyBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact_name: str | None = Field(default=None, max_length=200)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: EmailStr | None = None
    address: str | None = None


class ConsultancyCreate(ConsultancyBase):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    username: str
    password: str | None = Field(default=None, max_length=256)

    @field_validator("username")
    @classmethod
    def _u(cls, v: str) -> str:
        if not USERNAME_RE.match(v):
            raise ValueError("username must be 3-64 characters: letters, digits, _ . -")
        return v


class ConsultancyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: EmailStr | None = None
    address: str | None = None
    is_active: bool | None = None


class ConsultancyOut(ORM):
    id: int
    name: str
    code: str
    username: str
    contact_name: str | None
    contact_phone: str | None
    contact_email: str | None
    address: str | None
    is_active: bool
    created_at: datetime


# ---- employees / terms ----
Gender = Literal["Male", "Female", "Other"]


class EmployeeFields(BaseModel):
    employee_code: str | None = Field(default=None, max_length=64)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    gender: Gender | None = None
    date_of_birth: date | None = None
    address: str | None = None
    destination_country: str | None = Field(default=None, max_length=100)
    designation: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=200)
    employment_status: str = Field(default="ACTIVE", max_length=32)


class EmployeeCreate(EmployeeFields):
    # Only honoured for ADMIN (USER / CONSULTANCY ownership is derived from the token).
    owner_user_id: int | None = None
    owner_consultancy_id: int | None = None


class EmployeePatch(BaseModel):
    employee_code: str | None = Field(default=None, max_length=64)
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    gender: Gender | None = None
    date_of_birth: date | None = None
    address: str | None = None
    destination_country: str | None = Field(default=None, max_length=100)
    designation: str | None = None
    department: str | None = None
    employment_status: str | None = None


class TermFields(BaseModel):
    company_id: int | None = None
    employee_code: str | None = Field(default=None, max_length=64)
    designation: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=200)
    joining_date: date | None = None
    leaving_date: date | None = None
    employment_type: str | None = Field(default=None, max_length=32)
    salary: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    status: str = Field(default="ACTIVE", max_length=32)
    additional_data: dict[str, Any] | None = None
    plan_code: str | None = Field(default=None, max_length=32)


class TermCreate(TermFields):
    term_number: int | None = Field(default=None, ge=1)


class TermPatch(BaseModel):
    company_id: int | None = None
    employee_code: str | None = None
    designation: str | None = None
    department: str | None = None
    joining_date: date | None = None
    leaving_date: date | None = None
    employment_type: str | None = None
    salary: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    status: str | None = None
    additional_data: dict[str, Any] | None = None
    plan_code: str | None = None


class TermOut(ORM):
    id: int
    employee_id: int
    term_number: int
    company_id: int | None
    company_name: str | None
    employee_code: str | None
    designation: str | None
    department: str | None
    joining_date: date | None
    leaving_date: date | None
    employment_type: str | None
    salary: Decimal | None
    status: str
    additional_data: dict[str, Any] | None
    plan_code: str | None
    payment_status: str
    allowed_letter_types: list[str] | None


class EmployeeOut(ORM):
    id: int
    employee_code: str | None
    full_name: str
    email: str | None
    phone: str | None
    gender: str | None
    date_of_birth: date | None
    address: str | None
    destination_country: str | None
    designation: str | None
    department: str | None
    employment_status: str
    owner_type: OwnerType
    user_id: int | None
    consultancy_id: int | None
    consultancy_name: str | None
    plan_code: str | None  # latest term's, as a summary
    payment_status: str
    created_at: datetime


class EmployeeDetail(EmployeeOut):
    terms: list[TermOut]


# ---- registration payments ----
class PaymentCreate(BaseModel):
    # Terms this payment is for; empty = every term still to be paid. Each term's own plan is used.
    term_ids: list[int] = Field(default_factory=list, max_length=50)
    # Admin recording a payment for a single term may set its plan here.
    plan_code: str | None = Field(default=None, max_length=32)
    # UPI reference / UTR: 12 digits for UPI, up to 22 letters and digits for bank transfers. Optional only for an admin.
    utr_number: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=500)


class PaymentReview(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class PaymentItemOut(ORM):
    employee_term_id: int
    term_number: int
    plan_code: str
    plan_label: str
    amount: Decimal


class PaymentOut(ORM):
    id: int
    employee_id: int
    employee_name: str
    consultancy_name: str | None
    items: list[PaymentItemOut]
    term_numbers: list[int]
    plan_label: str
    amount: Decimal
    utr_number: str | None
    status: str
    submitted_by_username: str
    reviewed_by_username: str | None
    reviewed_at: datetime | None
    admin_note: str | None
    created_at: datetime


# ---- companies / templates ----
class CompanyFields(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=255)
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    postal_code: str | None = None
    website: str | None = None


class CompanyCreate(CompanyFields):
    pass


class CompanyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    legal_name: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    postal_code: str | None = None
    website: str | None = None
    is_active: bool | None = None


class CompanyOut(ORM):
    id: int
    name: str
    legal_name: str | None
    code: str
    address: str | None
    city: str | None
    state: str | None
    country: str | None
    postal_code: str | None
    website: str | None
    is_active: bool


class TemplateOut(ORM):  # file_path deliberately omitted
    id: int
    name: str
    letter_type: str
    company_id: int
    company_name: str
    version: int
    description: str | None
    required_fields: list[str]
    is_active: bool
    created_at: datetime


class PlaceholderOut(BaseModel):
    name: str  # as written in the template
    field: str  # canonical name
    standard: bool  # False = custom field that must come from term extra data


class TemplateDetailOut(TemplateOut):
    placeholders: list[PlaceholderOut]


class PreviewIn(BaseModel):
    employee_term_id: int | None = None


class TemplatePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    letter_type: str | None = Field(default=None, min_length=1, max_length=100)
    company_id: int | None = None
    description: str | None = None
    is_active: bool | None = None
    required_fields: list[str] | None = None


# ---- requests / letters ----
def _check_params(v: dict[str, Any] | None) -> dict[str, Any] | None:
    if v is None:
        return v
    bad = set(v) - ALLOWED_PARAMS
    if bad:
        raise ValueError(f"unsupported parameters: {sorted(bad)}")
    if "revised_salary" in v and v["revised_salary"] not in (None, ""):
        try:
            revised_salary = Decimal(str(v["revised_salary"]))
        except InvalidOperation as exc:
            raise ValueError("revised_salary must be a valid non-negative amount") from exc
        if not revised_salary.is_finite() or revised_salary < 0:
            raise ValueError("revised_salary must be a valid non-negative amount")
    return {k: (str(x) if x is not None else None) for k, x in v.items()}


class RequestCreate(BaseModel):
    employee_id: int
    employee_term_id: int
    letter_type: str = Field(min_length=1, max_length=100)
    requested_template_id: int | None = None
    params: dict[str, Any] | None = None

    _p = field_validator("params")(_check_params)


class BulkRequestCreate(BaseModel):
    """Up to 100 letter requests submitted together (one batch)."""

    items: list[RequestCreate] = Field(min_length=1, max_length=100)


class CheckItem(BaseModel):
    employee_id: int
    employee_term_id: int
    letter_type: str = Field(min_length=1, max_length=100)


class CheckIn(BaseModel):
    items: list[CheckItem] = Field(min_length=1, max_length=100)


class RequestPatch(BaseModel):
    letter_type: str | None = Field(default=None, min_length=1, max_length=100)
    employee_term_id: int | None = None
    params: dict[str, Any] | None = None
    admin_notes: str | None = None

    _p = field_validator("params")(_check_params)


class AssignIn(BaseModel):
    company_id: int
    template_id: int
    letter_date: date | None = None
    params: dict[str, Any] | None = None
    admin_notes: str | None = None

    _p = field_validator("params")(_check_params)


class PayslipBatchGenerateIn(AssignIn):
    start_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    end_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")

    @field_validator("start_month", "end_month")
    @classmethod
    def _valid_month(cls, value: str) -> str:
        try:
            date.fromisoformat(f"{value}-01")
        except ValueError as exc:
            raise ValueError("month must be a valid calendar month") from exc
        return value


class RejectIn(BaseModel):
    admin_notes: str = Field(min_length=1)


class BatchGenerateIn(BaseModel):
    request_ids: list[int] = Field(min_length=1, max_length=25)


class ApproveIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class HistoryOut(ORM):
    id: int
    from_status: str | None
    to_status: str
    actor_username: str | None
    note: str | None
    created_at: datetime


class NotificationOut(ORM):
    id: int
    kind: str
    category: str
    title: str
    message: str | None
    link: str | None
    is_read: bool
    created_at: datetime


class RegenerateIn(BaseModel):
    template_id: int | None = None
    letter_date: date | None = None
    admin_notes: str | None = None


class RequestOut(ORM):
    id: int
    request_number: str
    employee_id: int
    employee_name: str
    employee_term_id: int
    term_number: int
    letter_type: str
    status: RequestStatus
    admin_notes: str | None
    requested_at: datetime
    requested_template_id: int | None
    assigned_company_id: int | None
    assigned_company_name: str | None
    assigned_template_id: int | None
    assigned_template_name: str | None
    letter_date: date | None
    params: dict[str, Any] | None
    batch_id: str | None = None


class ValidationOut(BaseModel):
    valid: bool
    missing_fields: list[str]


class LetterOut(ORM):
    id: int
    letter_number: str
    request_id: int
    employee_id: int
    employee_name: str
    employee_term_id: int
    company_id: int
    company_name: str
    template_id: int
    template_name: str
    template_version: int
    letter_type: str
    letter_date: date
    generated_at: datetime
    status: LetterStatus
    supersedes_letter_id: int | None


class AuditOut(ORM):
    id: int
    user_id: int | None
    username: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    ip_address: str | None
    user_agent: str | None
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def category(self) -> str:
        return audit_catalog.describe(self.action)[0]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def label(self) -> str:
        return audit_catalog.describe(self.action)[1]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def attention(self) -> bool:
        return audit_catalog.describe(self.action)[2]
