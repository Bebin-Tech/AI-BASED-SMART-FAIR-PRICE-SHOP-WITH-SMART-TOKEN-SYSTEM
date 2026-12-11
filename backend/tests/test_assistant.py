from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assistant_model import classify
from app.models.customer import Commodity, MonthlyEntitlement, RationCard
from app.models.identity import Shop
from app.models.inventory import Inventory
from test_booking import add_slot, bearer, fixture, reserve


def test_assistant_answers_are_scoped_to_the_signed_in_customer(fixture):
    client, shop, _, day, _ = fixture
    owner = bearer(client, "assistantowner", register=True)
    stranger = bearer(client, "assistantstranger", register=True, card=False)
    admin = bearer(client, "admin")
    slot = add_slot(client, shop, admin, day).json()["id"]
    booking = reserve(client, owner, slot).json()
    base = "/api/v1"
    query = {"question": "show my token booking appointment collection qr status"}
    public = client.post(base + "/assistant", json=query)
    assert public.status_code == 200
    assert public.json()["items"] == []
    assert booking["token_number"] not in public.text
    scoped = base + "/customer/assistant"
    assert client.post(scoped, json=query).status_code == 401
    assert client.post(scoped, json=query, headers=admin).status_code == 403
    assert client.post(scoped, json=query, headers=stranger).json()["items"] == []
    assert client.post(scoped, json=query, headers=owner).json()["items"][0]["token_number"] == booking["token_number"]

    with Session(client.app.state.engine) as db, db.begin():
        from app.services.bookings import now_utc, service_today
        card = db.scalar(select(RationCard))
        first = db.scalar(select(Shop).where(Shop.code == "S1"))
        rice = Commodity(code="ASSISTRICE", name="Rice", name_ta="அரிசி", unit="kg")
        db.add(rice)
        db.flush()
        db.add_all([Inventory(shop_id=first.id, commodity_id=rice.id, on_hand=19),
                    MonthlyEntitlement(ration_card_id=card.id, commodity_id=rice.id,
                        month=service_today(now_utc()).replace(day=1), allocated_quantity=12, distributed_quantity=3)])
    balance = client.post(scoped, headers=owner, json={"question": "எனது மாதாந்திர ஒதுக்கீடு மீதம் எவ்வளவு", "language": "ta"})
    assert balance.status_code == 200 and balance.json()["items"][0]["remaining_quantity"] == "9.000"
    stock = client.post(scoped, headers=owner, json={"question": "what stock is available rice sugar wheat dal inventory", "shop": "S1"})
    assert stock.json()["items"][0]["quantity"] == "19.000"
    locations = client.post(scoped, headers=owner, json={"question": "find ration shop address opening hours location", "shop": "S1"})
    assert locations.json()["items"][0]["code"] == "S1"
    assert classify("123456789") is None
