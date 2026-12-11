from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import auth
from app.core.config import Settings
from app.core.security import AUDIENCE, ISSUER, passwords
from app.main import create_app
from app.models.identity import AuditLog, District, Role, Shop, User
from app.services.firebase_identity import PhoneIdentityRejected

ORIGIN = "http://localhost:5173"
SECRET = "test-suite-signing-secret-at-least-32-bytes"
PASSWORD = "a-predictable-test-password"


@pytest.fixture
def client(tmp_path, monkeypatch):
    database_url = f"sqlite:///{(tmp_path / 'auth.sqlite').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(create_app(Settings(database_url, (ORIGIN,), SECRET, False))) as service:
        yield service


def credentials(email="customer@example.com", password=PASSWORD):
    return {"email": email, "password": password}


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def login(client, email):
    response = client.post("/api/v1/auth/login", json=credentials(email))
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def shops_and_admin(client):
    with Session(client.app.state.engine, expire_on_commit=False) as db:
        district = db.scalar(select(District).where(District.name == "Chennai"))
        admin = User(email="government@example.com", password_hash=passwords.hash(PASSWORD), role=Role.GOVERNMENT_ADMIN)
        db.add(admin)
        db.flush()
        first = Shop(district_id=district.id, code="A1", name="First shop")
        second = Shop(district_id=district.id, code="A2", name="Second shop")
        db.add_all([first, second])
        db.commit()
        return str(first.id), str(second.id)


def test_customer_registration_and_login(client):
    response = client.post("/api/v1/auth/register", json=credentials("Customer@Example.com"))
    assert response.status_code == 201, response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert "HttpOnly" in response.headers["Set-Cookie"]
    token = response.json()["access_token"]
    account = client.get("/api/v1/auth/me", headers=headers(token)).json()
    assert account["email"] == "customer@example.com"
    assert account["role"] == "CUSTOMER"
    assert not account["shop_ids"]
    assert client.post("/api/v1/auth/register", json=credentials()).status_code == 409
    assert client.post("/api/v1/auth/login", json=credentials(password="wrong")).status_code == 401
    assert client.post("/api/v1/auth/login", json=credentials("missing@example.com")).status_code == 401
    login(client, "customer@example.com")
    with Session(client.app.state.engine) as db:
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash != PASSWORD
        assert db.scalar(select(AuditLog.action).where(AuditLog.actor_id == user.id)) == "auth.login"


def test_role_injection_and_secret_validation(client):
    result = client.post("/api/v1/auth/register", json={**credentials(password="hidden"), "role": "GOVERNMENT_ADMIN"})
    assert result.status_code == 422
    assert "hidden" not in result.text
    assert PASSWORD not in client.post("/api/v1/auth/register", json={"password": PASSWORD}).text


