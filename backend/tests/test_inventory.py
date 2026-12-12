from base64 import urlsafe_b64encode
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ec import SECP256R1, generate_private_key
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import passwords
from app.models.booking import TokenBooking, TokenStatus
from app.models.customer import MonthlyEntitlement
from app.models.identity import Role, User
from app.models.inventory import Distribution, Inventory, StockKind, StockTransaction
from app.models.queue import QueueRecord, QueueStatus
from test_booking import CUSTOMER, PASSWORD, SHOPS, add_slot, bearer, fixture, reserve, signed_code

CATALOG = "/api/v1/catalog/commodities"


def catalog_admin(client):
    with Session(client.app.state.engine) as db:
        db.add(User(email="government@example.com", role=Role.GOVERNMENT_ADMIN, password_hash=passwords.hash(PASSWORD)))
        db.commit()
    return bearer(client, "government")


def commodity(client, government, code, name):
    result = client.post(CATALOG, headers=government, json={"code": code, "name": name, "unit": "kg"})
    assert result.status_code == 201, result.text
    return result.json()["id"]


def movement(client, shop, admin, item, qty, kind="INCOMING", request_id=None):
    return client.post(f"{SHOPS}/{shop}/stock-transactions", headers=admin, json={
        "request_id": str(request_id or uuid4()), "commodity_id": item, "kind": kind,
        "quantity_delta": qty, "reason": "Controlled inventory update",
    })


def stock(client, shop, admin, item, received):
    result = client.put(f"{SHOPS}/{shop}/inventory/{item}", headers=admin, json={"low_stock_level": "5.5"})
    assert result.status_code == 200, result.text
    result = movement(client, shop, admin, item, received)
    assert result.status_code == 200, result.text


def allocations_url(client, shop, customer):
    user_id = client.get("/api/v1/auth/me", headers=customer).json()["id"]
    return f"{SHOPS}/{shop}/customers/{user_id}/allocations"


def set_quantity(client, url, admin, commodity_id, month, qty):
    return client.put(url, headers=admin, json={"commodity_id": commodity_id, "month": month, "allocated_quantity": qty})


def prepare(fixture):
    client, shop, other, day, clock = fixture
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    other_admin = bearer(client, "other")
    government = catalog_admin(client)
    rice = commodity(client, government, "rice", "Rice")
    wheat = commodity(client, government, "WHEAT", "Wheat")
    stock(client, shop, admin, rice, "20.000")
    stock(client, shop, admin, wheat, "2.000")
    slot = add_slot(client, shop, admin, day).json()
    customer = bearer(client, "buyer01", register=True)
    stranger = bearer(client, "buyer02", register=True)
    booked = reserve(client, customer, slot["id"]).json()
    month = day[:7] + "-01"
    allocations = allocations_url(client, shop, customer)
    assert set_quantity(client, allocations, admin, rice, month, "12.250").status_code == 200
    assert set_quantity(client, allocations, admin, wheat, month, "5").status_code == 200
    clock[0] = datetime.fromisoformat(slot["starts_at"])
    verified = client.post(f"{SHOPS}/{shop}/tokens/verify", headers=staff, json={"code": signed_code(booked)})
    assert verified.status_code == 200
    entry = client.post(f"{SHOPS}/{shop}/queue/call-next", headers=staff).json()["serving"]["id"]
    return client, shop, other, month, allocations, admin, staff, other_admin, government, customer, stranger, rice, wheat, booked, entry


def test_stock_ledger_updates_are_idempotent_and_never_negative(fixture):
    client, shop, other, _, _ = fixture
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    government = catalog_admin(client)
    rice = commodity(client, government, "  rice  ", "Rice")
    assert client.post(CATALOG, headers=staff, json={"name": "Sugar", "code": "SUGAR", "unit": "kg"}).status_code == 403
    assert client.post(CATALOG, headers=government, json={"name": "Rice", "code": "rice", "unit": "kg"}).status_code == 409
    assert client.put(f"{SHOPS}/{shop}/inventory/{rice}", headers=staff, json={"low_stock_level": "2"}).status_code == 403
    assert client.get(f"{SHOPS}/{other}/inventory", headers=staff).status_code == 403
    stock(client, shop, admin, rice, "10.125")
    request_id = uuid4()
    url = f"{SHOPS}/{shop}/inventory"
    assert movement(client, shop, admin, rice, "-11", "ADJUSTMENT").status_code == 409
    first = movement(client, shop, admin, rice, "-5", "ADJUSTMENT", request_id)
    assert first.status_code == 200, first.text
    second = movement(client, shop, admin, rice, "-5", "ADJUSTMENT", request_id)
    assert second.json() == first.json()
    assert movement(client, shop, admin, rice, "-1", "ADJUSTMENT", request_id).status_code == 409
    assert movement(client, shop, admin, rice, "-1").status_code == 422
    assert movement(client, shop, staff, rice, "2").status_code == 403
    item = client.get(url, headers=staff).json()["items"][0]
    assert item["on_hand"] == "5.125" and item["low_stock"]
    ledger = client.get(f"{SHOPS}/{shop}/stock-transactions", headers=admin).json()["items"]
    assert len(ledger) == 2 and {row["kind"] for row in ledger} == {"INCOMING", "ADJUSTMENT"}


