import hashlib
import secrets
import uuid
from datetime import timedelta

import bcrypt
import jwt

from app.core.config import settings
from app.utils.timeutils import utcnow


def hash_password(password: str) -> str:
    # bcrypt only uses the first 72 bytes; we pre-hash with SHA-256 to support long passphrases safely.
    digest = hashlib.sha256(password.encode("utf-8")).hexdigest().encode("ascii")
    return bcrypt.hashpw(digest, bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    digest = hashlib.sha256(password.encode("utf-8")).hexdigest().encode("ascii")
    try:
        return bcrypt.checkpw(digest, password_hash.encode("ascii"))
    except ValueError:
        return False


def _encode(payload: dict) -> str:
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(user_id: int, org_id: int | None) -> str:
    now = utcnow()
    return _encode({
        "sub": str(user_id),
        "org": org_id,
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "jti": uuid.uuid4().hex,
    })


def create_refresh_token(user_id: int, org_id: int | None) -> str:
    now = utcnow()
    return _encode({
        "sub": str(user_id),
        "org": org_id,
        "typ": "refresh",
        "iat": now,
        "exp": now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        "jti": uuid.uuid4().hex,
    })


def decode_token(token: str, expected_type: str) -> dict:
    """Raises jwt.PyJWTError subclasses on any problem."""
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("typ") != expected_type:
        raise jwt.InvalidTokenError("Wrong token type")
    return payload


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
