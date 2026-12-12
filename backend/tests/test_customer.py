from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import passwords
from app.main import create_app
from app.models.customer import Commodity, MonthlyEntitlement, OfficialShop, RationCard
from app.models.identity import District, Role, Shop, User
from app.models.inventory import Inventory

BASE = "/api/v1/customer"
PASSWORD = "password-only-for-tests"


@pytest.fixture
def app_client(tmp_path, monkeypatch):
    database_url = f"sqlite:///{(tmp_path / 'customer.sqlite').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    command.upgrade(Config("alembic.ini"), "head")
    settings = Settings(database_url, (), "phase-four-token-secret-for-test-only", False,
                        ration_card_key="phase-four-card-digest-key-for-test-only")
    with TestClient(create_app(settings)) as client:
        yield client


def customer(client, name):
    response = client.post("/api/v1/auth/register", json={"email": f"{name}@example.com", "password": PASSWORD})
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def catalog(client):
    with Session(client.app.state.engine, expire_on_commit=False) as db:
        chennai = db.scalar(select(District).where(District.name == "Chennai"))
        madurai = db.scalar(select(District).where(District.name == "Madurai"))
        first = Shop(district_id=chennai.id, code="CH-101", name="Adyar Fair Price Shop",
                     locality="Adyar", address="12 Canal Road", working_hours="09:00–17:00")
        second = Shop(district_id=madurai.id, code="MD-101", name="Anna Nagar Fair Price Shop",
                      locality="Anna Nagar")
        inactive = Shop(district_id=chennai.id, code="CH-OLD", name="Closed shop", is_active=False)
        db.add_all([first, second, inactive])
        db.commit()
        return str(chennai.id), str(madurai.id), str(first.id), str(inactive.id)


def test_profile_validation_and_customer_isolation(app_client):
    district, *_ = catalog(app_client)
    first = customer(app_client, "first")
    second = customer(app_client, "second")
    path = f"{BASE}/profile"
    assert app_client.get(path).status_code == 401
    assert app_client.get(path, headers=first).json() is None
    payload = {"full_name": "  Asha Kumar  ", "locality": "Adyar", "district_id": district}
    assert app_client.put(path, headers=first, json={**payload, "user_id": district}).status_code == 422
    assert app_client.put(path, headers=first, json={**payload, "district_id": "00000000-0000-0000-0000-000000000000"}).status_code == 422
    written = app_client.put(path, headers=first, json=payload)
    assert written.status_code == 200
    assert written.json()["full_name"] == "Asha Kumar"
    assert written.headers["cache-control"] == "no-store"
    assert app_client.get(path, headers=first).json()["locality"] == "Adyar"
    assert app_client.get(path, headers=second).json() is None


def test_district_directory_without_registered_shops(app_client):
    headers = customer(app_client, "directory")
    result = app_client.get(f"{BASE}/districts", headers=headers).json()
    names = [district["name"] for district in result["items"]]
    assert len(names) == len(set(names)) == 38
    assert result["has_more"] is False
    assert names[0] == "Ariyalur" and names[-1] == "Virudhunagar"
    result = app_client.get(f"{BASE}/districts", headers=headers, params={"q": "nilgiris"}).json()
    assert [district["name"] for district in result["items"]] == ["The Nilgiris"]


def test_official_shop_discovery_keeps_managed_shops_separate(app_client):
    chennai, madurai, _, _ = catalog(app_client)
    with Session(app_client.app.state.engine, expire_on_commit=False) as db, db.begin():
        district = db.scalar(select(District).where(District.name == "Madurai"))
        listing = OfficialShop(code="13AA001PN", district_id=district.id, locality="Melur", taluk="Melur",
                               latitude=10.03, longitude=78.34)
        db.add_all([listing, OfficialShop(code="MD-101", district_id=district.id)])
    headers = customer(app_client, "officialshops")
    url = f"{BASE}/shops"
    params = {"include_directory": "true", "district_id": madurai}
    results = app_client.get(url, headers=headers, params=params).json()["items"]
    assert [(row["code"], row["directory_only"]) for row in results] == [("MD-101", False), (listing.code, True)]
    for term in (listing.code, "Melur"):
        results = app_client.get(url, headers=headers, params={**params, "q": term}).json()["items"]
        assert [row["id"] for row in results] == [str(listing.id)]
    assert app_client.get(url, headers=headers, params={**params, "district_id": chennai, "q": listing.code}).json()["items"] == []
    assert app_client.get(url, headers=headers, params={"q": listing.code}).json()["items"] == []
    details = app_client.get(f"{url}/{listing.id}", headers=headers).json()
    assert details["directory_only"] and details["taluk"] == "Melur" and details["address"] is None
    assert (details["latitude"], details["longitude"]) == (10.03, 78.34)
    assert details["working_hours"] is None and details["details_source"] is None
    assert app_client.get(f"{url}/{listing.id}/slots", headers=headers,
                          params={"date": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()}).status_code == 404


