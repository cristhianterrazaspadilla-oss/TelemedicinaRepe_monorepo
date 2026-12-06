"""Stateless references to verified topics within one authenticated scope."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import digest

from jose import JWTError, jwt
from pydantic import ValidationError

from app.core.config import settings

from .schemas import QueryContext


def _key(scope: tuple) -> bytes:
    return digest(settings.JWT_SECRET_KEY.encode(), repr(("cu37-contexto-v1", *scope)).encode(), sha256)


def read_context(token: str | None, scope: tuple) -> tuple[tuple[str, ...], QueryContext | None]:
    if not token:
        return (), None
    try:
        claims = jwt.decode(token, _key(scope), algorithms=["HS256"], options={"require_exp": True})
        query = QueryContext.model_validate(claims["consulta"]) if claims.get("consulta") else None
        return tuple(claims["temas"]), query
    except (JWTError, ValidationError, KeyError, TypeError):
        return (), None


def sign_topics(topics: tuple[str, ...], scope: tuple, query: QueryContext | None = None) -> str | None:
    if not topics and not query:
        return None
    return jwt.encode(
        {"temas": list(topics[:3]), "consulta": query.model_dump(mode="json") if query else None,
         "exp": datetime.now(timezone.utc) + timedelta(minutes=30)},
        _key(scope), algorithm="HS256",
    )


def read_topics(token: str | None, scope: tuple) -> tuple[str, ...]:
    return read_context(token, scope)[0]
