"""Check concurrent queue actions against the running development PostgreSQL API."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import jwt
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import RationCard
from app.models.engagement import Notification
from app.models.identity import AuditLog, AuthSession, District, Role, Shop, ShopAssignment, User
from app.models.queue import QueueRecord
from app.models.prediction import WaitObservation
from app.services.bookings import service_today
from app.services.token_qr import AUDIENCE, ISSUER

BASE = "http://127.0.0.1:8000/api/v1"


def call(path, *, token=None, payload=None, method="GET", expected=200, binary=False):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    try:
        response = urlopen(Request(BASE + path, method=method, data=data, headers=headers), timeout=12)
    except HTTPError as error:
        response = error
    with response:
        status = response.status
        body = response.read() if binary else json.load(response)
    assert expected is None or status == expected, f"{path}: got {status}, expected {expected}"
    return status, body


def race(action, tokens):
    barrier = Barrier(len(tokens))

    def invoke(token):
        barrier.wait(timeout=7)
        return action(token)

    with ThreadPoolExecutor(max_workers=len(tokens)) as pool:
        return sorted(result[0] for result in pool.map(invoke, tokens))


def prepare(engine, run, qr_key=None, *, decode_qr=None):
    password = token_urlsafe(30)
    password_hash = passwords.hash(password)
    credentials = {name: {"email": f"phase6-{run}-{name}@example.com", "password": password}
                   for name in ("staff1", "staff2", "customer1", "customer2", "customer3", "customer4")}
    now = datetime.now(UTC)
    day = service_today(now)
    booking_ids = {}
    slot_end = now + timedelta(minutes=25)

    with Session(engine, expire_on_commit=False) as db:
        district = District(name=f"Phase 6 test district {run}")
        db.add(district)
        db.flush()
        shops = [Shop(district_id=district.id, name=f"Queue shop {index} {run}", code=f"Q{index}-{run}")
                 for index in (1, 2)]
        db.add_all(shops)
        db.flush()
        for name in ("staff1", "staff2"):
            user = User(email=credentials[name]["email"], password_hash=password_hash, role=Role.SHOP_STAFF)
            db.add(user)
            db.flush()
            assignment = shops if name == "staff1" else shops[1:]
            db.add_all(ShopAssignment(user_id=user.id, shop_id=shop.id) for shop in assignment)
        for index, shop in enumerate(shops):
            slot = BookingSlot(shop_id=shop.id, service_date=day, starts_at=now - timedelta(minutes=2),
                               ends_at=slot_end, capacity=4)
            db.add(slot)
            db.flush()
            for daily_number in (1, 2):
                name = f"customer{index * 2 + daily_number}"
                user = User(email=credentials[name]["email"], password_hash=password_hash, role=Role.CUSTOMER)
                db.add(user)
                db.flush()
                card = RationCard(user_id=user.id, number_digest=token_hex(32), number_suffix="0001", household_size=2)
                db.add(card)
                db.flush()
                booking = TokenBooking(customer_id=user.id, ration_card_id=card.id, slot_id=slot.id, shop_id=shop.id,
                                       service_date=day, daily_number=daily_number, status=TokenStatus.BOOKED)
                db.add(booking)
                db.flush()
                booking_ids[name] = booking.id
        db.commit()

    staff_tokens = [call("/auth/login", payload=credentials[name], method="POST")[1]["access_token"]
                    for name in ("staff1", "staff2")]

    def verify(shop_id, customer, token, expected=200):
        if decode_qr is None:
            code = jwt.encode({"sub": str(booking_ids[customer]), "iss": ISSUER, "aud": AUDIENCE, "exp": slot_end},
                              qr_key, algorithm="HS256")
        else:
            identity = call("/auth/login", payload=credentials[customer], method="POST")[1]
            image = call(f"/customer/bookings/{booking_ids[customer]}/qr",
                         token=identity["access_token"], binary=True)[1]
            code = decode_qr(image)
        return call(f"/shops/{shop_id}/tokens/verify", token=token, method="POST",
                    payload={"code": code}, expected=expected)

    browser_shop, race_shop = shops
    assert race(lambda token: verify(race_shop.id, "customer3", token), staff_tokens) == [200, 200]
    verify(race_shop.id, "customer4", staff_tokens[1])
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(QueueRecord).where(QueueRecord.shop_id == race_shop.id)) == 2

    endpoint = f"/shops/{race_shop.id}/queue"
    assert race(lambda token: call(f"{endpoint}/call-next", token=token, method="POST", expected=None),
                staff_tokens) == [200, 409]
    state = call(endpoint, token=staff_tokens[0])[1]
    assert state["waiting_count"] == 1 and state["serving"]["token_number"].endswith("-001")
    first = state["serving"]["id"]
    assert race(lambda token: call(f"{endpoint}/{first}/finish", token=token, method="POST",
                                  payload={"disposition": "COMPLETED"}), staff_tokens) == [200, 200]
    second = call(f"{endpoint}/call-next", token=staff_tokens[1], method="POST")[1]["serving"]
    stale = call(f"{endpoint}/{first}/finish", token=staff_tokens[0], method="POST",
                 payload={"disposition": "COMPLETED"})[1]
    assert stale["serving"]["id"] == second["id"] and stale["completed_count"] == 1
    assert call(f"/shops/{browser_shop.id}/queue", token=staff_tokens[0])[1]["waiting_count"] == 0

    for customer in ("customer1", "customer2"):
        verify(browser_shop.id, customer, staff_tokens[0])
    print(json.dumps({
        "shop_id": str(browser_shop.id), "staff": credentials["staff1"],
        "customer": credentials["customer2"], "booking_id": str(booking_ids["customer2"]),
        "first": f"{browser_shop.code}-{day:%Y%m%d}-001", "second": f"{browser_shop.code}-{day:%Y%m%d}-002",
    }))


def cleanup(engine, run):
    with Session(engine) as db:
        user_ids = db.scalars(select(User.id).where(User.email.startswith(f"phase6-{run}-", autoescape=True))).all()
        shop_ids = db.scalars(select(Shop.id).where(Shop.code.in_([f"Q1-{run}", f"Q2-{run}"]))).all()
        for table in (WaitObservation, QueueRecord, TokenBooking, BookingSlot):
            db.execute(delete(table).where(table.shop_id.in_(shop_ids)))
        db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(user_ids)))
        for table in (RationCard, AuthSession, ShopAssignment):
            db.execute(delete(table).where(table.user_id.in_(user_ids)))
        db.execute(delete(Notification).where(Notification.user_id.in_(user_ids)))
        db.execute(delete(User).where(User.id.in_(user_ids)))
        db.execute(delete(Shop).where(Shop.id.in_(shop_ids)))
        db.execute(delete(District).where(District.name == f"Phase 6 test district {run}"))
        db.commit()


if __name__ == "__main__":
    action, identifier = sys.argv[1:]
    assert re.fullmatch(r"[0-9a-f]{12}", identifier)
    settings = load_settings()
    engine = build_engine(settings.database_url)
    try:
        if action == "prepare":
            prepare(engine, identifier, settings.token_qr_key)
        elif action == "cleanup":
            cleanup(engine, identifier)
            print("Removed disposable queue fixtures.")
        else:
            raise ValueError("Use prepare or cleanup")
    finally:
        engine.dispose()
