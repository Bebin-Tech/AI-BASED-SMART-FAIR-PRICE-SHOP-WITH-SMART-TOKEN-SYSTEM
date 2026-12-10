"""Prepare and check isolated Phase 7 access-control fixtures on local PostgreSQL."""

import base64
import json
import re
import sys
from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import CustomerProfile, RationCard
from app.models.engagement import Notification
from app.models.identity import AuditLog, AuthSession, District, Role, Shop, ShopAssignment, User
from app.models.queue import QueueRecord
from app.models.prediction import WaitObservation
from app.services.bookings import service_today

BASE = "http://127.0.0.1:8000/api/v1"


def request(path, *, token=None, data=None, method="GET", expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(data).encode() if data is not None else None
    try:
        result = urlopen(Request(BASE + path, data=payload, method=method, headers=headers), timeout=12)
    except HTTPError as error:
        result = error
    with result:
        assert result.status == expected, f"{method} {path}: got {result.status}, expected {expected}"
        body = result.read()
        return json.loads(body) if result.headers.get_content_type() == "application/json" else body


def prepare(engine, run):
    now = datetime.now(UTC)
    today = service_today(now)
    password = token_urlsafe(30)
    password_hash = passwords.hash(password)
    roles = {
        "admin": Role.SHOP_ADMIN, "staff": Role.SHOP_STAFF, "multi": Role.SHOP_STAFF,
        "alice": Role.CUSTOMER, "bob": Role.CUSTOMER,
    }
    accounts = {name: {"email": f"phase7-{run}-{name}@example.com", "password": password}
                for name in roles}
    booking_ids = {}
    with Session(engine, expire_on_commit=False) as db:
        district = District(name=f"Phase 7 test district {run}")
        db.add(district)
        db.flush()
        shops = [Shop(district_id=district.id, name=f"Operations shop {letter} {run}", code=f"OPS{letter}-{run}")
                 for letter in ("A", "B")]
        db.add_all(shops)
        db.flush()

        for name, role in roles.items():
            user = User(email=accounts[name]["email"], password_hash=password_hash, role=role)
            db.add(user)
            db.flush()
            if role != Role.CUSTOMER:
                assigned = shops if name == "multi" else shops[:1]
                db.add_all(ShopAssignment(shop_id=shop.id, user_id=user.id) for shop in assigned)
                continue
            shop = shops[0 if name == "alice" else 1]
            profile = CustomerProfile(user_id=user.id, full_name=f"{name.title()} Phase Seven",
                                      locality="Test locality", district_id=district.id)
            card = RationCard(user_id=user.id, number_digest=token_hex(32), number_suffix="7821", household_size=2)
            slot = BookingSlot(shop_id=shop.id, service_date=today, starts_at=now - timedelta(minutes=2),
                               ends_at=now + timedelta(minutes=25), capacity=3)
            db.add_all([profile, card, slot])
            db.flush()
            booking = TokenBooking(customer_id=user.id, ration_card_id=card.id, slot_id=slot.id, shop_id=shop.id,
                                   service_date=today, daily_number=1, status=TokenStatus.BOOKED)
            db.add(booking)
            db.flush()
            booking_ids[name] = booking.id
        db.commit()

    tokens = {name: request("/auth/login", data=accounts[name], method="POST")["access_token"]
              for name in ("admin", "staff", "alice")}
    first, second = shops
    for name in ("admin", "staff"):
        assigned = request("/operator/shops", token=tokens[name])
        assert [shop["id"] for shop in assigned] == [str(first.id)]
        for endpoint in ("dashboard", "customers", "bookings"):
            request(f"/shops/{second.id}/{endpoint}", token=tokens[name], expected=403)
    for endpoint in ("dashboard", "customers", "bookings"):
        request(f"/shops/{first.id}/{endpoint}", token=tokens["alice"], expected=403)

    def customers(role, query=""):
        return request(f"/shops/{first.id}/customers{query}", token=tokens[role])["items"]

    assert customers("admin")[0]["contact"]["email"] == accounts["alice"]["email"]
    assert "contact" not in customers("staff")[0]
    assert len(customers("admin", f"?q={accounts['alice']['email']}")) == 1
    assert not customers("staff", f"?q={accounts['alice']['email']}")
    assert request(f"/shops/{first.id}/dashboard", token=tokens["staff"])["booking_count"] == 1
    assert len(request(f"/shops/{first.id}/bookings?status=BOOKED", token=tokens["staff"])["items"]) == 1
    request(f"/shops/{first.id}/booking-limit", token=tokens["staff"], data={"daily_limit": 2}, method="PUT", expected=403)
    qr = request(f"/customer/bookings/{booking_ids['alice']}/qr", token=tokens["alice"])
    print(json.dumps({
        "admin": accounts["admin"], "staff": accounts["staff"], "multi": accounts["multi"],
        "alice": accounts["alice"]["email"], "first": str(first.id), "second": str(second.id),
        "first_name": first.name, "second_name": second.name, "qr": base64.b64encode(qr).decode(),
    }))


def cleanup(engine, run):
    with Session(engine) as db:
        users = db.scalars(select(User.id).where(User.email.startswith(f"phase7-{run}-", autoescape=True))).all()
        shops = db.scalars(select(Shop.id).where(Shop.code.in_([f"OPSA-{run}", f"OPSB-{run}"]))).all()
        for table in (WaitObservation, QueueRecord, TokenBooking, BookingSlot):
            db.execute(delete(table).where(table.shop_id.in_(shops)))
        db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(users)))
        for table in (RationCard, CustomerProfile, AuthSession, ShopAssignment):
            db.execute(delete(table).where(table.user_id.in_(users)))
        db.execute(delete(Notification).where(Notification.user_id.in_(users)))
        db.execute(delete(User).where(User.id.in_(users)))
        db.execute(delete(Shop).where(Shop.id.in_(shops)))
        db.execute(delete(District).where(District.name == f"Phase 7 test district {run}"))
        db.commit()


if __name__ == "__main__":
    action, identifier = sys.argv[1:]
    assert re.fullmatch(r"[0-9a-f]{12}", identifier)
    engine = build_engine(load_settings().database_url)
    try:
        if action == "prepare":
            prepare(engine, identifier)
        elif action == "cleanup":
            cleanup(engine, identifier)
            print("Removed disposable shop operations fixtures.")
        else:
            raise ValueError("Use prepare or cleanup")
    finally:
        engine.dispose()
