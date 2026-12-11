from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DB, Current, Key, Principal, active_assignment, require_roles, require_shop_access, unauthorized
from app.core.security import ACCESS_SECONDS, REFRESH_SECONDS, create_access_token, digest_refresh, passwords, verify_password
from app.models.identity import AuditLog, AuthSession, Role, Shop, ShopAssignment, User
from app.schemas.auth import AccessToken, Account, Credentials, FirebaseExchange, Registration, StaffRegistration
from app.services.firebase_identity import PhoneIdentityRejected, PhoneProviderUnavailable, verify_phone_identity

from app.services.login_throttle import client_key, reserve_attempt

router = APIRouter(prefix="/api/v1")
COOKIE = "fps_refresh"
COOKIE_PATH = "/api/v1/auth"


def set_refresh_cookie(response: Response, request: Request, token: str, max_age: int) -> None:
    response.set_cookie(
        COOKIE, token, max_age=max_age, path=COOKIE_PATH,
        secure=request.app.state.settings.secure_cookies, httponly=True, samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"


def session_response(
    response: Response, request: Request, key: str, user_id: UUID, session_id: UUID,
    refresh: str, max_age: int,
) -> AccessToken:
    set_refresh_cookie(response, request, refresh, max_age)
    return AccessToken(
        access_token=create_access_token(key, str(user_id), str(session_id)),
        expires_in=ACCESS_SECONDS,
    )


def start_session(db: DB, user: User, key: str, request: Request, response: Response) -> AccessToken:
    refresh = token_urlsafe(32)
    db.flush()
    session = AuthSession(
        user_id=user.id, refresh_digest=digest_refresh(refresh),
        expires_at=datetime.now(UTC) + timedelta(seconds=REFRESH_SECONDS),
    )
    db.add_all([session, AuditLog(actor_id=user.id, action="auth.login")])
    db.flush()
    user_id, session_id = user.id, session.id
    db.commit()
    return session_response(response, request, key, user_id, session_id, refresh, REFRESH_SECONDS)


def validate_browser_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    same_origin = f"{request.url.scheme}://{request.url.netloc}"
    allowed = request.app.state.settings.cors_origins
    if origin is not None and origin != same_origin and origin not in allowed:
        raise HTTPException(403, "Origin not allowed")


BrowserOrigin = Depends(validate_browser_origin)


@router.post("/auth/register", status_code=201, dependencies=[BrowserOrigin], tags=["authentication"])
def register(data: Registration, db: DB, key: Key, request: Request, response: Response) -> AccessToken:
    reserve_attempt(db, key, client_key(request), bucket="register-client", limit=12)
    reserve_attempt(db, key, data.email, bucket="register-email", limit=4)
    user = User(email=data.email, password_hash=passwords.hash(data.password.get_secret_value()), role=Role.CUSTOMER)
    db.add(user)
    try:
        return start_session(db, user, key, request, response)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account already exists") from None


@router.post("/auth/login", dependencies=[BrowserOrigin], tags=["authentication"])
def login(data: Credentials, db: DB, key: Key, request: Request, response: Response) -> AccessToken:
    reserve_attempt(db, key, client_key(request), bucket="login-client", limit=60)
    reserve_attempt(db, key, data.email)
    user = db.scalar(select(User).where(User.email == data.email))
    if not verify_password(data.password.get_secret_value(), user.password_hash if user else None):
        raise unauthorized()
    if not user.is_active:
        raise unauthorized()
    return start_session(db, user, key, request, response)


@router.post("/auth/firebase", dependencies=[BrowserOrigin], tags=["authentication"])
def firebase_exchange(data: FirebaseExchange, db: DB, key: Key, request: Request, response: Response) -> AccessToken:
    reserve_attempt(db, key, client_key(request), bucket="firebase-client", limit=30)
    try:
        uid, phone = verify_phone_identity(request.app.state.settings.firebase_project_id, data.id_token.get_secret_value())
    except PhoneProviderUnavailable:
        raise HTTPException(503, "Phone authentication is unavailable") from None
    except PhoneIdentityRejected:
        raise unauthorized() from None

    user = db.scalar(select(User).where(User.firebase_uid == uid, User.role == Role.CUSTOMER))
    if user is None:
        user = User(firebase_uid=uid, phone=phone, role=Role.CUSTOMER)
        db.add(user)
    elif not user.is_active:
        raise unauthorized()
    else:
        user.phone = phone

    try:
        return start_session(db, user, key, request, response)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Phone identity could not be linked") from None


@router.post("/auth/refresh", dependencies=[BrowserOrigin], tags=["authentication"])
def refresh(db: DB, key: Key, request: Request, response: Response) -> AccessToken:
    reserve_attempt(db, key, client_key(request), bucket="refresh-client", limit=120)
    token = request.cookies.get(COOKIE, "")
    if len(token) != 43:
        raise unauthorized()
    replacement = token_urlsafe(32)
    active_users = select(User.id).where(User.is_active.is_(True))
    session = db.execute(
        update(AuthSession).where(
            AuthSession.refresh_digest == digest_refresh(token), AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > func.now(), AuthSession.user_id.in_(active_users),
        ).values(refresh_digest=digest_refresh(replacement))
        .returning(
            AuthSession.user_id.label("subject_id"),
            AuthSession.id.label("session_id"),
            AuthSession.expires_at.label("session_expires_at"),
        )
    ).mappings().one_or_none()
    if session is None:
        raise unauthorized()
    db.commit()
    expires_at = session["session_expires_at"]
    expires_at = expires_at.replace(tzinfo=UTC) if expires_at.tzinfo is None else expires_at
    remaining = max(1, int((expires_at - datetime.now(UTC)).total_seconds()))
    return session_response(
        response, request, key, session["subject_id"], session["session_id"], replacement, remaining,
    )


@router.post("/auth/logout", status_code=204, dependencies=[BrowserOrigin], tags=["authentication"])
def logout(db: DB, principal: Current, key: Key, request: Request, response: Response) -> None:
    reserve_attempt(db, key, str(principal.user.id), bucket="logout-user", limit=60)
    principal.auth_session.revoked_at = datetime.now(UTC)
    db.add(AuditLog(actor_id=principal.user.id, action="auth.logout"))
    db.commit()
    set_refresh_cookie(response, request, "", 0)


def account_payload(user: User, shop_ids: list[UUID]) -> Account:
    return Account(id=user.id, email=user.email, phone=user.phone, role=user.role, shop_ids=shop_ids)


@router.get("/auth/me", tags=["authentication"])
def me(db: DB, principal: Current, key: Key, response: Response) -> Account:
    reserve_attempt(db, key, str(principal.user.id), bucket="identity-user", limit=240)
    response.headers["Cache-Control"] = "no-store"
    return account_payload(principal.user, list(db.scalars(active_assignment(principal.user.id))))


GovernmentAdmin = Annotated[Principal, Depends(require_roles(Role.GOVERNMENT_ADMIN))]
ShopPrincipal = Annotated[Principal, Depends(require_shop_access)]


@router.get("/shops/{shop_id}/access", status_code=204, tags=["authorization"])
def shop_access(principal: ShopPrincipal) -> None:
    pass


@router.post("/admin/shop-accounts", status_code=201, tags=["authorization"])
def create_shop_account(data: StaffRegistration, principal: GovernmentAdmin, db: DB, key: Key) -> Account:
    reserve_attempt(db, key, str(principal.user.id), bucket="provision-user", limit=30)
    if data.role not in (Role.SHOP_ADMIN, Role.SHOP_STAFF):
        raise HTTPException(422, "Role must be SHOP_ADMIN or SHOP_STAFF")
    shop = db.get(Shop, data.shop_id)
    if shop is None or not shop.is_active:
        raise HTTPException(404, "Shop not found")
    user = User(email=data.email, password_hash=passwords.hash(data.password.get_secret_value()), role=data.role)
    try:
        db.add(user)
        db.flush()
        db.add_all([
            ShopAssignment(user_id=user.id, shop_id=shop.id),
            AuditLog(actor_id=principal.user.id, target_id=user.id, action="auth.shop_account_created"),
        ])
        account = account_payload(user, [shop.id])
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account already exists") from None
    return account