def test_nearest_shops_orders_mapped_coordinates_and_filters(app_client):
    chennai, madurai, _, _ = catalog(app_client)
    with Session(app_client.app.state.engine) as db, db.begin():
        district = db.scalar(select(District).where(District.name == "Madurai"))
        db.add_all([
            OfficialShop(code="NEAR", district_id=district.id, latitude=10, longitude=78),
            OfficialShop(code="MD-101", district_id=district.id, latitude=10.01, longitude=78),
            OfficialShop(code="FAR", district_id=district.id, latitude=11, longitude=78),
            OfficialShop(code="UNMAPPED", district_id=district.id),
        ])
    headers = customer(app_client, "nearest")
    path = f"{BASE}/shops/nearest"
    location = {"latitude": 10, "longitude": 78}
    assert app_client.post(path, json=location).status_code == 401
    assert app_client.post(path, headers=headers, json={**location, "latitude": 91}).status_code == 422
    response = app_client.post(path, headers=headers, json={**location, "limit": 2, "district_id": madurai})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert [row["code"] for row in data["items"]] == ["NEAR", "MD-101"]
    assert [row["distance_km"] for row in data["items"]] == [0, 1.112]
    assert data["items"][1]["directory_only"] is False
    assert data["has_more"]
    second = app_client.post(path, headers=headers, json={**location, "offset": 2}).json()
    assert [row["code"] for row in second["items"]] == ["FAR"]
    filtered = app_client.post(path, headers=headers, json={**location, "q": "FAR"}).json()
    assert [row["code"] for row in filtered["items"]] == ["FAR"]
    assert app_client.post(path, headers=headers, json={**location, "district_id": chennai}).json()["items"] == []


def test_card_privacy_duplicate_detection_and_retry(app_client):
    first = customer(app_client, "first")
    second = customer(app_client, "second")
    path = f"{BASE}/ration-card"
    raw = "TN-9300-2771"
    payload = {"number": raw, "household_size": 3}
    missing_number = app_client.put(path, headers=first, json={"household_size": 3})
    assert missing_number.status_code == 422
    invalid = app_client.put(path, headers=first, json={"number": "x" * 33, "household_size": 3})
    assert invalid.status_code == 422
    assert "x" * 33 not in invalid.text

    first_save = app_client.put(path, headers=first, json=payload)
    assert first_save.status_code == 200, first_save.text
    assert first_save.json() == {"masked_number": "•••• 2771", "household_size": 3}
    assert app_client.get(path, headers=second).json() is None
    assert app_client.put(path, headers=second, json={**payload, "number": "tn93002771"}).status_code == 409
    assert app_client.put(path, headers=first, json=payload).json() == first_save.json()
    assert app_client.put(path, headers=first, json={"number": "TN93009999", "household_size": 4}).status_code == 409
    assert app_client.put(path, headers=first, json={"household_size": 4}).json()["household_size"] == 4
    with Session(app_client.app.state.engine) as db:
        card = db.scalars(select(RationCard)).one()
        assert len(card.number_digest) == 64 and raw not in card.number_digest


