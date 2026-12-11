from hmac import digest
from secrets import randbelow
from time import time

from fastapi import HTTPException
from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.login_throttle import LoginThrottle

WINDOW_SECONDS = 300
ATTEMPT_LIMIT = 10


def reserve_attempt(db: Session, secret: str, email: str) -> None:
    now = int(time())
    window = now // WINDOW_SECONDS
    account_key = digest(secret.encode(), b"login-throttle:" + email.encode(), "sha256").hex()
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert

    statement = insert(LoginThrottle).values(account_key=account_key, window=window, attempts=1)
    statement = statement.on_conflict_do_update(
        index_elements=[LoginThrottle.account_key],
        set_={
            "window": window,
            "attempts": case((LoginThrottle.window == window, LoginThrottle.attempts + 1), else_=1),
        },
        where=or_(LoginThrottle.window < window, (LoginThrottle.window == window) &
                  (LoginThrottle.attempts < ATTEMPT_LIMIT)),
    ).returning(LoginThrottle.account_key)
    accepted = db.scalar(statement)
    db.commit()
    if accepted is None:
        raise HTTPException(429, "Too many sign-in attempts", headers={
            "Retry-After": str(WINDOW_SECONDS - now % WINDOW_SECONDS), "Cache-Control": "no-store",
        })

    if randbelow(32) == 0:
        stale = select(LoginThrottle.account_key).where(LoginThrottle.window < window - 12).limit(256)
        db.execute(delete(LoginThrottle).where(
            LoginThrottle.account_key.in_(stale), LoginThrottle.window < window - 12,
        ).execution_options(synchronize_session=False))
        db.commit()
