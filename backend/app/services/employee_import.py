# ruff: noqa: E501 - operator-facing messages and the alias table are deliberately one line each
"""Bulk employee import from CSV or Excel.

Two steps, both stateless: **preview** reads the file and judges every row without saving anything; **import** reads the same file again,
applies the same rules and saves the rows that are valid. Nothing is saved for a row with an error, and a row is never half-saved.

Who may import: administrators (into a consultancy they choose) and consultancies (into their own list). Employee ID and company are
administrator-only fields everywhere in the app, so they are honoured only for administrators and ignored, with a note, for anyone else.
"""
import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Company, Employee, EmployeeTerm, OwnerType, Role, User

MAX_ROWS = 2000
EXTENSIONS = (".csv", ".xlsx")

# canonical key -> (label for the template header, accepted header spellings, normalised: lower case, letters and digits only)
FIELDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "full_name": ("full_name", ("fullname", "name", "employeename", "nameofemployee", "employee")),
    "employee_code": ("employee_code", ("employeecode", "employeeid", "empid", "empcode", "code", "staffid")),
    "email": ("email", ("email", "emailid", "emailaddress", "mail")),
    "phone": ("phone", ("phone", "mobile", "mobileno", "mobilenumber", "phonenumber", "contact", "contactnumber")),
    "gender": ("gender", ("gender", "sex")),
    "date_of_birth": ("date_of_birth", ("dateofbirth", "dob", "birthdate")),
    "address": ("address", ("address",)),
    "designation": ("designation", ("designation", "jobtitle", "title", "position", "role")),
    "department": ("department", ("department", "dept")),
    "employment_status": ("employment_status", ("employmentstatus", "status")),
    "joining_date": ("joining_date", ("joiningdate", "dateofjoining", "doj", "joindate", "startdate")),
    "leaving_date": ("leaving_date", ("leavingdate", "relievingdate", "dateofleaving", "lastworkingday", "lwd", "enddate", "exitdate")),
    "employment_type": ("employment_type", ("employmenttype", "jobtype", "type")),
    "salary": ("salary", ("salary", "ctc")),
    "company": ("company", ("company", "companyname", "employer")),
}
ADMIN_ONLY = {"employee_code", "company"}
TERM_KEYS = ("designation", "department", "joining_date", "leaving_date", "employment_type", "salary", "company", "employee_code")
LIMITS = {"full_name": 200, "employee_code": 64, "phone": 32, "designation": 200, "department": 200, "employment_status": 32, "employment_type": 32}
GENDERS = {"m": "Male", "male": "Male", "f": "Female", "female": "Female", "o": "Other", "other": "Other", "others": "Other"}
_EMAIL = TypeAdapter(EmailStr)
_DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y")


def _key(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


_ALIAS = {alias: field_ for field_, (_, aliases) in FIELDS.items() for alias in aliases}


# ------------------------------------------------------------------------------------------------ reading the file
@dataclass
class Parsed:
    rows: list[tuple[int, dict[str, Any]]]  # (row number in the file, canonical key -> raw cell)
    recognised: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)