def test_shop_discovery_filters_pagination_and_active_detail(app_client):
    district, other_district, first_id, inactive_id = catalog(app_client)
    bearer = customer(app_client, "shopper")
    endpoint = f"{BASE}/shops"
    for term in ["adyar", "canal road", "CH-101", "Chennai", first_id]:
        response = app_client.get(endpoint, headers=bearer, params={"q": term})
        assert [entry["id"] for entry in response.json()["items"]] == [first_id]
    assert app_client.get(endpoint, headers=bearer, params={"q": "%"}).json()["items"] == []
    assert app_client.get(endpoint, headers=bearer, params={"q": "Adyar", "district_id": other_district}).json()["items"] == []
    result = app_client.get(endpoint, headers=bearer, params={"district_id": district}).json()
    assert len(result["items"]) == 1
    page = app_client.get(endpoint, headers=bearer, params={"limit": 1}).json()
    assert page["has_more"] is True
    page = app_client.get(endpoint, headers=bearer, params={"limit": 1, "offset": 1}).json()
    assert page["has_more"] is False
    assert app_client.get(f"{endpoint}/{inactive_id}", headers=bearer).status_code == 404
    assert app_client.get(f"{endpoint}/{first_id}", headers=bearer).json()["working_hours"] == "09:00–17:00"


def test_entitlements_read_current_month_and_use_stored_quantities(app_client):
    _, _, shop_id, inactive_id = catalog(app_client)
    first = customer(app_client, "first")
    second = customer(app_client, "second")
    assert app_client.get(f"{BASE}/entitlements", headers=second).json()["has_ration_card"] is False
    assert app_client.put(f"{BASE}/ration-card", headers=first, json={"number": "TN-123456", "household_size": 3}).status_code == 200
    assert app_client.get(f"{BASE}/entitlements", headers=first).json()["items"] == []
    now = datetime.now(ZoneInfo("Asia/Kolkata")).date().replace(day=1)
    with Session(app_client.app.state.engine) as db:
        ration_card = db.scalars(select(RationCard)).one()
        rice = Commodity(code="RICE", name="Rice", name_ta="அரிசி", unit="kg")
        dal = Commodity(code="DAL", name="Dal", unit="kg")
        db.add_all([rice, dal])
        db.flush()
        db.add(MonthlyEntitlement(ration_card_id=ration_card.id, month=now, commodity_id=rice.id,
                                  allocated_quantity=Decimal("20.000"), distributed_quantity=Decimal("3.125")))
        db.add(MonthlyEntitlement(ration_card_id=ration_card.id, month=now, commodity_id=dal.id,
                                  allocated_quantity=Decimal("2"), distributed_quantity=Decimal("0")))
        db.add(Inventory(shop_id=UUID(shop_id), commodity_id=rice.id, on_hand=Decimal("9.5"), low_stock_level=0))
        db.commit()
    result = app_client.get(f"{BASE}/entitlements", headers=first).json()
    assert result["month"] == now.isoformat()
    assert next(item for item in result["items"] if item["name"] == "Rice")["remaining_quantity"] == "16.875"
    assert app_client.get(f"{BASE}/entitlements", headers=second).json()["items"] == []
    readiness = f"{BASE}/shops/{shop_id}/collection-readiness"
    response = app_client.get(readiness, headers=first)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    items = {item["name"]: item for item in response.json()["items"]}
    assert items["Rice"]["shop_quantity"] == "9.500" and items["Rice"]["remaining_quantity"] == "16.875"
    assert items["Dal"]["shop_quantity"] is None
    assert app_client.get(readiness, headers=second).json()["items"] == []
    assert app_client.get(readiness).status_code == 401
    assert app_client.get(f"{BASE}/shops/{inactive_id}/collection-readiness", headers=first).status_code == 404


def test_customer_routes_reject_staff_and_administrators(app_client):
    with Session(app_client.app.state.engine) as db:
        for role in (Role.SHOP_ADMIN, Role.SHOP_STAFF, Role.GOVERNMENT_ADMIN):
            db.add(User(email=f"{role.lower()}@example.com", role=role, password_hash=passwords.hash(PASSWORD)))
        db.commit()
    for role in (Role.SHOP_ADMIN, Role.SHOP_STAFF, Role.GOVERNMENT_ADMIN):
        login = app_client.post("/api/v1/auth/login", json={"email": f"{role.lower()}@example.com", "password": PASSWORD})
        bearer = {"Authorization": f"Bearer {login.json()['access_token']}"}
        for endpoint in ["profile", "ration-card", "shops", "entitlements"]:
            assert app_client.get(f"{BASE}/{endpoint}", headers=bearer).status_code == 403
