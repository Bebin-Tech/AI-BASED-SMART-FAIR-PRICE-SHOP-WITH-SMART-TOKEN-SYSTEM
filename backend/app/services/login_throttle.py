from hmac import digest
from ipaddress import ip_address
from os import getenv
from secrets import randbelow
from time import time

from fastapi import HTTPException, Request
from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.login_throttle import LoginThrottle

WINDOW_SECONDS = 300
ATTEMPT_LIMIT = 10


def client_key(request: Request) -> str:
    # Vercel sets this header at its edge. Local and other hosts use the ASGI peer.
    forwarded = request.headers.get("x-vercel-forwarded-for") if getenv("VERCEL") == "1" else None
    peer = request.client.host if request.client else "unknown"
    if forwarded:
        try:
            return str(ip_address(forwarded))
        except ValueError:
            pass
    return peer


def reserve_attempt(db: Session, secret: str, identity: str, *, bucket: str = "login", limit: int = ATTEMPT_LIMIT) -> None:
    now = int(time())
    window = now // WINDOW_SECONDS
    account_key = digest(secret.encode(), f"{bucket}-throttle:{identity}".encode(), "sha256").hex()
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert

    statement = insert(LoginThrottle).values(account_key=account_key, window=window, attempts=1)
    statement = statement.on_conflict_do_update(
        index_elements=[LoginThrottle.account_key],
        set_={
            "window": window,
            "attempts": case((LoginThrottle.window == window, LoginThrottle.attempts + 1), else_=1),
        },
        where=or_(LoginThrottle.window < window, (LoginThrottle.window == window) &
                  (LoginThrottle.attempts < limit)),
    ).returning(LoginThrottle.account_key)
    accepted = db.scalar(statement)
    db.commit()
    if accepted is None:
        raise HTTPException(429, "Too many authentication requests", headers={
            "Retry-After": str(WINDOW_SECONDS - now % WINDOW_SECONDS), "Cache-Control": "no-store",
        })

    if randbelow(32) == 0:
        stale = select(LoginThrottle.account_key).where(LoginThrottle.window < window - 12).limit(256)
        db.execute(delete(LoginThrottle).where(
            LoginThrottle.account_key.in_(stale), LoginThrottle.window < window - 12,
        ).execution_options(synchronize_session=False))
        db.commit()