def _cell(value: Any) -> Any:
    """Raw cell -> text, date, or None. Excel hands back numbers for phone numbers and IDs: keep them as digits, not 9.8e9."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    return text or None


def _read_csv(content: bytes) -> list[list[Any]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")  # what Excel's "CSV (Comma delimited)" writes on Windows
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delimiter = max((",", ";", "\t"), key=first.count)
    return [[_cell(c) for c in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def _read_xlsx(content: bytes) -> list[list[Any]]:
    from openpyxl import load_workbook  # noqa: PLC0415 - only needed for Excel files

    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = wb.worksheets[0]
        rows: list[list[Any]] = []
        for values in sheet.iter_rows(values_only=True):
            rows.append([_cell(c) for c in values])
            if len(rows) > MAX_ROWS + 50 and not any(rows[-1]):
                break
            if len(rows) > MAX_ROWS * 3:
                break
        wb.close()
        return rows
    except (zipfile.BadZipFile, KeyError, IndexError, ValueError, OSError) as exc:
        raise AppError(422, "INVALID_FILE", "That does not look like a valid .xlsx file. Save it as Excel Workbook (.xlsx) and try again.") from exc
    except Exception as exc:  # noqa: BLE001 - openpyxl raises its own error types for damaged files
        raise AppError(422, "INVALID_FILE", "That Excel file could not be read. Save it again as .xlsx, or use CSV.") from exc


def parse_upload(filename: str, content: bytes) -> Parsed:
    name = (filename or "").lower()
    if not name.endswith(EXTENSIONS):
        raise AppError(422, "INVALID_FILE", "Upload a .csv or .xlsx file. (Older .xls files: open in Excel and Save As .xlsx.)")
    if not content:
        raise AppError(422, "INVALID_FILE", "The file is empty.")
    table = _read_xlsx(content) if name.endswith(".xlsx") else _read_csv(content)

    header_at = next((i for i, row in enumerate(table) if any(c is not None for c in row)), None)
    if header_at is None:
        raise AppError(422, "INVALID_FILE", "The file has no rows.")
    columns: dict[int, str] = {}
    recognised: list[str] = []
    ignored: list[str] = []
    for i, raw in enumerate(table[header_at]):
        text = str(raw).strip() if raw is not None else ""
        if not text:
            continue
        target = _ALIAS.get(_key(text))
        if target and target not in columns.values():
            columns[i] = target
            recognised.append(text)
        else:
            ignored.append(text)
    if "full_name" not in columns.values():
        raise AppError(422, "MISSING_COLUMN", "The first row must be a header row that includes a 'full_name' (or 'Name') column. Download the template to see the layout.")

    rows: list[tuple[int, dict[str, Any]]] = []
    for offset, cells in enumerate(table[header_at + 1:], start=header_at + 2):
        if not any(c is not None for c in cells):
            continue  # blank line
        rows.append((offset, {key: (cells[i] if i < len(cells) else None) for i, key in columns.items()}))
        if len(rows) > MAX_ROWS:
            raise AppError(422, "TOO_MANY_ROWS", f"The file has more than {MAX_ROWS:,} rows. Split it into smaller files.")
    if not rows:
        raise AppError(422, "INVALID_FILE", "The file has a header row but no employees.")
    return Parsed(rows, recognised, ignored)


# ------------------------------------------------------------------------------------------------ judging each row
def _text(raw: Any) -> str | None:
    if raw is None:
        return None
    text = raw.isoformat() if isinstance(raw, date) else str(raw).strip()
    return text or None


def _date(raw: Any, label: str, errors: list[str]) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    errors.append(f"{label}: '{text}' is not a date. Use DD-MM-YYYY or YYYY-MM-DD.")
    return None


@dataclass
class RowResult:
    row: int
    status: str  # ok | warning | duplicate | error
    values: dict[str, Any]
    messages: list[str]
    company_id: int | None = None

    def public(self) -> dict[str, Any]:
        return {"row": self.row, "status": self.status, "values": self.values, "messages": self.messages}


class _Seen:
    """What already exists (in this owner's list, then earlier in the file) to spot repeats."""

    def __init__(self) -> None:
        self.codes: set[str] = set()
        self.emails: set[str] = set()
        self.name_dob: set[tuple[str, date]] = set()
        self.name_phone: set[tuple[str, str]] = set()

    def clash(self, v: dict[str, Any], dob: date | None) -> str | None:
        if v.get("employee_code") and v["employee_code"].lower() in self.codes:
            return f"Employee ID {v['employee_code']} is already used."
        if v.get("email") and v["email"].lower() in self.emails:
            return f"The email {v['email']} already belongs to an employee in this list."
        if dob and (v["full_name"].lower(), dob) in self.name_dob:
            return "Same name and date of birth as an employee in this list."
        if v.get("phone") and (v["full_name"].lower(), v["phone"]) in self.name_phone:
            return "Same name and phone number as an employee in this list."
        return None

    def add(self, v: dict[str, Any], dob: date | None) -> None:
        if v.get("employee_code"):
            self.codes.add(v["employee_code"].lower())
        if v.get("email"):
            self.emails.add(v["email"].lower())
        if dob:
            self.name_dob.add((v["full_name"].lower(), dob))
        if v.get("phone"):
            self.name_phone.add((v["full_name"].lower(), v["phone"]))


def _judge(raw: dict[str, Any], is_admin: bool, companies: dict[str, int], seen: _Seen, duplicates: str, number: int) -> RowResult:
    errors: list[str] = []
    notes: list[str] = []
    v: dict[str, Any] = {}

    for key in ("full_name", "employee_code", "phone", "designation", "department", "employment_type", "address"):
        v[key] = _text(raw.get(key))
    for key, limit in LIMITS.items():
        if v.get(key) and len(v[key]) > limit:
            errors.append(f"{FIELDS[key][0]} is longer than {limit} characters.")
    if not v["full_name"]:
        errors.append("full_name is required.")

    email = _text(raw.get("email"))
    v["email"] = None
    if email:
        try:
            v["email"] = str(_EMAIL.validate_python(email))
        except ValidationError:
            errors.append(f"email: '{email}' is not a valid email address.")

    gender = _text(raw.get("gender"))
    v["gender"] = None
    if gender:
        v["gender"] = GENDERS.get(gender.lower())
        if v["gender"] is None:
            errors.append(f"gender: '{gender}' is not recognised. Use Male, Female or Other.")

    status = _text(raw.get("employment_status"))
    v["employment_status"] = re.sub(r"\s+", "_", status.upper()) if status else "ACTIVE"
    if len(v["employment_status"]) > LIMITS["employment_status"]:
        errors.append("employment_status is too long.")

    dob = _date(raw.get("date_of_birth"), "date_of_birth", errors)
    joining = _date(raw.get("joining_date"), "joining_date", errors)
    leaving = _date(raw.get("leaving_date"), "leaving_date", errors)
    if dob and dob > date.today():
        errors.append("date_of_birth is in the future.")
    if joining and leaving and leaving < joining:
        errors.append("leaving_date is before joining_date.")
    v["date_of_birth"], v["joining_date"], v["leaving_date"] = (d.isoformat() if d else None for d in (dob, joining, leaving))

    salary = _text(raw.get("salary"))
    v["salary"] = None
    if salary:
        cleaned = re.sub(r"(?i)rs\.?|inr|₹|,|\s", "", salary)
        try:
            amount = Decimal(cleaned)
            if amount < 0 or amount >= Decimal(10) ** 12:
                raise InvalidOperation
            v["salary"] = str(amount.quantize(Decimal("0.01")))
        except InvalidOperation:
            errors.append(f"salary: '{salary}' is not a valid amount.")

    company = _text(raw.get("company"))
    company_id: int | None = None
    v["company"] = None
    if not is_admin:
        if v["employee_code"]:
            notes.append("Employee ID was ignored: only an administrator can set it.")
        if company:
            notes.append("Company was ignored: only an administrator can set it.")
        v["employee_code"] = None
    elif company:
        company_id = companies.get(company.lower())
        if company_id is None:
            errors.append(f"company: '{company}' is not an active company. Use the name or code exactly as in the Companies page.")
        else:
            v["company"] = company

    if errors:
        return RowResult(number, "error", v, errors)
    clash = seen.clash(v, dob)
    if clash:
        if duplicates == "skip":
            return RowResult(number, "duplicate", v, [clash + " Skipped."])
        notes.append(clash + " Imported anyway.")
    seen.add(v, dob)
    return RowResult(number, "warning" if notes else "ok", v, notes, company_id)


def judge_rows(db: Session, actor: User, parsed: Parsed, owner_consultancy_id: int, duplicates: str = "skip") -> list[RowResult]:
    is_admin = actor.role == Role.ADMIN
    companies: dict[str, int] = {}
    if is_admin:
        for cid, name, code in db.execute(select(Company.id, Company.name, Company.code).where(Company.is_active.is_(True))):
            companies[name.lower()] = cid
            if code:
                companies.setdefault(code.lower(), cid)
    seen = _Seen()
    for ecode, email, name, dob, phone in db.execute(
        select(Employee.employee_code, Employee.email, Employee.full_name, Employee.date_of_birth, Employee.phone)
        .where(Employee.consultancy_id == owner_consultancy_id)
    ):
        seen.add({"employee_code": ecode, "email": email, "phone": phone, "full_name": name or ""}, dob)
    return [_judge(raw, is_admin, companies, seen, duplicates, number) for number, raw in parsed.rows]


def counts(results: list[RowResult]) -> dict[str, int]:
    out = {"total": len(results), "ok": 0, "warning": 0, "duplicate": 0, "error": 0}
    for r in results:
        out[r.status] += 1
    out["importable"] = out["ok"] + out["warning"]
    return out


# ------------------------------------------------------------------------------------------------ saving
def save(db: Session, actor: User, results: list[RowResult], owner_consultancy_id: int) -> list[Employee]:
    """Create an employee (and a first employment term when any job detail was given) for every importable row. Caller commits."""
    created: list[Employee] = []
    for r in results:
        if r.status not in ("ok", "warning"):
            continue
        v = r.values
        emp = Employee(
            employee_code=v["employee_code"], full_name=v["full_name"], email=v["email"], phone=v["phone"], gender=v["gender"],
            date_of_birth=date.fromisoformat(v["date_of_birth"]) if v["date_of_birth"] else None, address=v["address"],
            designation=v["designation"], department=v["department"], employment_status=v["employment_status"],
            owner_type=OwnerType.CONSULTANCY, consultancy_id=owner_consultancy_id,
        )
        db.add(emp)
        db.flush()
        if any(v.get(k) for k in TERM_KEYS):
            db.add(EmployeeTerm(
                employee_id=emp.id, term_number=1, company_id=r.company_id, employee_code=v["employee_code"], designation=v["designation"],
                department=v["department"], employment_type=v["employment_type"], status=v["employment_status"],
                joining_date=date.fromisoformat(v["joining_date"]) if v["joining_date"] else None,
                leaving_date=date.fromisoformat(v["leaving_date"]) if v["leaving_date"] else None,
                salary=Decimal(v["salary"]) if v["salary"] else None,
            ))
        created.append(emp)
    return created


# ------------------------------------------------------------------------------------------------ the downloadable template
def template_rows(is_admin: bool) -> tuple[list[str], list[list[str]]]:
    keys = [k for k in FIELDS if is_admin or k not in ADMIN_ONLY]
    examples = {
        "full_name": ("Asha Rao", "Ravi Kumar"), "employee_code": ("EMP-001", "EMP-002"), "email": ("asha@example.org", "ravi@example.org"),
        "phone": ("9876543210", "9123456780"), "gender": ("Female", "Male"), "date_of_birth": ("14-03-1995", "02-11-1992"),
        "address": ("12 MG Road, Hyderabad", "45 Park Street, Kolkata"), "designation": ("Software Engineer", "Accountant"),
        "department": ("Engineering", "Finance"), "employment_status": ("ACTIVE", "ACTIVE"), "joining_date": ("01-06-2022", "15-01-2021"),
        "leaving_date": ("", "30-04-2024"), "employment_type": ("Full time", "Full time"), "salary": ("45000", "38000"),
        "company": ("", ""),
    }
    return [FIELDS[k][0] for k in keys], [[examples[k][i] for k in keys] for i in range(2)]
