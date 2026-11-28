import hashlib
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from pwdlib import PasswordHash
from app.core.config import settings

password_hash = PasswordHash.recommended()
ALGORITHM = "HS256"


def hash_password(value: str) -> str:
    return password_hash.hash(value)


def verify_password(value: str, hashed: str) -> bool:
    try:
        return password_hash.verify(value, hashed)
    except Exception:
        return False


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_access_token(admin_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(admin_id), "exp": exp, "type": "access"}, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
        if data.get("type") != "access":
            raise ValueError("Wrong token type")
        return int(data["sub"])
    except (JWTError, KeyError, ValueError) as exc:
        raise ValueError("Invalid access token") from exc
