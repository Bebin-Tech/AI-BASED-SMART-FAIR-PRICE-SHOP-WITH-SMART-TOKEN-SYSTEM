from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import read_access_token
from app.models.identity import AuthSession, Role, Shop, ShopAssignment, User


def database_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


DB = Annotated[Session, Depends(database_session)]
bearer = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(401, "Authentication required or invalid credentials", headers={"WWW-Authenticate": "Bearer"})


def signing_key(request: Request) -> str:
    key = request.app.state.settings.jwt_secret
    if len(key.encode()) < 32:
        raise HTTPException(503, "Authentication is not configured")
    return key


Key = Annotated[str, Depends(signing_key)]


@dataclass
class Principal:
    user: User
    auth_session: AuthSession


def current_principal(
    db: DB, key: Key, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None:
        raise unauthorized()
    return resolve_principal(db, key, credentials.credentials)


def resolve_principal(db: Session, key: str, token: str) -> Principal:
    try:
        claims = read_access_token(key, token)
        user_id, session_id = UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        raise unauthorized() from None
    row = db.execute(
        select(User, AuthSession).join(AuthSession, AuthSession.user_id == User.id).where(
            User.id == user_id, User.is_active.is_(True), AuthSession.id == session_id,
            AuthSession.revoked_at.is_(None), AuthSession.expires_at > func.now(),
        )
    ).one_or_none()
    if row is None:
        raise unauthorized()
    return Principal(*row)


Current = Annotated[Principal, Depends(current_principal)]


def require_roles(*roles: Role):
    def authorized(principal: Current) -> Principal:
        if principal.user.role not in roles:
            raise HTTPException(403, "Access denied")
        return principal
    return authorized


def active_assignment(user_id: UUID):
    return select(ShopAssignment.shop_id).join(Shop).where(
        ShopAssignment.user_id == user_id, Shop.is_active.is_(True),
    )


def require_shop_access(
    shop_id: UUID,
    principal: Annotated[Principal, Depends(require_roles(Role.GOVERNMENT_ADMIN, Role.SHOP_ADMIN, Role.SHOP_STAFF))],
    db: DB,
) -> Principal:
    check_shop_access(shop_id, principal, db)
    return principal


def check_shop_access(shop_id: UUID, principal: Principal, db: Session) -> None:
    if principal.user.role == Role.GOVERNMENT_ADMIN:
        shop = db.get(Shop, shop_id)
        if shop is None or not shop.is_active:
            raise HTTPException(404, "Shop not found")
    elif principal.user.role not in (Role.SHOP_ADMIN, Role.SHOP_STAFF) or db.scalar(
        active_assignment(principal.user.id).where(ShopAssignment.shop_id == shop_id)
    ) is None:
        raise HTTPException(403, "Access denied")
