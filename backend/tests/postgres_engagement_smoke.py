"""Disposable users and shop for browser testing against local PostgreSQL."""
import json
import re
import sys
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.engagement import Complaint, ComplaintCategory, ComplaintResponse, ComplaintStatus, Notification
from app.models.identity import AuditLog, AuthSession, District, Role, Shop, ShopAssignment, User


def prepare(db, run):
    password = token_urlsafe(24)
    hashed = passwords.hash(password)
    district = District(name=f"Phase 11 test district {run}")
    db.add(district)
    db.flush()
    shop = Shop(district_id=district.id, code=f"COM-{run}", name=f"Complaint test shop {run}")
    db.add(shop)
    db.flush()
    data = {"shop_name": shop.name}
    for name, role in (("customer", Role.CUSTOMER), ("admin", Role.SHOP_ADMIN)):
        email = f"phase11-{run}-{name}@example.com"
        user = User(email=email, password_hash=hashed, role=role)
        db.add(user)
        db.flush()
        if role == Role.SHOP_ADMIN:
            db.add(ShopAssignment(shop_id=shop.id, user_id=user.id))
        else:
            db.add(Complaint(shop_id=shop.id, customer_id=user.id, category=ComplaintCategory.SERVICE,
                subject="Overdue test complaint", description="Earlier service issue", status=ComplaintStatus.OPEN,
                created_at=datetime.now(UTC) - timedelta(days=4)))
        data[name] = {"email": email, "password": password}
    return data


def cleanup(db, run):
    users = select(User.id).where(User.email.startswith(f"phase11-{run}-", autoescape=True))
    complaints = select(Complaint.id).where(Complaint.customer_id.in_(users))
    db.execute(delete(ComplaintResponse).where(ComplaintResponse.complaint_id.in_(complaints)))
    db.execute(delete(Complaint).where(Complaint.customer_id.in_(users)))
    db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(users)))
    for model in (Notification, AuthSession, ShopAssignment):
        db.execute(delete(model).where(model.user_id.in_(users)))
    db.execute(delete(User).where(User.id.in_(users)))
    db.execute(delete(Shop).where(Shop.code == f"COM-{run}"))
    db.execute(delete(District).where(District.name == f"Phase 11 test district {run}"))


if __name__ == "__main__":
    action, identifier = sys.argv[1:]
    assert re.fullmatch(r"[0-9a-f]{12}", identifier)
    engine = build_engine(load_settings().database_url)
    try:
        match action:
            case "prepare":
                with Session(engine) as db, db.begin():
                    data = prepare(db, identifier)
                print(json.dumps(data))
            case "cleanup":
                with Session(engine) as db, db.begin():
                    cleanup(db, identifier)
            case _:
                raise ValueError("Use prepare or cleanup")
    finally:
        engine.dispose()
