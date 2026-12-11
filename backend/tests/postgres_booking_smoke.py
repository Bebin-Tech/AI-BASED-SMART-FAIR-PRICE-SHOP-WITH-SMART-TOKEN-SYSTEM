"""Exercise concurrent booking in the running local Compose stack and prepare browser fixtures."""

import base64
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import RationCard
from app.models.engagement import Notification
from app.models.identity import AuditLog, AuthSession, District, Role, Shop, ShopAssignment, User
from app.models.queue import QueueRecord, QueueStatus
from app.models.prediction import WaitObservation
from app.services.bookings import SHOP_TIME, service_today


BASE = "http://127.0.0.1:8000/api/v1"


def call(path, method="GET", payload=None, token=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    try:
        response = urlopen(Request(BASE + path, data=data, method=method, headers=headers), timeout=12)
    except HTTPError as error:
        response = error
    with response:
        status = response.status
        body = response.read()
    if expected is not None:
        assert status == expected, f"{method} {path}: got {status}, expected {expected}"
    if body and response.headers.get_content_type() == "application/json":
        body = json.loads(body)
    return status, body


def account(run, name, password):
    return {"email": f"phase5-{run}-{name}@example.com", "password": password}


def access_token(credentials, action):
    return call(f"/auth/{action}", "POST", credentials, expected=201 if action == "register" else 200)[1]["access_token"]


def concurrent_reservations(*requests):
    barrier = Barrier(len(requests))

    def make_booking(request):
        slot_id, token = request
        barrier.wait(timeout=5)
        return call("/customer/bookings", "POST", {"slot_id": slot_id}, token, expected=None)[0]

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        return sorted(pool.map(make_booking, requests))


def prepare(engine, run, *, register_customers=True):
    password = token_urlsafe(30)
    password_hash = passwords.hash(password)
    credentials = {name: account(run, name, password) for name in (
        "operator", "staff", "one", "two", "three", "four", "five", "browser", "qr",
    )}
    with Session(engine, expire_on_commit=False) as db:
        district = District(name=f"Phase 5 browser district {run}")
        db.add(district)
        db.flush()
        shop = Shop(district_id=district.id, code=f"TEST-{run}", name=f"Browser booking shop {run}")
        db.add(shop)
        db.flush()
        for name, role in (("operator", Role.SHOP_ADMIN), ("staff", Role.SHOP_STAFF)):
            user = User(email=credentials[name]["email"], password_hash=password_hash, role=role)
            db.add(user)
            db.flush()
            db.add(ShopAssignment(user_id=user.id, shop_id=shop.id))
        if not register_customers:
            db.add_all(User(email=details["email"], password_hash=password_hash, role=Role.CUSTOMER)
                       for name, details in credentials.items() if name not in ("operator", "staff"))
        db.commit()

    tokens = {name: access_token(details, "login" if not register_customers or name in ("operator", "staff") else "register")
              for name, details in credentials.items()}
    for index, name in enumerate(("one", "two", "three", "four", "five", "browser", "qr")):
        call("/customer/ration-card", "PUT", {"number": f"ZT{run.upper()}{index}", "household_size": 3}, tokens[name])

    day = (service_today(datetime.now(UTC)) + timedelta(days=1)).isoformat()
    slots = []
    for hour, capacity in ((8, 1), (9, 4), (10, 4), (11, 2), (12, 2)):
        body = {"date": day, "start": f"{hour:02d}:00", "end": f"{hour+1:02d}:00", "capacity": capacity}
        slots.append(call(f"/shops/{shop.id}/booking-slots", "POST", body, tokens["operator"], 201)[1]["id"])
    assert concurrent_reservations((slots[0], tokens["one"]), (slots[0], tokens["two"])) == [201, 409]
    assert concurrent_reservations((slots[1], tokens["three"]), (slots[2], tokens["three"])) == [201, 409]
    limit_url = f"/shops/{shop.id}/booking-limit"
    call(limit_url, "PUT", {"daily_limit": 3}, tokens["operator"])
    assert concurrent_reservations((slots[1], tokens["four"]), (slots[2], tokens["five"])) == [201, 409]
    call(limit_url, "PUT", {"daily_limit": 120}, tokens["operator"])

    now = datetime.now(UTC)
    with Session(engine, expire_on_commit=False) as db:
        customer = db.scalar(select(User).where(User.email == credentials["qr"]["email"]))
        card = db.scalar(select(RationCard).where(RationCard.user_id == customer.id))
        slot = BookingSlot(shop_id=shop.id, service_date=service_today(now), starts_at=now - timedelta(minutes=2),
                           ends_at=now + timedelta(minutes=20), capacity=1)
        db.add(slot)
        db.flush()
        booking = TokenBooking(customer_id=customer.id, ration_card_id=card.id, shop_id=shop.id, slot_id=slot.id,
                               service_date=slot.service_date, daily_number=1, status=TokenStatus.BOOKED)
        db.add(booking)
        for days_ago in range(1, 11):
            past = service_today(now) - timedelta(days=days_ago)
            for number, (hour, wait) in enumerate(((11, 14), (12, 4)), 1):
                start = datetime.combine(past, datetime.min.time(), SHOP_TIME) + timedelta(hours=hour)
                history_slot = BookingSlot(shop_id=shop.id, service_date=past, starts_at=start,
                                           ends_at=start + timedelta(hours=1), capacity=10)
                db.add(history_slot)
                db.flush()
                completed = TokenBooking(shop_id=shop.id, customer_id=customer.id, ration_card_id=card.id,
                                         slot_id=history_slot.id, service_date=past, daily_number=number,
                                         status=TokenStatus.COMPLETED)
                db.add(completed)
                db.flush()
                db.add(QueueRecord(shop_id=shop.id, booking_id=completed.id, service_date=past,
                                   checked_in_at=start, called_at=start + timedelta(minutes=wait),
                                   status=QueueStatus.COMPLETED))
        db.commit()
    image = call(f"/customer/bookings/{booking.id}/qr", token=tokens["qr"])[1]
    assert image.startswith(b"\x89PNG\r\n\x1a\n")
    print(json.dumps({
        "shop_id": str(shop.id), "shop_name": shop.name, "day": day, "customer": credentials["browser"],
        "operator": credentials["operator"], "staff": credentials["staff"],
        "qr": base64.b64encode(image).decode(), "qr_number": f"{shop.code}-{slot.service_date:%Y%m%d}-001",
    }))


def cleanup(engine, run):
    with Session(engine) as db:
        prefix = f"phase5-{run}-"
        users = db.scalars(select(User.id).where(User.email.startswith(prefix, autoescape=True))).all()
        shop_id = db.scalar(select(Shop.id).where(Shop.code == f"TEST-{run}"))
        if shop_id:
            db.execute(delete(WaitObservation).where(WaitObservation.shop_id == shop_id))
            db.execute(delete(QueueRecord).where(QueueRecord.shop_id == shop_id))
            db.execute(delete(TokenBooking).where(TokenBooking.shop_id == shop_id))
            db.execute(delete(BookingSlot).where(BookingSlot.shop_id == shop_id))
        db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(users)))
        for table in (RationCard, AuthSession, ShopAssignment):
            db.execute(delete(table).where(table.user_id.in_(users)))
        db.execute(delete(Notification).where(Notification.user_id.in_(users)))
        db.execute(delete(User).where(User.id.in_(users)))
        if shop_id:
            db.execute(delete(Shop).where(Shop.id == shop_id))
        db.execute(delete(District).where(District.name == f"Phase 5 browser district {run}"))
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
            print("Removed disposable booking fixtures.")
        else:
            raise ValueError("Use prepare or cleanup")
    finally:
        engine.dispose()
