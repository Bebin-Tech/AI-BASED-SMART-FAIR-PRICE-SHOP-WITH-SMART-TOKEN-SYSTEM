"""Create or remove disposable PostgreSQL records for government browser tests."""
import json
import re
import sys
from datetime import timedelta
from secrets import token_hex, token_urlsafe

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import Commodity, RationCard
from app.models.identity import AuditLog, AuthSession, District, Role, Shop, User
from app.models.inventory import Distribution, DistributionItem, Inventory
from app.services.bookings import now_utc, service_today


def prepare(db, run, *, risk=False):
    password = token_urlsafe(24)
    admin = User(email=f"phase12-{run}-admin@example.com", role=Role.GOVERNMENT_ADMIN,
                 password_hash=passwords.hash(password))
    customer = User(email=f"phase12-{run}-customer@example.com", role=Role.CUSTOMER)
    district = District(name=f"Report district {run}")
    rice = Commodity(code=f"RPT-{run}", name=f"Report rice {run}", unit="kg")
    db.add_all([admin, customer, district, rice])
    db.flush()
    shop = Shop(district_id=district.id, code=f"RPT-{run}", name=f"Report shop {run}")
    db.add(shop)
    db.flush()
    now = now_utc()
    day = service_today(now)
    card = RationCard(user_id=customer.id, number_digest=token_hex(32), number_suffix="0001", household_size=2)
    slot = BookingSlot(shop_id=shop.id, service_date=day, starts_at=now - timedelta(minutes=30),
                       ends_at=now + timedelta(minutes=30), capacity=5)
    stock = Inventory(shop_id=shop.id, commodity_id=rice.id, on_hand=3, low_stock_level=5)
    db.add_all([card, slot, stock])
    db.flush()
    booking = TokenBooking(shop_id=shop.id, slot_id=slot.id, ration_card_id=card.id, customer_id=customer.id,
                           service_date=day, daily_number=1, status=TokenStatus.COMPLETED)
    db.add(booking)
    db.flush()
    receipt = Distribution(booking_id=booking.id, shop_id=shop.id, actor_id=admin.id, month=day.replace(day=1),
                           receipt_number=f"RPT-{run}-001", token_number=f"RPT-{run}-001", shop_name=shop.name)
    db.add(receipt)
    db.flush()
    db.add(DistributionItem(distribution_id=receipt.id, commodity_id=rice.id, commodity_name=rice.name,
                            unit="kg", quantity=2))
    result = {"email": admin.email, "password": password, "district": district.name, "shop": shop.name,
            "commodity": rice.name, "day": day.isoformat()}
    if risk:
        for number in range(2, 12):
            another = TokenBooking(shop_id=shop.id, slot_id=slot.id, ration_card_id=card.id,
                                   customer_id=customer.id, service_date=day, daily_number=number,
                                   status=TokenStatus.COMPLETED)
            db.add(another)
            db.flush()
            followup = Distribution(booking_id=another.id, shop_id=shop.id, actor_id=admin.id, month=receipt.month,
                                    receipt_number=f"RPT-{run}-{number:03}", token_number=f"RPT-{run}-{number:03}",
                                    shop_name=shop.name, created_at=now - timedelta(minutes=12 - number))
            db.add(followup)
            db.flush()
            db.add(DistributionItem(distribution_id=followup.id, commodity_id=rice.id, commodity_name=rice.name,
                                    unit="kg", quantity=2))
        receipt.created_at = now
        db.get(DistributionItem, (receipt.id, rice.id)).quantity = 35
        result.update(shop_id=str(shop.id), alert_id=str(receipt.id))
    return result


def cleanup(db, run):
    users = select(User.id).where(User.email.startswith(f"phase12-{run}-", autoescape=True))
    shops = select(Shop.id).where(Shop.code == f"RPT-{run}")
    receipts = select(Distribution.id).where(Distribution.shop_id.in_(shops))
    db.execute(delete(DistributionItem).where(DistributionItem.distribution_id.in_(receipts)))
    for model in (Distribution, Inventory, TokenBooking, BookingSlot):
        db.execute(delete(model).where(model.shop_id.in_(shops)))
    for model in (RationCard, AuthSession):
        db.execute(delete(model).where(model.user_id.in_(users)))
    db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(users)))
    db.execute(delete(User).where(User.id.in_(users)))
    db.execute(delete(Shop).where(Shop.code == f"RPT-{run}"))
    db.execute(delete(District).where(District.name == f"Report district {run}"))
    db.execute(delete(Commodity).where(Commodity.code == f"RPT-{run}"))


if __name__ == "__main__":
    action, identifier = sys.argv[1:]
    assert re.fullmatch(r"[0-9a-f]{12}", identifier)
    engine = build_engine(load_settings().database_url)
    try:
        if action == "prepare":
            with Session(engine) as db, db.begin():
                result = prepare(db, identifier)
            print(json.dumps(result))
        elif action == "cleanup":
            with Session(engine) as db, db.begin():
                cleanup(db, identifier)
        else:
            raise ValueError("Use prepare or cleanup")
    finally:
        engine.dispose()
