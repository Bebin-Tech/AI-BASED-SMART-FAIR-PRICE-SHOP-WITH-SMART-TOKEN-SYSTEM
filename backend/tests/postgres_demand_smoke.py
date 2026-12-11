"""Use disposable recorded-distribution history to verify the live forecast API."""

import csv
import json
import re
import sys
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from secrets import token_hex, token_urlsafe
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import Commodity, RationCard
from app.models.engagement import Notification
from app.models.identity import AuditLog, AuthSession, District, Role, Shop, ShopAssignment, User
from app.models.inventory import Distribution, DistributionItem, Inventory, StockKind, StockTransaction
from app.services import bookings, demand

BASE = "http://127.0.0.1:8000/api/v1"
D = Decimal


def request(path, *, token=None, payload=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    submitted = None if payload is None else json.dumps(payload).encode()
    try:
        response = urlopen(Request(BASE + path, headers=headers, data=submitted), timeout=12)
    except HTTPError as error:
        response = error
    with response:
        assert response.status == expected, f"{path}: got {response.status}, expected {expected}"
        return json.load(response) if response.headers.get_content_type() == "application/json" else response.read()


def prepare(engine, run):
    today = bookings.service_today(bookings.now_utc())
    month = today.replace(day=1)
    password = token_urlsafe(30)
    hashed = passwords.hash(password)
    accounts = {
        role: {"email": f"phase10-{run}-{role}@example.com", "password": password}
        for role in ("admin", "staff", "customer", "government")
    }
    with Session(engine, expire_on_commit=False) as db:
        district = District(name=f"Phase 10 fixture district {run}")
        db.add(district)
        db.flush()
        shop = Shop(district_id=district.id, name=f"Forecast test shop {run}", code=f"FC-{run}")
        rice = Commodity(code=f"FCRICE-{run.upper()}", name="Forecast rice", name_ta="அரிசி", unit="kg")
        dal = Commodity(code=f"FCDAL-{run.upper()}", name="Forecast dal", unit="kg")
        db.add_all([shop, rice, dal])
        db.flush()
        ids = {}
        for label, role in (("admin", Role.SHOP_ADMIN), ("staff", Role.SHOP_STAFF), ("customer", Role.CUSTOMER),
                            ("government", Role.GOVERNMENT_ADMIN)):
            user = User(email=accounts[label]["email"], password_hash=hashed, role=role)
            db.add(user)
            db.flush()
            ids[label] = user.id
            if role in (Role.SHOP_ADMIN, Role.SHOP_STAFF):
                db.add(ShopAssignment(shop_id=shop.id, user_id=user.id))
        card = RationCard(user_id=ids["customer"], number_digest=token_hex(32), number_suffix="7562", household_size=2)
        db.add(card)
        db.flush()
        opening_at = demand.month_start(demand.shift_month(month, -13))
        db.add_all([
            Inventory(shop_id=shop.id, commodity_id=rice.id, on_hand=D("10"), low_stock_level=D("5"), created_at=opening_at),
            Inventory(shop_id=shop.id, commodity_id=dal.id, on_hand=D("2"), low_stock_level=D("3")),
            StockTransaction(shop_id=shop.id, commodity_id=rice.id, actor_id=ids["admin"], request_id=uuid4(),
                             kind=StockKind.INCOMING, quantity_delta=D("112"), balance_after=D("112"), created_at=opening_at),
        ])
        balance = D("112")
        for offset, count in ((-3, "20"), (-2, "30"), (-1, "40"), (0, "12")):
            day = demand.shift_month(month, offset)
            issued_at = demand.month_start(day) + timedelta(hours=2)
            slot = BookingSlot(shop_id=shop.id, service_date=day, starts_at=issued_at,
                               ends_at=issued_at + timedelta(hours=1), capacity=2)
            db.add(slot)
            db.flush()
            booking = TokenBooking(customer_id=ids["customer"], ration_card_id=card.id, shop_id=shop.id,
                                   slot_id=slot.id, service_date=day, daily_number=1, status=TokenStatus.COMPLETED)
            db.add(booking)
            db.flush()
            receipt = Distribution(booking_id=booking.id, shop_id=shop.id, actor_id=ids["admin"], month=day,
                                   token_number=f"FC-{run}-{offset}", receipt_number=f"R-FC-{run}-{offset}",
                                   shop_name=shop.name, created_at=issued_at)
            db.add(receipt)
            db.flush()
            amount = D(count)
            balance -= amount
            db.add_all([
                DistributionItem(distribution_id=receipt.id, commodity_id=rice.id, commodity_name=rice.name,
                                 unit="kg", quantity=amount),
                StockTransaction(shop_id=shop.id, commodity_id=rice.id, actor_id=ids["admin"],
                                 distribution_id=receipt.id, kind=StockKind.DISTRIBUTION,
                                 quantity_delta=-amount, balance_after=balance, created_at=issued_at),
            ])
        db.commit()

    token = request("/auth/login", payload=accounts["admin"])["access_token"]
    staff_token = request("/auth/login", payload=accounts["staff"])["access_token"]
    endpoint = f"/shops/{shop.id}/demand-forecast"
    request(endpoint, token=staff_token, expected=403)
    listing = request(endpoint, token=token)
    expected = next(item for item in listing["items"] if item["commodity"]["id"] == str(rice.id))
    assert expected["forecast"]["expected_remaining"] == "18.000"
    assert expected["forecast"]["shortage_quantity"] == "8.000"
    assert expected["forecast"]["recommended_replenishment"] == "13.000"
    assert request(f"{endpoint}/{rice.id}", token=token)["history"][-1]["closing"] == "22.000"
    exported = request(f"{endpoint}.csv", token=token).decode("utf-8-sig")
    report = list(csv.DictReader(StringIO(exported)))
    assert report[1]["Recommended replenishment"] == "13.000"
    print(json.dumps({"admin": accounts["admin"], "staff": accounts["staff"], "government": accounts["government"],
                      "shop_name": shop.name, "district_name": district.name}))


def cleanup(engine, run):
    with Session(engine) as db:
        users = db.scalars(select(User.id).where(User.email.startswith(f"phase10-{run}-", autoescape=True))).all()
        shops = db.scalars(select(Shop.id).where(Shop.code == f"FC-{run}")).all()
        receipts = select(Distribution.id).where(Distribution.shop_id.in_(shops))
        db.execute(delete(DistributionItem).where(DistributionItem.distribution_id.in_(receipts)))
        for table in (StockTransaction, Distribution, Inventory, TokenBooking, BookingSlot):
            db.execute(delete(table).where(table.shop_id.in_(shops)))
        db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(users)))
        for table in (RationCard, AuthSession, ShopAssignment):
            db.execute(delete(table).where(table.user_id.in_(users)))
        db.execute(delete(Notification).where(Notification.user_id.in_(users)))
        db.execute(delete(User).where(User.id.in_(users)))
        db.execute(delete(Commodity).where(Commodity.code.in_([f"FCRICE-{run.upper()}", f"FCDAL-{run.upper()}"])))
        db.execute(delete(Shop).where(Shop.id.in_(shops)))
        db.execute(delete(District).where(District.name == f"Phase 10 fixture district {run}"))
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
            print("Removed disposable forecast fixtures.")
        else:
            raise ValueError("Use prepare or cleanup")
    finally:
        engine.dispose()
