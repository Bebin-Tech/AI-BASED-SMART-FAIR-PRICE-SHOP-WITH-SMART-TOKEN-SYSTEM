from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.customer import CustomerProfile
from app.models.identity import Shop, ShopAssignment, User
from test_booking import CUSTOMER, SHOPS, add_slot, bearer, fixture, reserve


def populate(fixture):
    client, shop, second_shop, day, clock = fixture
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    other_admin = bearer(client, "other")
    alice = bearer(client, "alice11", register=True)
    bob = bearer(client, "bob111", register=True)
    charlie = bearer(client, "charlie", register=True)
    nobody = bearer(client, "unbooked", register=True)
    with Session(client.app.state.engine) as db:
        district_id = db.get(Shop, UUID(shop)).district_id
        for email, name in (("alice11", "Alice First"), ("bob111", "Bob Second"), ("charlie", "Charlie Other")):
            user = db.scalar(select(User).where(User.email == f"{email}@example.com"))
            db.add(CustomerProfile(user_id=user.id, full_name=name, district_id=district_id, locality="Adyar"))
        db.commit()
    slot = add_slot(client, shop, admin, day, capacity=4).json()
    second = add_slot(client, second_shop, other_admin, day).json()["id"]
    bookings = [reserve(client, customer, slot["id"]).json() for customer in (alice, bob)]
    reserve(client, charlie, second)
    assert client.post(f"{CUSTOMER}/bookings/{bookings[1]['id']}/cancel", headers=bob).status_code == 200
    return client, shop, second_shop, day, clock, slot, admin, staff, other_admin, nobody, bookings


def test_staff_and_admin_shop_scope_is_enforced_on_all_shop_views(fixture):
    client, shop, second, day, _, _, admin, staff, other_admin, customer, _ = populate(fixture)
    for endpoint in ("dashboard", "customers", "bookings"):
        url = f"{SHOPS}/{shop}/{endpoint}"
        assert client.get(url).status_code == 401
        assert client.get(url, headers=customer).status_code == 403
        assert client.get(url, headers=other_admin).status_code == 403
        for headers in (admin, staff):
            own = client.get(url, headers=headers, params={"date": day})
            assert own.status_code == 200, own.text
            assert own.headers["Cache-Control"] == "no-store"
            assert client.get(f"{SHOPS}/{second}/{endpoint}", headers=headers).status_code == 403
    for headers in (admin, staff):
        response = client.get("/api/v1/operator/shops", headers=headers)
        assert [entry["id"] for entry in response.json()] == [shop]
    assert client.get("/api/v1/operator/shops", headers=customer).status_code == 403
    assert client.put(f"{SHOPS}/{shop}/booking-limit", headers=staff, json={"daily_limit": 2}).status_code == 403
    with Session(client.app.state.engine) as db:
        staff_id = db.scalar(select(User.id).where(User.email == "staff@example.com"))
        db.execute(delete(ShopAssignment).where(ShopAssignment.user_id == staff_id))
        db.commit()
    assert client.get(f"{SHOPS}/{shop}/customers", headers=staff).status_code == 403
    assert client.get("/api/v1/operator/shops", headers=staff).json() == []


def test_shop_customer_search_pagination_and_contact_permissions(fixture):
    client, shop, second, _, _, _, admin, staff, other_admin, _, _ = populate(fixture)
    url = f"{SHOPS}/{shop}/customers"
    matching = client.get(url, headers=admin, params={"q": "alice11@example.com"}).json()["items"]
    assert len(matching) == 1
    assert matching[0]["contact"] == {"email": "alice11@example.com", "locality": "Adyar", "district": "Chennai"}
    assert matching[0]["masked_card"] == "•••• CE11"
    assert matching[0]["booking_count"] == 1
    assert client.get(url, headers=staff, params={"q": "alice11@example.com"}).json()["items"] == []
    masked = client.get(url, headers=staff, params={"q": "ce11"}).json()["items"]
    assert len(masked) == 1 and masked[0]["full_name"] == "Alice First" and "contact" not in masked[0]
    assert client.get(url, headers=admin, params={"q": "%"}).json()["items"] == []
    pages = [client.get(url, headers=admin, params={"limit": 1, "offset": offset}).json() for offset in range(2)]
    assert [page["has_more"] for page in pages] == [True, False]
    assert {entry["full_name"] for page in pages for entry in page["items"]} == {"Alice First", "Bob Second"}
    other = client.get(f"{SHOPS}/{second}/customers", headers=other_admin).json()
    assert [row["full_name"] for row in other["items"]] == ["Charlie Other"]


def test_booking_filter_and_summary_share_the_effective_expiry_rule(fixture):
    client, shop, _, day, clock, slot, admin, staff, _, _, bookings = populate(fixture)
    endpoint = f"{SHOPS}/{shop}/bookings"
    pending = client.get(endpoint, headers=staff, params={"date": day, "status": "BOOKED"}).json()["items"]
    assert [entry["id"] for entry in pending] == [bookings[0]["id"]]
    assert pending[0]["customer_name"] == "Alice First"
    assert "email" not in pending[0] and "contact" not in pending[0]
    assert client.get(endpoint, headers=staff, params={"date": day, "status": "INVALID"}).status_code == 422
    assert client.get(endpoint, headers=staff, params={"date": "2000-01-01"}).json()["items"] == []
    assert client.get(endpoint, headers=staff, params={"date": day, "limit": 1}).json()["has_more"] is True

    summary = client.get(f"{SHOPS}/{shop}/dashboard", headers=admin, params={"date": day}).json()
    assert (summary["customer_count"], summary["booking_count"], summary["awaiting_arrival_count"], summary["cancelled_count"]) == (2, 2, 1, 1)
    clock[0] = datetime.fromisoformat(slot["ends_at"]) + timedelta(seconds=1)
    expired = client.get(endpoint, headers=staff, params={"date": day, "status": "EXPIRED"}).json()["items"]
    assert [entry["id"] for entry in expired] == [bookings[0]["id"]]
    assert client.get(f"{SHOPS}/{shop}/dashboard", headers=admin, params={"date": day}).json()["awaiting_arrival_count"] == 0
