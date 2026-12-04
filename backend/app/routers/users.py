from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import generate_temp_password, hash_password, validate_password_strength
from app.database.session import get_db
from app.models import AuditLog, Consultancy, Employee, Role, User
from app.routers.deps import require_admin
from app.schemas.schemas import UserCreate, UserOut, UserPatch
from app.services import audit, audit_catalog
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api/users", tags=["users"])

SORTS: dict[str, ColumnElement[Any]] = {
    "newest": User.id.desc(), "oldest": User.id.asc(), "username": User.username.asc(),
    "last_login": User.last_login_at.desc().nulls_last(),
}
ACCOUNT_EVENTS = ("USER_CREATED", "USERNAME_CHANGED", "ROLE_CHANGED", "ACCOUNT_ENABLED", "ACCOUNT_DISABLED", "PASSWORD_RESET",
                  "PASSWORD_CHANGED", "SESSIONS_REVOKED")


def revoke_sessions(user: User) -> None:
    """End every sign-in of this account: tokens carry the version they were issued under, so bumping it invalidates them all."""
    user.token_version = (user.token_version or 0) + 1


def create_user_account(db: Session, username: str, role: Role, password: str | None) -> tuple[User, str | None]:
    username = username.lower()
    if db.execute(select(User.id).where(User.username == username)).first():
        raise AppError(409, "USERNAME_TAKEN", "That username is already in use.")
    temp = None
    if password:
        problems = validate_password_strength(password)
        if problems:
            raise AppError(422, "WEAK_PASSWORD", "Password does not meet requirements.", problems)
    else:
        password = temp = generate_temp_password()
    user = User(username=username, password_hash=hash_password(password), role=role, must_change_password=True)
    db.add(user)
    db.flush()
    return user, temp


def _profiles(db: Session, users: list[int]) -> dict[int, dict[str, Any]]:
    """The employee / consultancy profile behind each login (one query each, not one per row)."""
    out: dict[int, dict[str, Any]] = {}
    emps = select(Employee.user_id, Employee.id, Employee.full_name, Employee.employee_code).where(Employee.user_id.in_(users))
    for e in db.execute(emps):
        out[e.user_id] = {"kind": "employee", "id": e.id, "name": e.full_name, "code": e.employee_code}
    cons = select(Consultancy.user_id, Consultancy.id, Consultancy.name, Consultancy.code).where(Consultancy.user_id.in_(users))
    for c in db.execute(cons):
        out[c.user_id] = {"kind": "consultancy", "id": c.id, "name": c.name, "code": c.code}
    return out


@router.get("")
def list_users(
    q: str | None = None, role: Role | None = None, is_active: bool | None = None, pending: bool = False,
    never_signed_in: bool = False, sort: str = "newest", page: PageParams = Depends(),
    db: Session = Depends(get_db), _: User = Depends(require_admin),
) -> dict:
    if sort not in SORTS:
        raise AppError(422, "VALIDATION_ERROR", f"sort must be one of {', '.join(SORTS)}.")
    stmt = select(User).order_by(SORTS[sort], User.id.desc())
    if q:
        stmt = stmt.where(User.username.ilike(f"%{q.lower()}%"))
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if pending:  # created (or reset) but the person has not yet replaced the temporary password
        stmt = stmt.where(User.must_change_password.is_(True), User.is_active.is_(True))
    if never_signed_in:
        stmt = stmt.where(User.last_login_at.is_(None))
    result = paginate(db, stmt, page, UserOut)
    profiles = _profiles(db, [u["id"] for u in result["items"]])
    for item in result["items"]:
        item["profile"] = profiles.get(item["id"])
    return result


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    def n(*where: Any) -> int:
        return db.scalar(select(func.count(User.id)).where(*where)) or 0

    return {
        "total": n(), "active": n(User.is_active.is_(True)), "disabled": n(User.is_active.is_(False)),
        "admins": n(User.role == Role.ADMIN, User.is_active.is_(True)), "individuals": n(User.role == Role.USER),
        "consultancies": n(User.role == Role.CONSULTANCY),
        "pending": n(User.must_change_password.is_(True), User.is_active.is_(True)), "never_signed_in": n(User.last_login_at.is_(None)),
    }


