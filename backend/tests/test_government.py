from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.booking import TokenBooking, TokenStatus
from app.models.customer import Commodity
from app.models.identity import Shop, User
from app.models.inventory import Distribution, DistributionItem, Inventory
from app.models.queue import QueueRecord, QueueStatus
from test_booking import add_slot, bearer, fixture, reserve
from test_inventory import catalog_admin

ROOT = "/api/v1/government"


def test_government_report_permissions_filters_and_exports(fixture):
    client, first, second, day, clock = fixture
    government = catalog_admin(client)
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    customer = bearer(client, "reportbuyer", register=True)
    slot = add_slot(client, first, admin, day).json()
    booking = reserve(client, customer, slot["id"]).json()
    start = datetime.fromisoformat(booking["starts_at"])
    clock[0] = start + timedelta(minutes=20)
    with Session(client.app.state.engine, expire_on_commit=False) as db, db.begin():
        token = db.scalar(select(TokenBooking))
        token.status = TokenStatus.COMPLETED
        actor = db.scalar(select(User).where(User.email == "staff@example.com"))
        other_shop = db.scalar(select(Shop).where(Shop.code == "S2"))
        other_shop.is_active = False
        rice = Commodity(code="RICE", name="Rice", unit="kg")
        oil = Commodity(code="OIL", name="Oil", unit="L")
        db.add_all([rice, oil])
        db.flush()
        db.add_all([
            Inventory(shop_id=token.shop_id, commodity_id=rice.id, on_hand=Decimal("2.5"), low_stock_level=3),
            Inventory(shop_id=token.shop_id, commodity_id=oil.id, on_hand=10, low_stock_level=2),
            Inventory(shop_id=other_shop.id, commodity_id=rice.id, on_hand=100, low_stock_level=3),
            QueueRecord(shop_id=token.shop_id, booking_id=token.id, service_date=token.service_date,
                checked_in_at=start, called_at=start + timedelta(minutes=8), status=QueueStatus.COMPLETED),
        ])
        distribution = Distribution(booking_id=token.id, shop_id=token.shop_id, actor_id=actor.id,
            month=token.service_date.replace(day=1), receipt_number="REGION-0001", token_number="S1-001",
            shop_name="First shop")
        db.add(distribution)
        db.flush()
        db.add(DistributionItem(distribution_id=distribution.id, commodity_id=rice.id,
            commodity_name="Rice", unit="kg", quantity=2))
        district = db.scalar(select(Shop.district_id).where(Shop.id == token.shop_id))

    for headers in (admin, staff, customer):
        for endpoint in ("report-options", "overview", "reports/csv", "reports/pdf"):
            assert client.get(f"{ROOT}/{endpoint}", headers=headers).status_code == 403
    assert client.get(f"{ROOT}/overview").status_code == 401
    options = client.get(f"{ROOT}/report-options", headers=government).json()
    assert {shop["id"] for shop in options["shops"]} == {first, second}
    assert client.get(f"{ROOT}/overview", headers=government, params={"start": "2000-01-01", "end": day}).status_code == 422

    params = {"start": day, "end": day, "district_id": str(district), "group": "district"}
    response = client.get(f"{ROOT}/overview", headers=government, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    report = response.json()
    assert len(report["items"]) == report["total_rows"] == 1
    assert report["items"][0]["name"] == "Chennai"
    assert report["snapshot"]["shops"] == 2
    assert report["snapshot"]["active_shops"] == 1
    assert report["status_counts"] == {"COMPLETED": 1}
    assert report["snapshot"]["distributions"] == report["snapshot"]["low_stock"] == 1
    assert report["todays_bookings"] == report["trend"][0]["customers"] == 1
    assert report["observed_wait_minutes"] == 8
    assert {item["unit"]: Decimal(item["quantity"]) for item in report["stock"]} == {"L": 10, "kg": Decimal("2.5")}
    filtered = client.get(f"{ROOT}/overview", headers=government,
        params={**params, "group": "shop", "shop_id": first, "commodity_id": str(oil.id)}).json()
    assert filtered["snapshot"]["bookings"] == 1
    assert filtered["snapshot"]["distributions"] == filtered["snapshot"]["low_stock"] == 0
    assert filtered["items"][0]["name"] == "First shop"
    status_filtered = client.get(f"{ROOT}/overview", headers=government,
        params={**params, "status": "CANCELLED"}).json()
    assert status_filtered["snapshot"]["bookings"] == status_filtered["snapshot"]["distributions"] == 0

    csv = client.get(f"{ROOT}/reports/csv", headers=government, params=params)
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")
    assert b"Chennai,,Chennai,2,1,1,1,0,0,1,0,1" in csv.content
    pdf = client.get(f"{ROOT}/reports/pdf", headers=government, params=params)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
    risk = f"{ROOT}/shops/{first}/risk"
    assert client.get(risk, headers=admin).status_code == 403
    assert client.get(f"{ROOT}/audit", headers=staff).status_code == 403
    with Session(client.app.state.engine, expire_on_commit=False) as db, db.begin():
        original = db.scalar(select(TokenBooking))
        receipt = db.scalar(select(Distribution))
        followup = TokenBooking(customer_id=original.customer_id, ration_card_id=original.ration_card_id,
            shop_id=original.shop_id, slot_id=original.slot_id, service_date=original.service_date,
            daily_number=2, status=TokenStatus.COMPLETED)
        db.add(followup)
        db.flush()
        second_receipt = Distribution(booking_id=followup.id, shop_id=original.shop_id, actor_id=receipt.actor_id,
            month=receipt.month, receipt_number="REGION-0002", token_number="S1-002", shop_name=receipt.shop_name,
            created_at=receipt.created_at + timedelta(minutes=1))
        db.add(second_receipt)
        db.flush()
        ident = second_receipt.id
    flagged = client.get(risk, headers=government).json()["alerts"]
    assert flagged[0]["reasons"] == [{"code": "repeat_collection"}]
    assert flagged[0]["review"] is None
    verdict = f"{risk}/distribution/{ident}/escalated"
    assert client.post(verdict, headers=admin).status_code == 403
    assert client.post(verdict, headers=government).json() == {"review": "fraud.escalated"}
    assert client.post(verdict, headers=government).status_code == 409
    assert client.get(risk, headers=government).json()["alerts"][0]["review"] == "fraud.escalated"
    assert any(row["action"] == "fraud.escalated" for row in client.get(f"{ROOT}/audit", headers=government).json())


def test_anomaly_model_uses_recorded_baseline():
    from app.services.fraud import unusual_amount

    assert unusual_amount(30, [2] * 9) is None
    assert unusual_amount(2, [2] * 10) is None
    assert unusual_amount(30, [2] * 10) == {"amount": "30", "median": "2.0", "samples": 10}
