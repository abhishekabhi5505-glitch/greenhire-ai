"""Password hashing and session tokens."""
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_hasher = PasswordHash.recommended()  # argon2id


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return _hasher.verify(password, hashed)
    except Exception:  # noqa: BLE001  malformed hash
        return False


def create_access_token(user_id: uuid.UUID) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=s.access_token_minutes),
               "iss": "greenhire", "typ": "access"}
    return jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm=s.jwt_algorithm)


class TokenError(Exception):
    pass


def decode_access_token(token: str) -> dict:
    """Accepts our own tokens, or Supabase tokens when Supabase is configured."""
    s = get_settings()
    try:
        return {"provider": "local", **jwt.decode(token, s.jwt_secret.get_secret_value(),
                                                   algorithms=[s.jwt_algorithm], issuer="greenhire")}
    except jwt.PyJWTError as local_err:
        if s.supabase_jwt_secret and s.supabase_jwt_secret.get_secret_value():
            try:
                claims = jwt.decode(token, s.supabase_jwt_secret.get_secret_value(), algorithms=["HS256"],
                                    audience="authenticated")
                return {"provider": "supabase", **claims}
            except jwt.PyJWTError as sb_err:
                raise TokenError(str(sb_err)) from sb_err
        raise TokenError(str(local_err)) from local_err
