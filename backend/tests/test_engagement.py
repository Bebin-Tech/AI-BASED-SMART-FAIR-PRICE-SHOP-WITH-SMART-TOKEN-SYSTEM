from datetime import datetime, timedelta

from test_booking import add_slot, bearer, fixture, reserve
from test_inventory import catalog_admin

from app.services.notifications import send_reminders

INBOX = "/api/v1/notifications"
CUSTOMER = "/api/v1/customer/complaints"
ADMIN = "/api/v1/admin/complaints"


def test_booking_notifications_reminder_and_read_ownership(fixture):
    client, shop, _, day, _ = fixture
    admin = bearer(client, "admin")
    owner = bearer(client, "notify01", register=True)
    stranger = bearer(client, "notify02", register=True)
    slot = add_slot(client, shop, admin, day).json()
    booking = reserve(client, owner, slot["id"]).json()
    start = datetime.fromisoformat(booking["starts_at"])
    engine = client.app.state.engine
    assert send_reminders(engine, start - timedelta(minutes=61)) == 0
    assert send_reminders(engine, start - timedelta(minutes=45)) == 1
    assert send_reminders(engine, start - timedelta(minutes=44)) == 0
    notifications = client.get(INBOX, headers=owner).json()["items"]
    assert {item["kind"] for item in notifications} == {"booking_created", "booking_reminder"}
    assert all(item["target_id"] == booking["id"] for item in notifications)
    assert client.get(f"{INBOX}/unread-count", headers=owner).json() == {"count": 2}
    read = f"{INBOX}/{notifications[0]['id']}/read"
    assert client.post(read, headers=stranger).status_code == 404
    assert client.get(INBOX, headers=stranger).json()["items"] == []
    assert client.post(read, headers=owner).status_code == 204
    assert client.post(read, headers=owner).status_code == 204
    assert client.get(f"{INBOX}/unread-count", headers=owner).json() == {"count": 1}
    assert client.post(f"/api/v1/customer/bookings/{booking['id']}/cancel", headers=owner).status_code == 200
    assert "booking_cancelled" in {item["kind"] for item in client.get(INBOX, headers=owner).json()["items"]}
    assert client.post(f"{INBOX}/read-all", headers=owner).status_code == 204
    assert client.get(f"{INBOX}/unread-count", headers=owner).json() == {"count": 0}


def test_complaint_ownership_admin_scope_and_response_lifecycle(fixture):
    client, shop, other_shop, _, _ = fixture
    owner = bearer(client, "grievance01", register=True, card=False)
    stranger = bearer(client, "grievance02", register=True, card=False)
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    other_admin = bearer(client, "other")
    government = catalog_admin(client)
    body = {"shop_id": shop, "category": "STOCK", "subject": "Rice unavailable", "description": "Rice ran out before noon."}
    assert client.post(CUSTOMER, headers=owner, json={**body, "description": "   "}).status_code == 422
    assert client.post(CUSTOMER, headers=staff, json=body).status_code == 403
    result = client.post(CUSTOMER, headers=owner, json=body)
    assert result.status_code == 201, result.text
    complaint = result.json()
    assert complaint["status"] == "OPEN"
    customer_path = f"{CUSTOMER}/{complaint['id']}"
    admin_path = f"{ADMIN}/{complaint['id']}"
    assert client.get(customer_path, headers=stranger).status_code == 404
    assert client.get(ADMIN, headers=staff).status_code == 403
    assert client.get(admin_path, headers=other_admin).status_code == 404
    assert client.get(ADMIN, headers=other_admin).json()["items"] == []
    assert client.get(ADMIN, headers=government).json()["items"][0]["id"] == complaint["id"]
    assert client.get(ADMIN, headers=admin, params={"shop_id": other_shop}).json()["items"] == []
    update = {"status": "IN_REVIEW", "message": "The shop is checking the delivery schedule."}
    responses = f"{admin_path}/responses"
    assert client.post(responses, headers=other_admin, json=update).status_code == 404
    assert client.post(responses, headers=admin, json={**update, "status": "CLOSED"}).status_code == 409
    assert client.post(responses, headers=admin, json=update).status_code == 201
    assert client.post(responses, headers=government, json={**update, "status": "RESOLVED"}).status_code == 201
    assert client.post(responses, headers=admin, json={**update, "status": "CLOSED"}).status_code == 201
    assert client.post(responses, headers=admin, json=update).status_code == 409
    timeline = client.get(customer_path, headers=owner)
    assert timeline.headers["cache-control"] == "no-store"
    assert [reply["status"] for reply in timeline.json()["responses"]] == ["IN_REVIEW", "RESOLVED", "CLOSED"]
    assert client.get(CUSTOMER, headers=owner, params={"status": "OPEN"}).json()["items"] == []
    alerts = client.get(INBOX, headers=owner).json()["items"]
    assert len(alerts) == 3
    assert {item["kind"] for item in alerts} == {"complaint_updated"}
    assert {item["target_id"] for item in alerts} == {complaint["id"]}
