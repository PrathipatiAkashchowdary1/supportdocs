import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import Role, User

_bearer = HTTPBearer(auto_error=False)


def _load_user(creds: HTTPAuthorizationCredentials | None, db: Session) -> User:
    if creds is None:
        raise AppError(401, "NOT_AUTHENTICATED", "Authentication required.")
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "TOKEN_EXPIRED", "Session expired. Please sign in again.") from exc
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AppError(401, "INVALID_TOKEN", "Invalid authentication token.") from exc
    # Role always comes from the database, never from the token or the client.
    user = db.get(User, user_id)
    if user is None:
        raise AppError(401, "INVALID_TOKEN", "Invalid authentication token.")
    if int(payload.get("ver", 0)) != (user.token_version or 0):
        raise AppError(401, "SESSION_ENDED", "Your session was ended. Please sign in again.")
    if not user.is_active:
        raise AppError(403, "ACCOUNT_DISABLED", "This account has been disabled.")
    return user


def current_user_allow_pw_change(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    return _load_user(creds, db)


def current_user(user: User = Depends(current_user_allow_pw_change)) -> User:
    if user.must_change_password:
        raise AppError(403, "PASSWORD_CHANGE_REQUIRED", "You must change your password before continuing.")
    return user


def require_roles(*roles: Role):  # type: ignore[no-untyped-def]
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise AppError(403, "FORBIDDEN", "You do not have permission to perform this action.")
        return user

    return dep


require_admin = require_roles(Role.ADMIN)


def client_request(request: Request) -> Request:
    return request