def test_restock_alert_notifies_once_at_remaining_entitlement(fixture, monkeypatch):
    client, shop, _, _, _, admin, _, _, _, customer, stranger, _, wheat, _, _ = prepare(fixture)
    readiness = f"{CUSTOMER}/shops/{shop}/collection-readiness"
    path = f"{CUSTOMER}/shops/{shop}/restock-alerts/{wheat}"
    push = f"{CUSTOMER}/restock-push"
    monkeypatch.setenv("WEB_PUSH_PUBLIC_KEY", "public-test-config")
    monkeypatch.setenv("WEB_PUSH_PRIVATE_KEY", "private-test-config")
    deliveries = []
    monkeypatch.setattr("app.services.web_push.send_device", lambda device, key: deliveries.append(device.endpoint) or True)
    raw = generate_private_key(SECP256R1()).public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    device = {"endpoint": "https://fcm.googleapis.com/fcm/send/private-fixture",
              "keys": {"p256dh": urlsafe_b64encode(raw).decode().rstrip("="), "auth": "AAAAAAAAAAAAAAAAAAAAAA"}}
    assert client.get(push, headers=customer).json() == {"public_key": "public-test-config"}
    assert client.put(push, headers=customer, json={**device, "endpoint": "https://example.org/push"}).status_code == 422
    assert client.put(push, headers=customer, json=device).status_code == 204
    status = {"endpoint": device["endpoint"]}
    assert client.post(push + "/status", headers=customer, json=status).json() == {"enabled": True}
    assert client.post(push + "/status", headers=stranger, json=status).json() == {"enabled": False}
    assert client.request("DELETE", push, headers=stranger, json=status).status_code == 204

    def notices(headers):
        items = client.get("/api/v1/notifications", headers=headers).json()["items"]
        return [item for item in items if item["kind"] == "restock_ready"]

    assert client.put(path, headers=stranger).status_code == 409
    assert client.put(path, headers=customer).status_code == 204
    assert client.put(path, headers=customer).status_code == 204
    watches = f"{CUSTOMER}/restock-alerts"
    assert client.get(watches).status_code == 401
    listed = client.get(watches, headers=customer, params={"limit": 1})
    assert listed.headers["cache-control"] == "no-store"
    data = listed.json()
    assert [(row["shop_id"], row["commodity_id"], row["commodity_name"]) for row in data["items"]] == [(shop, wheat, "Wheat")]
    assert not data["has_more"]
    assert client.get(watches, headers=stranger).json()["items"] == []
    assert any(row["restock_alert"] for row in client.get(readiness, headers=customer).json()["items"])
    assert client.delete(path, headers=stranger).status_code == 204
    assert movement(client, shop, admin, wheat, "2").status_code == 200
    assert notices(customer) == []
    assert client.delete(path, headers=customer).status_code == 204
    assert client.get(watches, headers=customer).json()["items"] == []
    assert movement(client, shop, admin, wheat, "1").status_code == 200
    assert notices(customer) == []
    assert client.put(path, headers=customer).status_code == 409
    assert movement(client, shop, admin, wheat, "-1", "ADJUSTMENT").status_code == 200
    assert client.put(path, headers=customer).status_code == 204
    request_id = uuid4()
    assert movement(client, shop, admin, wheat, "1", request_id=request_id).status_code == 200
    assert movement(client, shop, admin, wheat, "1", request_id=request_id).status_code == 200
    assert movement(client, shop, admin, wheat, "1").status_code == 200
    assert [item["target_id"] for item in notices(customer)] == [shop]
    assert notices(stranger) == []
    assert deliveries == [device["endpoint"]]
    assert client.request("DELETE", push, headers=customer, json=status).status_code == 204
    assert client.post(push + "/status", headers=customer, json=status).json() == {"enabled": False}
    assert all(not row["restock_alert"] for row in client.get(readiness, headers=customer).json()["items"])


