from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.models.queue import QueueRecord
from test_booking import CUSTOMER, SHOPS, add_slot, bearer, fixture, reserve, signed_code


def join_queue(client, shop, staff, booking):
    return client.post(f"{SHOPS}/{shop}/tokens/verify", headers=staff, json={"code": signed_code(booking)})


def prepare_queue(fixture):
    client, shop, other, day, clock = fixture
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    other_staff = bearer(client, "other")
    alice = bearer(client, "alice01", register=True)
    bob = bearer(client, "bob001", register=True)
    slot = add_slot(client, shop, admin, day).json()
    next_slot = add_slot(client, shop, admin, day, "10:00", "11:00").json()
    alice_booking = reserve(client, alice, slot["id"]).json()
    bob_booking = reserve(client, bob, next_slot["id"]).json()
    clock[0] = datetime.fromisoformat(slot["starts_at"])
    return client, shop, other, clock, admin, staff, other_staff, alice, bob, alice_booking, bob_booking


def test_fifo_scoped_calls_delays_and_idempotent_release(fixture):
    client, shop, other, clock, admin, staff, other_staff, alice, bob, alice_booking, bob_booking = prepare_queue(fixture)
    own = f"{CUSTOMER}/bookings/{bob_booking['id']}/queue"
    operator = f"{SHOPS}/{shop}/queue"
    assert client.get(own, headers=alice).status_code == 404
    assert client.get(own, headers=staff).status_code == 403
    assert client.get(operator, headers=other_staff).status_code == 403
    assert client.post(f"{operator}/call-next", headers=admin).status_code == 409

    assert join_queue(client, shop, staff, alice_booking).json()["status"] == "WAITING"
    assert join_queue(client, shop, staff, alice_booking).json()["status"] == "WAITING"
    clock[0] = datetime.fromisoformat(bob_booking["starts_at"])
    assert join_queue(client, shop, staff, bob_booking).json()["status"] == "WAITING"
    view = client.get(own, headers=bob).json()
    assert view["position"] == 2
    assert set(view["next"]) == {"token_number", "status", "delayed"}
    assert view["next"]["token_number"] == alice_booking["token_number"]
    assert client.get(f"{SHOPS}/{other}/queue", headers=other_staff).json()["waiting_count"] == 0

    clock[0] = datetime.fromisoformat(bob_booking["ends_at"]) + timedelta(minutes=2)
    assert client.get(own, headers=bob).json()["delayed_count"] == 2
    called = client.post(f"{operator}/call-next", headers=staff).json()
    assert called["serving"]["token_number"] == alice_booking["token_number"]
    assert client.get(own, headers=bob).json()["position"] == 1
    assert client.post(f"{operator}/call-next", headers=admin).status_code == 409
    waiting_id = called["next"]["id"]
    assert client.post(f"{operator}/{waiting_id}/finish", headers=admin, json={"disposition": "COMPLETED"}).status_code == 409
    assert client.post(f"{operator}/{called['serving']['id']}/finish", headers=staff,
                       json={"disposition": "COMPLETED"}).json()["completed_count"] == 1

    serving = client.post(f"{operator}/call-next", headers=admin).json()["serving"]
    assert serving["id"] == waiting_id
    old_id = called["serving"]["id"]
    retry = client.post(f"{operator}/{old_id}/finish", headers=staff, json={"disposition": "COMPLETED"})
    assert retry.json()["serving"]["id"] == waiting_id
    result = client.post(f"{operator}/{waiting_id}/finish", headers=admin, json={"disposition": "NO_SHOW"}).json()
    assert result["serving"] is None and result["completed_count"] == 1
    assert client.get(own, headers=bob).json()["own_token"]["status"] == "NO_SHOW"
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(QueueRecord)) == 2


def test_websocket_pushes_position_and_checks_booking_ownership(fixture):
    client, shop, _, clock, _, staff, _, alice, bob, alice_booking, bob_booking = prepare_queue(fixture)
    endpoint = f"/api/v1/ws/queues/bookings/{bob_booking['id']}"
    with pytest.raises(WebSocketDisconnect) as denied:
        with client.websocket_connect(endpoint) as socket:
            socket.send_text(alice["Authorization"].removeprefix("Bearer "))
            socket.receive_json()
    assert denied.value.code == 4404
    with pytest.raises(WebSocketDisconnect) as denied_origin:
        with client.websocket_connect(endpoint, headers={"Origin": "https://untrusted.example"}):
            pass
    assert denied_origin.value.code == 4403
    with pytest.raises(WebSocketDisconnect) as invalid_frame:
        with client.websocket_connect(endpoint) as socket:
            socket.send_bytes(b"binary-frame")
            socket.receive_json()
    assert invalid_frame.value.code == 4401

    assert join_queue(client, shop, staff, alice_booking).status_code == 200
    clock[0] = datetime.fromisoformat(bob_booking["starts_at"])
    assert join_queue(client, shop, staff, bob_booking).status_code == 200
    with client.websocket_connect(endpoint, headers={"Origin": "http://testserver"}) as socket:
        socket.send_text(bob["Authorization"].removeprefix("Bearer "))
        assert socket.receive_json()["queue"]["position"] == 2
        assert client.post(f"{SHOPS}/{shop}/queue/call-next", headers=staff).status_code == 200
        update = socket.receive_json()["queue"]
        assert update["position"] == 1
        assert update["serving"]["token_number"] == alice_booking["token_number"]
        assert "id" not in update["serving"]


def test_previous_day_does_not_block_calling_another_day(fixture):
    client, shop, _, clock, admin, staff, _, alice, _, alice_booking, _ = prepare_queue(fixture)
    assert join_queue(client, shop, staff, alice_booking).status_code == 200
    assert client.post(f"{SHOPS}/{shop}/queue/call-next", headers=admin).status_code == 200
    clock[0] += timedelta(days=1)
    current = client.get(f"{SHOPS}/{shop}/queue", headers=staff).json()
    assert current["serving"] is None and current["waiting_count"] == 0
    old = client.get(f"{CUSTOMER}/bookings/{alice_booking['id']}/queue", headers=alice).json()
    assert old["own_token"]["status"] == "NO_SHOW"
    assert client.get(f"{CUSTOMER}/bookings/{alice_booking['id']}", headers=alice).json()["status"] == "EXPIRED"