@router.get("/{user_id}")
def get_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict:
    """One account with its linked profile, recent activity and the history of changes made to it."""
    user = db.get(User, user_id)
    if user is None:
        raise AppError(404, "NOT_FOUND", "User not found.")
    since = datetime.now(UTC) - timedelta(days=30)

    def entry(a: AuditLog) -> dict[str, Any]:
        return {"id": a.id, "action": a.action, "label": audit_catalog.describe(a.action)[1], "created_at": a.created_at.isoformat(),
                "entity_type": a.entity_type, "entity_id": a.entity_id, "actor": a.username}

    recent = db.execute(select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.id.desc()).limit(6)).unique().scalars()
    events = db.execute(
        select(AuditLog).where(AuditLog.entity_type == "user", AuditLog.entity_id == str(user.id), AuditLog.action.in_(ACCOUNT_EVENTS))
        .order_by(AuditLog.id.desc()).limit(8)
    ).unique().scalars()
    signins = db.scalar(
        select(func.count(AuditLog.id)).where(AuditLog.user_id == user.id, AuditLog.action == "LOGIN", AuditLog.created_at >= since)
    ) or 0
    # Failed attempts carry no account, only the name that was tried.
    attempts = db.execute(
        select(AuditLog.new_values).where(AuditLog.action == "LOGIN_FAILED", AuditLog.created_at >= since)
        .order_by(AuditLog.id.desc()).limit(1000)
    ).scalars()
    failed = sum(1 for v in attempts if isinstance(v, dict) and v.get("username") == user.username)
    return UserOut.model_validate(user).model_dump(mode="json") | {
        "is_self": user.id == admin.id,
        "profile": _profiles(db, [user.id]).get(user.id),
        "signins_30d": signins, "failed_signins_30d": failed,
        "recent_activity": [entry(a) for a in recent], "account_events": [entry(a) for a in events],
    }


@router.post("", status_code=201)
def create_user(
    body: UserCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    user, temp = create_user_account(db, body.username, Role(body.role), body.password)
    audit.log(db, request, admin, "USER_CREATED", "user", user.id, new={"username": user.username, "role": user.role})
    db.commit()
    return {"user": UserOut.model_validate(user).model_dump(mode="json"),
            "credentials": {"username": user.username, "temporary_password": temp}}


@router.patch("/{user_id}")
def patch_user(
    user_id: int, body: UserPatch, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise AppError(404, "NOT_FOUND", "User not found.")
    me = user.id == admin.id
    if me and body.reset_password:
        raise AppError(400, "CANNOT_RESET_OWN_PASSWORD", "Use Change password to change your own password.")
    if me and body.revoke_sessions:
        raise AppError(400, "CANNOT_REVOKE_OWN_SESSIONS", "Sign out from the profile menu to end your own session.")
    temp = None
    revoke = False
    if body.username is not None and body.username.lower() != user.username:
        new_name = body.username.lower()
        if db.execute(select(User.id).where(User.username == new_name, User.id != user.id)).first():
            raise AppError(409, "USERNAME_TAKEN", "That username is already in use.")
        audit.log(db, request, admin, "USERNAME_CHANGED", "user", user.id, old={"username": user.username}, new={"username": new_name})
        user.username = new_name
    if body.role is not None and Role(body.role) != user.role:
        if user.role == Role.CONSULTANCY:
            raise AppError(409, "ROLE_LOCKED", "A consultancy login's role cannot be changed.")
        if me:
            raise AppError(400, "CANNOT_CHANGE_OWN_ROLE", "You cannot change your own role.")
        if Role(body.role) == Role.ADMIN and db.execute(select(Employee.id).where(Employee.user_id == user.id)).first():
            raise AppError(409, "ROLE_CONFLICT", "This user owns an employee profile and cannot become an admin.")
        audit.log(db, request, admin, "ROLE_CHANGED", "user", user.id, old={"role": user.role}, new={"role": body.role})
        user.role = Role(body.role)
        revoke = True  # their old sign-ins were issued for the previous role
    if body.is_active is not None and body.is_active != user.is_active:
        if me and not body.is_active:
            raise AppError(400, "CANNOT_DISABLE_SELF", "You cannot disable your own account.")
        user.is_active = body.is_active
        if user.role == Role.CONSULTANCY:  # keep the consultancy record in step with its login
            c = db.execute(select(Consultancy).where(Consultancy.user_id == user.id)).scalar_one_or_none()
            if c is not None:
                c.is_active = body.is_active
        if not body.is_active:
            revoke = True
        audit.log(db, request, admin, "ACCOUNT_ENABLED" if body.is_active else "ACCOUNT_DISABLED", "user", user.id)
    if body.reset_password:
        temp = generate_temp_password()
        user.password_hash = hash_password(temp)
        user.must_change_password = True
        revoke = True  # a reset usually means the old password may be known to someone else
        audit.log(db, request, admin, "PASSWORD_RESET", "user", user.id)
    if body.revoke_sessions:
        revoke = True
        audit.log(db, request, admin, "SESSIONS_REVOKED", "user", user.id)
    if revoke:
        revoke_sessions(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "CONFLICT", "Could not update user.") from exc
    return {"user": UserOut.model_validate(user).model_dump(mode="json"),
            "credentials": {"username": user.username, "temporary_password": temp} if temp else None}
