"""Stateless references to verified topics within one authenticated scope."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import digest

from jose import JWTError, jwt

from app.core.config import settings


def _key(scope: tuple) -> bytes:
    return digest(settings.JWT_SECRET_KEY.encode(), repr(("cu37-contexto-v1", *scope)).encode(), sha256)


def read_topics(token: str | None, scope: tuple) -> tuple[str, ...]:
    if not token:
        return ()
    try:
        claims = jwt.decode(token, _key(scope), algorithms=["HS256"], options={"require_exp": True})
    except JWTError:
        return ()
    return tuple(claims["temas"])


def sign_topics(topics: tuple[str, ...], scope: tuple) -> str | None:
    if not topics:
        return None
    return jwt.encode(
        {"temas": list(topics[:3]), "exp": datetime.now(timezone.utc) + timedelta(minutes=30)},
        _key(scope), algorithm="HS256",
    )
