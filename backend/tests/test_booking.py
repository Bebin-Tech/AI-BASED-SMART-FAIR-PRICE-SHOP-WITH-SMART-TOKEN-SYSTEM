from datetime import UTC, datetime, timedelta
from io import BytesIO

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import passwords
from app.main import create_app
from app.models.booking import TokenBooking, TokenStatus
from app.models.identity import AuditLog, District, Role, Shop, ShopAssignment, User
from app.services import bookings
from app.services.token_qr import AUDIENCE, ISSUER

CUSTOMER = "/api/v1/customer"
SHOPS = "/api/v1/shops"
QR_KEY = "test-only-booking-qr-key-with-thirty-two-bytes"
PASSWORD = "booking-tests-password"


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'booking.sqlite').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    settings = Settings(
        url, (), "test-only-access-token-key-for-booking-tests", False,
        ration_card_key="test-only-ration-card-key-for-booking-tests", token_qr_key=QR_KEY,
    )
    clock = [datetime.now(UTC)]
    monkeypatch.setattr(bookings, "now_utc", lambda: clock[0])
    with TestClient(create_app(settings)) as client:
        with Session(client.app.state.engine, expire_on_commit=False) as db:
            district = District(name="Chennai")
            db.add(district)
            db.flush()
            primary = Shop(district_id=district.id, name="First shop", code="S1")
            other = Shop(district_id=district.id, name="Second shop", code="S2")
            db.add_all([primary, other])
            db.flush()
            for role, shop, mail in (
                (Role.SHOP_ADMIN, primary, "admin"), (Role.SHOP_STAFF, primary, "staff"),
                (Role.SHOP_ADMIN, other, "other"),
            ):
                user = User(role=role, email=f"{mail}@example.com", password_hash=passwords.hash(PASSWORD))
                db.add(user)
                db.flush()
                db.add(ShopAssignment(user_id=user.id, shop_id=shop.id))
            db.commit()
        day = (bookings.service_today(clock[0]) + timedelta(days=1)).isoformat()
        yield client, str(primary.id), str(other.id), day, clock


def bearer(client, account, *, register=False, card=True):
    action = "register" if register else "login"
    result = client.post(f"/api/v1/auth/{action}", json={"email": f"{account}@example.com", "password": PASSWORD})
    assert result.status_code == (201 if register else 200), result.text
    headers = {"Authorization": f"Bearer {result.json()['access_token']}"}
    if register and card:
        assert client.put(f"{CUSTOMER}/ration-card", headers=headers,
                          json={"number": f"TNA1-{account}", "household_size": 3}).status_code == 200
    return headers


def add_slot(client, shop, headers, day, start="09:00", end="10:00", capacity=2):
    return client.post(f"{SHOPS}/{shop}/booking-slots", headers=headers,
                       json={"date": day, "start": start, "end": end, "capacity": capacity})


def reserve(client, headers, slot):
    return client.post(f"{CUSTOMER}/bookings", headers=headers, json={"slot_id": slot})


def signed_code(booking, key=QR_KEY):
    return jwt.encode({"sub": booking["id"], "iss": ISSUER, "aud": AUDIENCE,
                       "exp": datetime.fromisoformat(booking["ends_at"])}, key, algorithm="HS256")


def test_slots_scope_overlap_and_daily_limit(fixture):
    client, shop, other, day, _ = fixture
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    assert add_slot(client, shop, staff, day).status_code == 403
    assert add_slot(client, other, admin, day).status_code == 403
    assert add_slot(client, shop, admin, "2000-01-01").status_code == 422
    assert add_slot(client, shop, admin, day, "10:00", "09:00").status_code == 422
    assert add_slot(client, shop, admin, day).status_code == 201
    assert add_slot(client, shop, admin, day, "09:30", "10:30").status_code == 409
    assert add_slot(client, shop, admin, day, "10:00", "11:00").status_code == 201
    assert client.put(f"{SHOPS}/{shop}/booking-limit", headers=admin, json={"daily_limit": 1}).status_code == 200
    buyer = bearer(client, "buyer01", register=True)
    second = bearer(client, "buyer02", register=True)
    listed = client.get(f"{CUSTOMER}/shops/{shop}/slots", headers=buyer, params={"date": day}).json()
    assert [slot["available"] for slot in listed["items"]] == [1, 1]
    first_slot, next_slot = [slot["id"] for slot in listed["items"]]
    booked = reserve(client, buyer, first_slot)
    assert booked.status_code == 201, booked.text
    assert booked.json()["token_number"] == f"S1-{day.replace('-', '')}-001"
    assert reserve(client, buyer, next_slot).status_code == 409
    assert reserve(client, second, next_slot).status_code == 409
    assert reserve(client, second, first_slot).status_code == 409


