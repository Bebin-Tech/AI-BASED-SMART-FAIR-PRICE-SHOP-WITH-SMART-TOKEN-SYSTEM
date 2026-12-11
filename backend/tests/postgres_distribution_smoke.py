"""Verify stock and distribution concurrency against the local PostgreSQL API."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import Commodity, CustomerProfile, HouseholdRepresentative, MonthlyEntitlement, RationCard
from app.models.engagement import Notification
from app.models.identity import AuditLog, AuthSession, District, Role, Shop, ShopAssignment, User
from app.models.inventory import Distribution, DistributionItem, Inventory, StockTransaction
from app.models.queue import QueueRecord, QueueStatus
from app.models.prediction import WaitObservation
from app.services.bookings import service_today

BASE = "http://127.0.0.1:8000/api/v1"


def call(path, *, token=None, data=None, method="GET", expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(data).encode() if data is not None else None
    try:
        result = urlopen(Request(BASE + path, data=payload, method=method, headers=headers), timeout=15)
    except HTTPError as error:
        result = error
    with result:
        assert expected is None or result.status == expected, f"{method} {path}: got {result.status}, expected {expected}"
        return result.status, json.load(result)


def race(commands):
    gate = Barrier(len(commands))

    def invoke(command):
        gate.wait(timeout=7)
        return command()

    with ThreadPoolExecutor(max_workers=len(commands)) as pool:
        return list(pool.map(invoke, commands))


def prepare(engine, run):
    now = datetime.now(UTC)
    day = service_today(now)
    month = day.replace(day=1).isoformat()
    password = token_urlsafe(28)
    password_hash = passwords.hash(password)
    roles = {"government": Role.GOVERNMENT_ADMIN, "admin": Role.SHOP_ADMIN, "staff": Role.SHOP_STAFF,
             "race1": Role.SHOP_ADMIN, "race2": Role.SHOP_STAFF, "customer": Role.CUSTOMER, "racecustomer": Role.CUSTOMER}
    accounts = {name: {"email": f"phase8-{run}-{name}@example.com", "password": password} for name in roles}
    users = {}
    entries = {}
    with Session(engine, expire_on_commit=False) as db:
        district = District(name=f"Phase 8 test district {run}")
        db.add(district)
        db.flush()
        browser_shop, race_shop = [Shop(district_id=district.id, code=f"D{index}-{run}", name=f"Distribution shop {index} {run}")
                                   for index in (1, 2)]
        db.add_all([browser_shop, race_shop])
        db.flush()
        for name, role in roles.items():
            user = User(email=accounts[name]["email"], password_hash=password_hash, role=role)
            db.add(user)
            db.flush()
            users[name] = user.id
            shop = race_shop if name.startswith("race") else browser_shop
            if role in (Role.SHOP_ADMIN, Role.SHOP_STAFF):
                db.add(ShopAssignment(user_id=user.id, shop_id=shop.id))
            if role == Role.CUSTOMER:
                card = RationCard(user_id=user.id, number_digest=token_hex(32), number_suffix="5521", household_size=2)
                db.add_all([card, CustomerProfile(user_id=user.id, full_name="Test ration customer",
                                                 district_id=district.id, locality="Fixture locality")])
                if name == "customer":
                    continue
                slot = BookingSlot(shop_id=shop.id, service_date=day, starts_at=now - timedelta(minutes=2),
                                   ends_at=now + timedelta(minutes=25), capacity=2)
                db.add(slot)
                db.flush()
                booking = TokenBooking(customer_id=user.id, ration_card_id=card.id, shop_id=shop.id, slot_id=slot.id,
                                       service_date=day, daily_number=1, status=TokenStatus.NOW_SERVING, confirmed_at=now)
                db.add(booking)
                db.flush()
                entry = QueueRecord(booking_id=booking.id, shop_id=shop.id, service_date=day, status=QueueStatus.NOW_SERVING,
                                    checked_in_at=now, called_at=now)
                db.add(entry)
                db.flush()
                entries[name] = entry.id
        db.commit()

    keys = {name: call("/auth/login", data=accounts[name], method="POST")[1]["access_token"]
            for name in ("government", "race1", "race2", "racecustomer")}
    rice, wheat = [call("/catalog/commodities", token=keys["government"], method="POST", expected=201,
                        data={"name": f"Test {name.lower()}", "code": f"{name}-{run}", "unit": "kg"})[1]
                   for name in ("RICE", "WHEAT")]
    base = f"/shops/{race_shop.id}"
    for item, quantity in ((rice, "20"), (wheat, "2")):
        call(f"{base}/inventory/{item['id']}", token=keys["race1"], method="PUT", data={"low_stock_level": "2"})
        call(f"{base}/stock-transactions", token=keys["race1"], method="POST", data={
            "request_id": str(uuid4()), "commodity_id": item["id"], "quantity_delta": quantity,
            "kind": "INCOMING", "reason": "Disposable received stock",
        })
        call(f"{base}/customers/{users['racecustomer']}/allocations", token=keys["race1"], method="PUT",
             data={"commodity_id": item["id"], "month": month, "allocated_quantity": "12.250"})

    def adjust():
        return call(f"{base}/stock-transactions", token=keys["race1"], method="POST", expected=None, data={
            "request_id": str(uuid4()), "commodity_id": rice["id"], "quantity_delta": "-11",
            "kind": "ADJUSTMENT", "reason": "Concurrent adjustment test",
        })

    assert sorted(status for status, _ in race([adjust, adjust])) == [200, 409]
    endpoint = f"{base}/queue/{entries['racecustomer']}/distribution"
    call(endpoint, token=keys["race2"], method="POST", expected=409, data={"items": [
        {"commodity_id": rice["id"], "quantity": "3.125"}, {"commodity_id": wheat["id"], "quantity": "3"},
    ]})
    current = call(f"{base}/inventory", token=keys["race1"])[1]["items"]
    assert [row["on_hand"] for row in current] == ["9.000", "2.000"]
    assert call(f"{base}/distributions", token=keys["race2"])[1]["items"] == []

    def distribute(name):
        return call(endpoint, token=keys[name], method="POST", data={"items": [
            {"commodity_id": rice["id"], "quantity": "3.125"}, {"commodity_id": wheat["id"], "quantity": "1.500"},
        ]})

    results = race([lambda: distribute("race1"), lambda: distribute("race2")])
    assert results[0] == results[1]
    receipt = results[0][1]
    call(endpoint, token=keys["race2"], method="POST", expected=409,
         data={"items": [{"commodity_id": rice["id"], "quantity": "1"}]})
    assert len(call(f"{base}/distributions", token=keys["race2"])[1]["items"]) == 1
    assert call(f"/distributions/{receipt['id']}/receipt", token=keys["racecustomer"])[1] == receipt
    current = call(f"{base}/inventory", token=keys["race1"])[1]["items"]
    assert [row["on_hand"] for row in current] == ["5.875", "0.500"]
    ledger = call(f"{base}/stock-transactions", token=keys["race1"])[1]["items"]
    assert len([row for row in ledger if row["kind"] == "DISTRIBUTION"]) == 2
    balance = call("/customer/entitlements", token=keys["racecustomer"])[1]["items"]
    assert [row["remaining_quantity"] for row in balance] == ["9.125", "10.750"]
    print(json.dumps({
        "shop_id": str(browser_shop.id), "district": district.name, "shop_code": browser_shop.code,
        "rice": rice["id"], "rice_name": rice["name"], "government": accounts["government"],
        "admin": accounts["admin"], "staff": accounts["staff"], "customer": accounts["customer"],
        "representative": accounts["racecustomer"], "representative_id": str(users["racecustomer"]),
        "assistant_shop_code": race_shop.code,
    }))


def cleanup(engine, run):
    with Session(engine) as db:
        users = db.scalars(select(User.id).where(User.email.startswith(f"phase8-{run}-", autoescape=True))).all()
        shop_ids = db.scalars(select(Shop.id).where(Shop.code.in_([f"D1-{run}", f"D2-{run}"]))).all()
        card_ids = select(RationCard.id).where(RationCard.user_id.in_(users))
        db.execute(delete(HouseholdRepresentative).where(HouseholdRepresentative.card_id.in_(card_ids)))
        receipt_ids = select(Distribution.id).where(Distribution.shop_id.in_(shop_ids))
        db.execute(delete(DistributionItem).where(DistributionItem.distribution_id.in_(receipt_ids)))
        for table in (StockTransaction, Distribution, Inventory, WaitObservation, QueueRecord, TokenBooking, BookingSlot):
            db.execute(delete(table).where(table.shop_id.in_(shop_ids)))
        db.execute(delete(MonthlyEntitlement).where(MonthlyEntitlement.ration_card_id.in_(card_ids)))
        db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(users)))
        for table in (RationCard, CustomerProfile, AuthSession, ShopAssignment):
            db.execute(delete(table).where(table.user_id.in_(users)))
        db.execute(delete(Notification).where(Notification.user_id.in_(users)))
        db.execute(delete(User).where(User.id.in_(users)))
        db.execute(delete(Commodity).where(Commodity.code.in_([f"RICE-{run.upper()}", f"WHEAT-{run.upper()}"])))
        db.execute(delete(Shop).where(Shop.id.in_(shop_ids)))
        db.execute(delete(District).where(District.name == f"Phase 8 test district {run}"))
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
            print("Removed disposable distribution fixtures.")
        else:
            raise ValueError("Use prepare or cleanup")
    finally:
        engine.dispose()