def test_distribution_rolls_back_every_item_if_stock_or_entitlement_fails(fixture):
    client, shop, _, month, allocations, admin, staff, _, _, customer, stranger, rice, wheat, booked, entry = prepare(fixture)
    url = f"{SHOPS}/{shop}/queue/{entry}/distribution"
    assert client.get(url, headers=customer).status_code == 403
    draft = client.get(url, headers=staff)
    assert draft.status_code == 200, draft.text
    assert draft.json()["items"][1]["eligible_quantity"] == "2.000"
    for qty_rice, qty_wheat in (("3.500", "3.000"), ("13.000", "1.000")):
        result = client.post(url, headers=staff, json={"items": [
            {"commodity_id": rice, "quantity": qty_rice}, {"commodity_id": wheat, "quantity": qty_wheat},
        ]})
        assert result.status_code == 409
    assert client.post(url, headers=staff, json={"items": [
        {"commodity_id": rice, "quantity": "1"}, {"commodity_id": rice, "quantity": "1"},
    ]}).status_code == 422
    assert set_quantity(client, allocations, staff, rice, month, "8").status_code == 403
    unknown = allocations_url(client, shop, stranger)
    assert set_quantity(client, unknown, admin, rice, month, "8").status_code == 404
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(Distribution)) == 0
        assert db.scalar(select(func.count()).select_from(StockTransaction)) == 2
        assert sorted(db.scalars(select(Inventory.on_hand))) == [Decimal("2"), Decimal("20")]
        assert all(value == 0 for value in db.scalars(select(MonthlyEntitlement.distributed_quantity)))
        assert db.scalars(select(TokenBooking.status)).one() == TokenStatus.NOW_SERVING
        assert db.scalars(select(QueueRecord.status)).one() == QueueStatus.NOW_SERVING


def test_receipt_is_immutable_and_replay_does_not_consume_stock_or_entitlements(fixture):
    client, shop, other, month, allocations, admin, staff, other_admin, government, customer, stranger, rice, wheat, booked, entry = prepare(fixture)
    url = f"{SHOPS}/{shop}/queue/{entry}/distribution"
    items = [{"commodity_id": rice, "quantity": "3.125"}, {"commodity_id": wheat, "quantity": "1.500"}]
    result = client.post(url, headers=staff, json={"items": items})
    assert result.status_code == 200, result.text
    receipt = result.json()
    assert receipt["token_number"] == booked["token_number"] and receipt["month"] == month
    assert [item["quantity"] for item in receipt["items"]] == ["3.125", "1.500"]
    assert client.post(url, headers=admin, json={"items": list(reversed(items))}).json() == receipt
    assert client.post(url, headers=staff, json={"items": [{"commodity_id": rice, "quantity": "2"}]}).status_code == 409
    assert set_quantity(client, allocations, admin, rice, month, "1").status_code == 409
    receipt_url = f"/api/v1/distributions/{receipt['id']}/receipt"
    assert client.get(receipt_url, headers=stranger).status_code == 404
    assert client.get(receipt_url, headers=other_admin).status_code == 403
    assert client.get(receipt_url, headers=customer).json() == receipt
    assert client.get(f"{CUSTOMER}/distributions", headers=customer).json()["items"][0]["id"] == receipt["id"]
    assert client.get(f"{SHOPS}/{shop}/distributions", headers=staff).json()["items"][0]["id"] == receipt["id"]
    assert client.get(f"{SHOPS}/{other}/distributions", headers=other_admin).json()["items"] == []
    assert client.put(f"{CATALOG}/{rice}", headers=government, json={"name": "Renamed rice", "name_ta": None}).status_code == 200
    assert client.get(receipt_url, headers=customer).json()["items"][0]["commodity_name"] == "Rice"
    entitlements = client.get(f"{CUSTOMER}/entitlements", headers=customer).json()["items"]
    assert next(item for item in entitlements if item["commodity_id"] == rice)["remaining_quantity"] == "9.125"
    entries = client.get(f"{SHOPS}/{shop}/inventory", headers=admin).json()["items"]
    assert {row["commodity"]["code"]: row["on_hand"] for row in entries} == {"RICE": "16.875", "WHEAT": "0.500"}
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(Distribution)) == 1
        assert db.scalar(select(func.count()).select_from(StockTransaction)
                         .where(StockTransaction.kind == StockKind.DISTRIBUTION)) == 2
        assert db.scalars(select(TokenBooking.status)).one() == TokenStatus.COMPLETED
        assert db.scalars(select(QueueRecord.status)).one() == QueueStatus.COMPLETED