def test_reschedule_is_atomic_cancellation_releases_and_numbers_are_unique(fixture):
    client, shop, other_shop, day, _ = fixture
    admin = bearer(client, "admin")
    other_admin = bearer(client, "other")
    first = add_slot(client, shop, admin, day, capacity=1).json()["id"]
    second = add_slot(client, shop, admin, day, "10:00", "11:00", 1).json()["id"]
    third = add_slot(client, shop, admin, day, "11:00", "12:00", 1).json()["id"]
    different = add_slot(client, other_shop, other_admin, day).json()["id"]
    alice = bearer(client, "alice1", register=True)
    bob = bearer(client, "bob001", register=True)
    original = reserve(client, alice, first).json()
    reserve(client, bob, second)
    path = f"{CUSTOMER}/bookings/{original['id']}"
    assert client.get(path, headers=bob).status_code == 404
    assert client.post(f"{path}/cancel", headers=bob).status_code == 404
    assert client.post(f"{path}/reschedule", headers=alice, json={"slot_id": different}).status_code == 422
    assert client.post(f"{path}/reschedule", headers=alice, json={"slot_id": second}).status_code == 409
    assert client.get(path, headers=alice).json()["status"] == "BOOKED"
    changed = client.post(f"{path}/reschedule", headers=alice, json={"slot_id": third})
    assert changed.status_code == 200, changed.text
    updated = changed.json()
    assert updated["replaces_id"] == original["id"] and updated["id"] != original["id"]
    assert updated["token_number"].endswith("-003")
    assert client.post(f"{path}/reschedule", headers=alice, json={"slot_id": third}).json() == updated
    assert client.get(f"{path}/qr", headers=alice).status_code == 409
    assert client.get(path, headers=alice).json()["status"] == "CANCELLED"
    cancel_url = f"{CUSTOMER}/bookings/{updated['id']}/cancel"
    for _ in range(2):
        assert client.post(cancel_url, headers=alice).json()["status"] == "CANCELLED"
    assert reserve(client, alice, first).json()["token_number"].endswith("-004")


