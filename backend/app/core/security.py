import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id by default
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-ish time: always performs a hash verification, even for unknown users."""
    try:
        ok = _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return ok and password_hash is not None


def generate_temp_password() -> str:
    return secrets.token_urlsafe(12)


def validate_password_strength(password: str) -> list[str]:
    problems = []
    if len(password) < 10:
        problems.append("must be at least 10 characters")
    if not any(c.isalpha() for c in password):
        problems.append("must contain a letter")
    if not any(c.isdigit() for c in password):
        problems.append("must contain a digit")
    return problems


def create_access_token(user_id: int, role: str, expires_delta: timedelta | None = None, version: int = 0) -> str:
    """``version`` is the account's session version; bumping it on the account invalidates every token issued before."""
    s = get_settings()
    exp = datetime.now(UTC) + (expires_delta or timedelta(minutes=s.jwt_access_token_expire_minutes))
    payload = {"sub": str(user_id), "role": role, "ver": version, "exp": exp, "iat": datetime.now(UTC)}
    return jwt.encode(payload, s.jwt_secret_key, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    s = get_settings()
    return jwt.decode(token, s.jwt_secret_key, algorithms=[s.jwt_algorithm])
