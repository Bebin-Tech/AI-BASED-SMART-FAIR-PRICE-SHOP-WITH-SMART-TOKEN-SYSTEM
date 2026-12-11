"""Run the portal layout audit with disposable records on Vercel."""

from datetime import UTC, datetime, timedelta
import json
import os
from secrets import token_hex
import subprocess
import sys
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

import postgres_distribution_smoke as distribution
from vercel_e2e import PRODUCTION, ROOT, captured_fixture
from app.core.config import load_settings
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import Commodity, MonthlyEntitlement, RationCard
from app.models.engagement import Complaint, ComplaintCategory, ComplaintStatus, Notification
from app.models.identity import Shop, User
from app.models.inventory import Distribution, DistributionItem, Inventory
from app.models.queue import QueueRecord, QueueStatus
from app.services.bookings import number_label, service_today


def add_module_records(db, fixture, run):
    shop = db.get(Shop, fixture["shop_id"])
    customer = db.scalar(select(User).where(User.email == fixture["customer"]["email"]))
    staff = db.scalar(select(User).where(User.email == fixture["staff"]["email"]))
    serving_customer = db.scalar(select(User).where(User.email == f"phase8-{run}-racecustomer@example.com"))
    card = db.scalar(select(RationCard).where(RationCard.user_id == customer.id))
    serving_card = db.scalar(select(RationCard).where(RationCard.user_id == serving_customer.id))
    now = datetime.now(UTC)
    day = service_today(now)
    month = day.replace(day=1)
    current = BookingSlot(shop_id=shop.id, service_date=day, starts_at=now - timedelta(minutes=5),
                          ends_at=now + timedelta(minutes=30), capacity=10)
    future = BookingSlot(shop_id=shop.id, service_date=day + timedelta(days=1), starts_at=now + timedelta(days=1),
                         ends_at=now + timedelta(days=1, minutes=30), capacity=10)
    complaint = Complaint(customer_id=customer.id, shop_id=shop.id, category=ComplaintCategory.SERVICE,
                          subject="Collection counter service", description="Please confirm opening hours. " * 8,
                          status=ComplaintStatus.OPEN)
    db.add_all([current, future, complaint])
    db.flush()
    booked = TokenBooking(customer_id=customer.id, ration_card_id=card.id, shop_id=shop.id, slot_id=future.id,
                          service_date=future.service_date, daily_number=1, status=TokenStatus.BOOKED)
    completed = TokenBooking(customer_id=customer.id, ration_card_id=card.id, shop_id=shop.id, slot_id=current.id,
                             service_date=day, daily_number=1, status=TokenStatus.COMPLETED)
    db.add_all([booked, completed])
    db.flush()
    serving = TokenBooking(customer_id=serving_customer.id, ration_card_id=serving_card.id, shop_id=shop.id,
                           slot_id=current.id, service_date=day, daily_number=2, status=TokenStatus.NOW_SERVING)
    receipt = Distribution(booking_id=completed.id, shop_id=shop.id, actor_id=staff.id, month=month,
                           receipt_number=f"TEST-{run}", token_number=number_label(shop, completed), shop_name=shop.name)
    db.add_all([serving, receipt])
    db.flush()
    entry = QueueRecord(booking_id=serving.id, shop_id=shop.id, service_date=day, status=QueueStatus.NOW_SERVING,
                        checked_in_at=now - timedelta(minutes=3), called_at=now)
    commodity = db.get(Commodity, UUID(fixture["rice"]))
    db.add_all([
        entry,
        DistributionItem(distribution_id=receipt.id, commodity_id=commodity.id, commodity_name=commodity.name,
                         unit=commodity.unit, quantity=3),
        Inventory(shop_id=shop.id, commodity_id=commodity.id, on_hand=15, low_stock_level=2),
        MonthlyEntitlement(ration_card_id=card.id, commodity_id=commodity.id, month=month,
                           allocated_quantity=12, distributed_quantity=3),
        Notification(user_id=customer.id, kind="booking_confirmed", event_id=booked.id, target_id=booked.id),
    ])
    db.flush()
    return {"booking": str(booked.id), "receipt": str(receipt.id), "entry": str(entry.id),
            "complaint": str(complaint.id), "customer_id": str(customer.id)}


def main():
    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_UNPOOLED"]
    engine = build_engine(load_settings().database_url)
    run = token_hex(6)
    print(f"Vercel layout fixture identifier: {run}", flush=True)
    distribution.BASE = PRODUCTION + "/api/v1"
    try:
        fixture = captured_fixture(distribution, engine, run)
        with Session(engine) as db, db.begin():
            fixture.update(add_module_records(db, fixture, run))
        env = {key: value for key, value in os.environ.items() if not key.startswith(
            ("DATABASE_", "POSTGRES_", "NEON_", "AWS_", "PG", "VERCEL_", "JWT_", "RATION_CARD_", "TOKEN_QR_")
        )}
        env.update(FPS_E2E_BASE_URL=PRODUCTION, FPS_E2E_LAYOUT_FIXTURE=json.dumps(fixture))
        env.setdefault("PLAYWRIGHT_CHROMIUM_CHANNEL", "msedge")
        return subprocess.run(
            ["node", "node_modules/@playwright/test/cli.js", "test", "vercel-module-layout.spec.js",
             "--timeout=140000", *sys.argv[1:]], cwd=ROOT / "frontend", env=env,
        ).returncode
    finally:
        try:
            with Session(engine) as db, db.begin():
                shops = select(Shop.id).where(Shop.code == f"D1-{run}")
                db.execute(delete(Complaint).where(Complaint.shop_id.in_(shops)))
            distribution.cleanup(engine, run)
        finally:
            engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
