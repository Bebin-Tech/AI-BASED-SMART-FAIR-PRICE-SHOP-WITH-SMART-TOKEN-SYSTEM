from datetime import UTC, datetime
from secrets import token_hex
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import RationCard
from app.models.identity import AuditLog, Role, User
from app.models.inventory import Distribution
from app.services.bookings import service_today
from app.services.demand import shift_month
from test_booking import bearer, fixture
from test_inventory import catalog_admin


def test_approval_suppression_public_projection_and_withdrawal(fixture, monkeypatch):
    client, shop, _, _, _ = fixture
    government = catalog_admin(client)
    operator = bearer(client, "admin")
    month = shift_month(service_today(datetime.now(UTC)).replace(day=1), -1)
    path = f"/api/v1/government/transparency/{month}"
    public = "/api/v1/public/statistics"
    job = "/api/v1/cron/publication-eligibility"
    monkeypatch.setenv("CRON_SECRET", "local-cron-test-key")
    cron = {"Authorization": "Bearer local-cron-test-key"}
    assert client.get(job).status_code == 401
    assert client.get(job, headers=operator).status_code == 401
    assert client.get(job, headers=cron).json()["eligible_months"] == 0
    assert client.get(path).status_code == 401
    assert client.get(path, headers=operator).status_code == 403
    assert client.get(path, headers=government).json()["candidate"] is None
    assert client.post(path, headers=government, json={"distributions": 0, "participating_shops": None}).status_code == 409
    now = datetime.now(UTC)
    with Session(client.app.state.engine) as db, db.begin():
        actor = User(role=Role.SHOP_STAFF)
        slot = BookingSlot(shop_id=UUID(shop), service_date=month, starts_at=now, ends_at=now.replace(year=now.year + 1), capacity=11)
        db.add_all([actor, slot])
        db.flush()
        for index in range(11):
            user = User(role=Role.CUSTOMER)
            db.add(user)
            db.flush()
            card = RationCard(user_id=user.id, number_digest=token_hex(32), number_suffix="0000", household_size=1)
            db.add(card)
            db.flush()
            booking = TokenBooking(customer_id=user.id, ration_card_id=card.id, shop_id=UUID(shop),
                slot_id=slot.id, service_date=month, daily_number=index + 1, status=TokenStatus.COMPLETED)
            db.add(booking)
            db.flush()
            db.add(Distribution(booking_id=booking.id, shop_id=UUID(shop), actor_id=actor.id, month=month,
                receipt_number=f"PUBLIC-TEST-{index}", token_number=f"PRIVATE-TOKEN-{index}", shop_name="Private fixture shop"))
    candidate = client.get(path, headers=government).json()["candidate"]
    assert candidate == {"distributions": 10, "participating_shops": None}
    assert client.get(job, headers=cron).json() == {
        "months_checked": 12, "eligible_months": 1, "notifications_created": 1,
    }
    assert client.get(job, headers=cron).json()["notifications_created"] == 0
    notices = client.get("/api/v1/notifications", headers=government).json()["items"]
    assert [notice["kind"] for notice in notices] == ["publication_eligible"]
    assert notices[0]["target_id"].endswith(month.strftime("%Y%m"))
    assert client.get("/api/v1/notifications", headers=operator).json()["items"] == []
    assert client.get(public).json() == []
    assert client.post(path, headers=government, json={**candidate, "distributions": 15}).status_code == 409
    assert client.post(path, headers=government, json=candidate).status_code == 201
    response = client.get(public)
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == [{"month": month.isoformat(), **candidate}]
    assert client.get(job, headers=cron).json()["eligible_months"] == 0
    assert client.delete(path, headers=operator).status_code == 403
    assert client.delete(path, headers=government).status_code == 204
    assert client.get(public).json() == []
    assert client.post(path, headers=government, json=candidate).status_code == 409
    assert client.get(job, headers=cron).json()["eligible_months"] == 0


def test_audit_csv_permission_bounds_content_and_spreadsheet_escaping(fixture):
    client, _, _, _, _ = fixture
    gov = catalog_admin(client)
    operator = bearer(client, "admin")
    path = "/api/v1/government/audit.csv"
    with Session(client.app.state.engine) as db, db.begin():
        db.add(AuditLog(action="=test"))
    assert client.get(path).status_code == 401
    assert client.get(path, headers=operator).status_code == 403
    assert client.get(path, headers=gov, params={"start": "2000-01-01", "end": "2026-01-01"}).status_code == 422
    assert client.get(path, headers=gov, params={"start": "0001-01-01", "end": "0001-01-01"}).status_code == 422
    report = client.get(path, headers=gov)
    assert report.status_code == 200 and report.headers["cache-control"] == "no-store"
    assert "attachment" in report.headers["content-disposition"]
    assert "Event ID,Timestamp UTC,Action,Actor ID,Target ID" in report.text
    assert "'=test" in report.text
    assert "auth.login" not in report.text
    assert any(row["action"] == "audit.downloaded" for row in client.get("/api/v1/government/audit", headers=gov).json())
