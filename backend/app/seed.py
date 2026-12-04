"""Development / first-run seed.

    python -m app.seed [--admin-only] [--demo] [--templates-dir ../legacy_templates]

Imports the legacy companies and DOCX templates, creates the admin account (and optional demo users).
With ``--admin-only`` it creates just the admin account (use it on a clean production install, then add your own companies
and templates in the app).
Passwords come from SEED_ADMIN_PASSWORD / SEED_DEMO_PASSWORD; if unset a random one is generated and
printed once. There are no built-in default passwords.
"""
import argparse
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import generate_temp_password, hash_password
from app.database.session import session_factory
from app.document_engine.context import SYSTEM_FIELDS, canonical
from app.document_engine.replacer import find_placeholders
from app.models import Company, Consultancy, Employee, EmployeeTerm, LetterTemplate, OwnerType, Role, User
from app.services import storage

LEGACY_COMPANIES = {
    "csa_software": ("CSA Software Pvt Ltd", "CSA"),
    "charvith_software": ("Charvith Software", "CHARVITH"),
    "vividone": ("VividOne", "VIVIDONE"),
    "janathaa_medial_services": ("Janathaa Medial Services", "JANATHAA"),
    "seaone_software": ("Seaone Software", "SEAONE"),
    "dinam_technologies": ("Dinam Technologies", "DINAM"),
    "gysbox_teamworkes": ("GYSBOX Teamworks", "GYSBOX"),
    "khushvika_services": ("Khushvika Services", "KHUSHVIKA"),
}


def letter_type_for(filename: str) -> str | None:
    n = filename.lower()
    if "internship" in n and "offer" in n:
        return "Internship Offer Letter"
    if "internship" in n and "cert" in n:
        return "Internship Certificate"
    for key, label in (
        ("offer", "Offer Letter"), ("appointment", "Appointment Letter"), ("hike", "Hike Letter"),
        ("experience", "Experience Letter"), ("relieving", "Relieving Letter"),
        ("recommendation", "Recommendation Letter"), ("payslip", "Payslip"),
    ):
        if key in n:
            return label
    return None


def _user(db: Session, username: str, role: Role, password: str | None) -> tuple[User, str | None]:
    existing = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if existing:
        return existing, None
    generated = None
    if not password:
        password = generated = generate_temp_password()
    u = User(username=username, password_hash=hash_password(password), role=role, must_change_password=False)
    db.add(u)
    db.flush()
    return u, generated


def seed(templates_dir: Path, demo: bool, admin_only: bool = False) -> None:
    with session_factory()() as db:
        admin, gen = _user(db, "admin", Role.ADMIN, os.getenv("SEED_ADMIN_PASSWORD"))
        if gen:
            print(f"Created admin  username=admin  password={gen}   (shown once; change after first login)")
        if admin_only:
            db.commit()
            print("Admin account is ready. No companies or templates were imported (--admin-only).")
            return

        companies: dict[str, Company] = {}
        for folder, (name, code) in LEGACY_COMPANIES.items():
            c = db.execute(select(Company).where(Company.code == code)).scalar_one_or_none()
            if c is None:
                c = Company(name=name, code=code, legal_name=name, country="India")
                db.add(c)
                db.flush()
            companies[folder] = c

        imported = 0
        for folder, company in companies.items():
            for f in sorted((templates_dir / folder).glob("*.docx")) if (templates_dir / folder).is_dir() else []:
                ltype = letter_type_for(f.name)
                if not ltype:
                    continue
                if db.execute(select(LetterTemplate.id).where(
                    LetterTemplate.company_id == company.id, LetterTemplate.letter_type == ltype
                )).first():
                    continue  # one imported template per company/type; further versions via the admin UI
                data = f.read_bytes()
                storage.validate_docx_upload(f.name, data)
                rel = storage.save_template(data)
                fields = sorted({canonical(p) for p in find_placeholders(storage.safe_path(rel))} - SYSTEM_FIELDS)
                db.add(LetterTemplate(name=ltype, letter_type=ltype, company_id=company.id, file_path=rel,
                                      version=1, description=f"Imported from legacy template {f.name}",
                                      required_fields=fields))
                imported += 1
        print(f"Companies: {len(companies)}, templates imported: {imported}")

        if demo:
            cu, gen_c = _user(db, "demo_consultancy", Role.CONSULTANCY, os.getenv("SEED_DEMO_PASSWORD"))
            if not db.execute(select(Consultancy).where(Consultancy.user_id == cu.id)).scalar_one_or_none():
                db.add(Consultancy(name="Demo Consultancy", code="DEMO", user_id=cu.id, contact_name="Demo Contact"))
            du, gen_u = _user(db, "demo_user", Role.USER, os.getenv("SEED_DEMO_PASSWORD"))
            if not db.execute(select(Employee).where(Employee.user_id == du.id)).first():
                emp = Employee(full_name="Demo Employee", gender="Male", designation="Developer", department="Engineering",
                               owner_type=OwnerType.USER, user_id=du.id)
                db.add(emp)
                db.flush()
                db.add(EmployeeTerm(employee_id=emp.id, term_number=1, company_id=companies["vividone"].id,
                                    employee_code="DEMO001", designation="Developer", department="Engineering"))
            for label, g in (("demo_consultancy", gen_c), ("demo_user", gen_u)):
                if g:
                    print(f"Created {label}  password={g}   (development only)")
        db.commit()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--admin-only", action="store_true", help="create only the admin account (no legacy companies or templates)")
    ap.add_argument("--templates-dir", default="../legacy_templates")
    args = ap.parse_args()
    seed(Path(args.templates_dir), args.demo, args.admin_only)