def test_qr_is_a_png_confirmed_only_at_assigned_shop_and_expired(fixture):
    client, shop, other, day, clock = fixture
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    other_admin = bearer(client, "other")
    slot = add_slot(client, shop, admin, day).json()
    customer = bearer(client, "buyer01", register=True)
    booking = reserve(client, customer, slot["id"]).json()
    token_path = f"{CUSTOMER}/bookings/{booking['id']}"
    qr = client.get(f"{token_path}/qr", headers=customer)
    assert qr.status_code == 200
    assert qr.headers["Content-Type"] == "image/png"
    assert qr.headers["Cache-Control"] == "no-store"
    assert 'attachment' in qr.headers["Content-Disposition"]
    Image.open(BytesIO(qr.content)).verify()
    verify_url = f"{SHOPS}/{shop}/tokens/verify"
    code = signed_code(booking)
    assert client.post(verify_url, headers=customer, json={"code": code}).status_code == 403
    assert client.post(verify_url, headers=other_admin, json={"code": code}).status_code == 403
    assert client.post(f"{SHOPS}/{other}/tokens/verify", headers=other_admin, json={"code": code}).status_code == 404
    forged = signed_code(booking, "another-key-with-thirty-two-or-more-bytes")
    assert client.post(verify_url, headers=staff, json={"code": forged}).status_code == 400
    assert client.post(verify_url, headers=staff, json={"code": code}).status_code == 409
    clock[0] = datetime.fromisoformat(slot["starts_at"])
    assert client.post(f"{token_path}/cancel", headers=customer).status_code == 409
    first = client.post(verify_url, headers=staff, json={"code": code})
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "WAITING"
    assert client.post(verify_url, headers=staff, json={"code": code}).json() == first.json()
    queue_url = f"{SHOPS}/{shop}/queue"
    entry = client.post(f"{queue_url}/call-next", headers=staff).json()["serving"]["id"]
    assert client.post(f"{queue_url}/{entry}/finish", headers=staff, json={"disposition": "COMPLETED"}).status_code == 200
    clock[0] = datetime.fromisoformat(slot["ends_at"])
    assert client.post(verify_url, headers=staff, json={"code": code}).status_code == 409
    assert client.get(f"{token_path}/qr", headers=customer).status_code == 409
    assert client.get(token_path, headers=customer).json()["status"] == "EXPIRED"
    assert client.get(f"{CUSTOMER}/bookings", headers=customer).json()["items"][0]["status"] == "EXPIRED"
    with Session(client.app.state.engine) as db:
        assert db.scalars(select(TokenBooking.status)).one() == TokenStatus.EXPIRED
        assert len(db.scalars(select(AuditLog).where(AuditLog.action == "token.confirmed")).all()) == 1


def test_booking_requires_card_and_rejects_slot_capacity(fixture):
    client, shop, _, day, _ = fixture
    admin = bearer(client, "admin")
    slot = add_slot(client, shop, admin, day, capacity=1).json()["id"]
    unregistered = bearer(client, "uncarded", register=True, card=False)
    assert reserve(client, unregistered, slot).status_code == 409
    first = bearer(client, "buyer01", register=True)
    second = bearer(client, "buyer02", register=True)
    accepted = reserve(client, first, slot)
    assert accepted.status_code == 201
    assert reserve(client, second, slot).status_code == 409
    assert client.get(f"{CUSTOMER}/bookings/{accepted.json()['id']}/qr", headers=second).status_code == 404

def test_household_grant_booking_and_revocation(fixture):
    client, shop, _, day, clock = fixture
    owner = bearer(client, "owner", register=True)
    rep = bearer(client, "representative", register=True, card=False)
    stranger = bearer(client, "stranger", register=True, card=False)
    operator = bearer(client, "admin")
    staff = bearer(client, "staff")
    root = f"{CUSTOMER}/household"
    card = client.get(root, headers=owner).json()["owned_card"]
    member = client.get(root, headers=rep).json()["account_id"]
    staff_id = client.get("/api/v1/auth/me", headers=staff).json()["id"]
    slot = add_slot(client, shop, operator, day).json()["id"]
    payload = {"slot_id": slot, "household_card_id": card}
    assert client.post(f"{CUSTOMER}/bookings", headers=rep, json=payload).status_code == 403
    assert client.put(f"{root}/members/{staff_id}/grant", headers=owner).status_code == 422
    assert client.put(f"{root}/members/{member}/grant", headers=stranger).status_code == 422
    assert client.put(f"{root}/members/{member}/grant", headers=owner).json() == {"active": True}
    assert client.get(f"{root}/{card}/records", headers=rep).status_code == 200
    assert client.get(f"{root}/{card}/records", headers=stranger).status_code == 403
    booking = client.post(f"{CUSTOMER}/bookings", headers=rep, json=payload)
    assert booking.status_code == 201, booking.text
    token = booking.json()
    assert reserve(client, owner, slot).status_code == 409
    qr = f"{CUSTOMER}/bookings/{token['id']}/qr"
    assert client.get(qr, headers=rep).status_code == 200
    assert client.get(qr, headers=owner).status_code == 404
    assert client.put(f"{root}/members/{member}/revoke", headers=owner).json() == {"active": False}
    assert client.get(qr, headers=rep).status_code == 403
    assert client.get(f"{root}/{card}/records", headers=rep).status_code == 403
    assert reserve(client, owner, slot).status_code == 201