def test_refresh_rotation_logout_and_expired_jwt(client):
    response = client.post("/api/v1/auth/register", json=credentials())
    token = response.json()["access_token"]
    old_cookie = response.cookies[auth.COOKIE]
    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.cookies[auth.COOKIE] != old_cookie
    assert client.post("/api/v1/auth/refresh", headers={"Cookie": f"{auth.COOKIE}={old_cookie}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers(refreshed.json()["access_token"])).status_code == 200

    claims = jwt.decode(token, SECRET, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE)
    renewed_claims = jwt.decode(
        refreshed.json()["access_token"], SECRET, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
    )
    assert (renewed_claims["sub"], renewed_claims["sid"]) == (claims["sub"], claims["sid"])
    claims["exp"] = datetime.now(UTC) - timedelta(seconds=1)
    expired = jwt.encode(claims, SECRET, algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers=headers(expired)).status_code == 401
    current = refreshed.json()["access_token"]
    assert client.post("/api/v1/auth/logout", headers=headers(current)).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers(current)).status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_concurrent_refresh_only_one_succeeds(client):
    response = client.post("/api/v1/auth/register", json=credentials())
    cookie = response.cookies[auth.COOKIE]
    barrier = Barrier(2)

    def attempt():
        barrier.wait(timeout=5)
        return client.post("/api/v1/auth/refresh", headers={"Cookie": f"{auth.COOKIE}={cookie}"}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(attempt) for _ in range(2)]
        assert sorted(attempt.result(timeout=10) for attempt in attempts) == [200, 401]


@pytest.mark.parametrize("role", ["SHOP_ADMIN", "SHOP_STAFF"])
def test_roles_and_shop_isolation(client, role):
    first, second = shops_and_admin(client)
    first_access = f"/api/v1/shops/{first}/access"
    second_access = f"/api/v1/shops/{second}/access"
    register = client.post("/api/v1/auth/register", json=credentials())
    customer = headers(register.json()["access_token"])
    assert client.get(first_access).status_code == 401
    assert client.get(first_access, headers=customer).status_code == 403

    payload = {**credentials("staff@example.com"), "role": role, "shop_id": first}
    assert client.post("/api/v1/admin/shop-accounts", json=payload, headers=customer).status_code == 403

    admin = headers(login(client, "government@example.com"))
    assert client.get(first_access, headers=admin).status_code == 204
    assert client.get(second_access, headers=admin).status_code == 204
    assert client.post("/api/v1/admin/shop-accounts", json={**payload, "role": "GOVERNMENT_ADMIN"}, headers=admin).status_code == 422
    result = client.post("/api/v1/admin/shop-accounts", json=payload, headers=admin)
    assert result.status_code == 201, result.text

    staff = headers(login(client, "staff@example.com"))
    assert client.get("/api/v1/auth/me", headers=staff).json()["shop_ids"] == [first]
    assert client.get(first_access, headers=staff).status_code == 204
    assert client.get(second_access, headers=staff).status_code == 403
    assert client.post("/api/v1/admin/shop-accounts", json=payload, headers=staff).status_code == 403

    with Session(client.app.state.engine) as db:
        shop = db.scalar(select(Shop).where(Shop.code == "A1"))
        shop.is_active = False
        db.commit()
    assert client.get(first_access, headers=staff).status_code == 403
    assert client.get(first_access, headers=admin).status_code == 404


def test_firebase_customer_exchange(client, monkeypatch):
    endpoint = "/api/v1/auth/firebase"
    payload = {"id_token": "test-identity"}
    assert client.post(endpoint, json=payload).status_code == 503

    def reject(*args):
        raise PhoneIdentityRejected

    monkeypatch.setattr(auth, "verify_phone_identity", reject)
    assert client.post(endpoint, json=payload).status_code == 401

    monkeypatch.setattr(auth, "verify_phone_identity", lambda *_: ("firebase-uid", "+919876543210"))
    first = client.post(endpoint, json=payload)
    second = client.post(endpoint, json=payload)
    assert first.status_code == second.status_code == 200
    with Session(client.app.state.engine) as db:
        user = db.scalars(select(User)).one()
        assert user.phone == "+919876543210"
        assert user.role == Role.CUSTOMER
        assert user.password_hash is None
        user.is_active = False
        db.commit()
    assert client.post(endpoint, json=payload).status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_cross_origin_cannot_replace_browser_session(client):
    response = client.post("/api/v1/auth/register", headers={"Origin": "https://outside.example"}, json=credentials())
    assert response.status_code == 403
    assert auth.COOKIE not in response.cookies
    response = client.post("/api/v1/auth/register", headers={"Origin": ORIGIN}, json=credentials())
    assert response.status_code == 201
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    same_origin = client.post(
        "/api/v1/auth/login", headers={"Origin": "http://testserver"}, json=credentials(),
    )
    assert same_origin.status_code == 200


def test_login_throttle_is_shared_and_resets(client, monkeypatch):
    from app.services import login_throttle

    clock = [login_throttle.WINDOW_SECONDS * 100 + 10]
    monkeypatch.setattr(login_throttle, "time", lambda: clock[0])
    endpoint = "/api/v1/auth/login"
    invalid = credentials("throttle@example.com", "wrong-password")

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: client.post(endpoint, json=invalid), range(12)))
    assert sorted(response.status_code for response in responses) == [401] * 10 + [429] * 2
    blocked = client.post(endpoint, json={**invalid, "email": "THROTTLE@example.com"})
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "290"
    assert blocked.headers["cache-control"] == "no-store"
    assert client.post(endpoint, json=credentials("separate@example.com")).status_code == 401
    clock[0] += login_throttle.WINDOW_SECONDS
    assert client.post(endpoint, json=invalid).status_code == 401


def test_registration_throttle_counts_duplicate_requests(client, monkeypatch):
    from app.services import login_throttle

    monkeypatch.setattr(login_throttle, "time", lambda: 30010)
    endpoint = "/api/v1/auth/register"
    payload = credentials("new-limited@example.com")
    assert client.post(endpoint, json=payload).status_code == 201
    for _ in range(3):
        assert client.post(endpoint, json=payload).status_code == 409
    blocked = client.post(endpoint, json=payload)
    assert blocked.status_code == 429 and blocked.headers["retry-after"] == "290"

    # Forwarding headers from local clients must not create a different rate-limit bucket.
    for index in range(7):
        assert client.post(endpoint, json=credentials(f"fresh-{index}@example.com")).status_code == 201
    blocked = client.post(endpoint, json=credentials("fresh-last@example.com"),
                          headers={"x-vercel-forwarded-for": "192.0.2.7"})
    assert blocked.status_code == 429


def test_refresh_and_firebase_exchange_have_independent_client_limits(client, monkeypatch):
    from app.services import login_throttle

    monkeypatch.setattr(login_throttle, "time", lambda: 30010)
    def reject_identity(*args):
        raise PhoneIdentityRejected()

    monkeypatch.setattr(auth, "verify_phone_identity", reject_identity)
    firebase = "/api/v1/auth/firebase"
    refresh = "/api/v1/auth/refresh"
    for _ in range(30):
        assert client.post(firebase, json={"id_token": "test-token"}).status_code == 401
    assert client.post(firebase, json={"id_token": "test-token"}).status_code == 429

    for _ in range(120):
        assert client.post(refresh).status_code == 401
    assert client.post(refresh).status_code == 429
