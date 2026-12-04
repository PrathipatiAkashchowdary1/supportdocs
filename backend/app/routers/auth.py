from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import create_access_token, hash_password, validate_password_strength, verify_password
from app.database.session import get_db
from app.middleware.security import check_login_rate
from app.models import User
from app.routers.deps import current_user_allow_pw_change
from app.schemas.schemas import ChangePasswordIn, LoginIn, UserOut
from app.services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)) -> dict:
    check_login_rate(request)
    username = body.username.strip().lower()
    user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    ok = verify_password(user.password_hash if user else None, body.password)
    if user is None or not ok:
        audit.log(db, request, None, "LOGIN_FAILED", "user", None, new={"username": username[:64]})
        db.commit()
        raise AppError(401, "INVALID_CREDENTIALS", "Invalid username or password.")
    if not user.is_active:
        audit.log(db, request, user, "LOGIN_BLOCKED_DISABLED", "user", user.id)
        db.commit()
        raise AppError(403, "ACCOUNT_DISABLED", "This account has been disabled.")
    user.last_login_at = datetime.now(UTC)
    audit.log(db, request, user, "LOGIN", "user", user.id)
    db.commit()
    return {
        "access_token": create_access_token(user.id, user.role.value, version=user.token_version or 0),
        "token_type": "bearer",
        "user": UserOut.model_validate(user).model_dump(mode="json"),
    }


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user_allow_pw_change)) -> User:
    return user


@router.post("/change-password")
def change_password(
    body: ChangePasswordIn, request: Request, user: User = Depends(current_user_allow_pw_change),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(user.password_hash, body.current_password):
        raise AppError(400, "INVALID_CURRENT_PASSWORD", "Current password is incorrect.")
    problems = validate_password_strength(body.new_password)
    if problems:
        raise AppError(422, "WEAK_PASSWORD", "Password does not meet requirements.", problems)
    if body.new_password == body.current_password:
        raise AppError(422, "WEAK_PASSWORD", "New password must differ from the current password.")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    audit.log(db, request, user, "PASSWORD_CHANGED", "user", user.id)
    db.commit()
    return {"success": True}


@router.post("/logout")
def logout(request: Request, user: User = Depends(current_user_allow_pw_change), db: Session = Depends(get_db)) -> dict:
    # Tokens are stateless and short-lived; the client discards the token. Logout is audited.
    audit.log(db, request, user, "LOGOUT", "user", user.id)
    db.commit()
    return {"success": True}
