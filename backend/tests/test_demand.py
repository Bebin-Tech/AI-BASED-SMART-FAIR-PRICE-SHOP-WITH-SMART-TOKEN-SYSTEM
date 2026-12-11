import csv
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.demand_model import forecast
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import Commodity, RationCard
from app.models.inventory import Distribution, DistributionItem, Inventory, StockKind, StockTransaction
from app.services import bookings, demand
from test_booking import SHOPS, bearer, fixture

D = Decimal


def test_regression_competes_with_baseline_over_chronological_validation():
    trend = forecast(tuple(map(D, ["70", "80", "90", "100", "110", "120"])))
    assert trend.method == "ridge_trend"
    assert trend.validation_months == 3
    assert trend.mae < trend.baseline_mae
    assert trend.next_month_demand > trend.monthly_demand > D("120")

    constant = forecast((D("20"),) * 6)
    assert constant.method == "recent_average"
    assert constant.monthly_demand == constant.next_month_demand == D("20")
    assert constant.mae == D("0.000")
    assert forecast((D("90"), D("70"))) is None


def test_trailing_history_does_not_fill_unobserved_months():
    month = demand.shift_month(bookings.service_today(bookings.now_utc()), 0)
    history = {demand.shift_month(month, offset): D(value) for offset, value in (
        (0, "500"), (-1, "40"), (-2, "30"), (-4, "20"),
    )}
    assert demand.trailing_history(history, month) == (D("30"), D("40"))
    history[demand.shift_month(month, -3)] = D("15")
    history[demand.shift_month(month, -5)] = D("10")
    assert demand.trailing_history(history, month) == tuple(map(D, ["10", "20", "15", "30", "40"]))


def build_history(fixture):
    client, shop_id, other, _, clock = fixture
    admin = bearer(client, "admin")
    staff = bearer(client, "staff")
    other_admin = bearer(client, "other")
    customer = bearer(client, "forecastuser", register=True)
    owner = UUID(client.get("/api/v1/auth/me", headers=customer).json()["id"])
    operator = UUID(client.get("/api/v1/auth/me", headers=admin).json()["id"])
    shop = UUID(shop_id)
    month = bookings.service_today(clock[0]).replace(day=1)
    oldest = demand.shift_month(month, -13)
    stock_started = demand.month_start(oldest)
    with Session(client.app.state.engine, expire_on_commit=False) as db:
        rice = Commodity(code="RICE", name="Rice", name_ta="அரிசி", unit="kg")
        dal = Commodity(code="DAL", name="Dal", unit="kg")
        flagged = Commodity(code="FORMULA", name="=2+3", unit="kg")
        db.add_all([rice, dal, flagged])
        db.flush()
        db.add_all([
            Inventory(shop_id=shop, commodity_id=rice.id, on_hand=D("10"), low_stock_level=D("5"), created_at=stock_started),
            Inventory(shop_id=shop, commodity_id=dal.id, on_hand=D("1"), low_stock_level=D("3"), created_at=clock[0]),
            Inventory(shop_id=shop, commodity_id=flagged.id, on_hand=D("0"), low_stock_level=D("0"), created_at=clock[0]),
        ])
        db.add(StockTransaction(shop_id=shop, commodity_id=rice.id, actor_id=operator, kind=StockKind.INCOMING,
                                request_id=uuid4(), quantity_delta=D("100"), balance_after=D("100"), created_at=stock_started))
        received_at = demand.month_start(demand.shift_month(month, -3))
        db.add(StockTransaction(shop_id=shop, commodity_id=rice.id, actor_id=operator, kind=StockKind.INCOMING,
                                request_id=uuid4(), quantity_delta=D("14"), balance_after=D("114"), created_at=received_at))
        db.add(StockTransaction(shop_id=shop, commodity_id=rice.id, actor_id=operator, kind=StockKind.ADJUSTMENT,
                                request_id=uuid4(), quantity_delta=D("-2"), balance_after=D("112"),
                                created_at=received_at + timedelta(hours=1)))
        card = db.scalars(select(RationCard).where(RationCard.user_id == owner)).one()
        balance = D("112")
        for offset, qty in ((-3, "20"), (-2, "30"), (-1, "40"), (0, "12")):
            period = demand.shift_month(month, offset)
            issued_at = demand.month_start(period) + timedelta(hours=4)
            slot = BookingSlot(
                shop_id=shop, service_date=period, starts_at=issued_at, ends_at=issued_at + timedelta(hours=1), capacity=10,
            )
            db.add(slot)
            db.flush()
            token = TokenBooking(customer_id=owner, ration_card_id=card.id, shop_id=shop, slot_id=slot.id,
                                 service_date=period, daily_number=1, status=TokenStatus.COMPLETED)
            db.add(token)
            db.flush()
            receipt = Distribution(booking_id=token.id, shop_id=shop, actor_id=operator, month=period,
                                   receipt_number=f"TEST-RECEIPT-{period}", token_number=f"TEST-TOKEN-{period}",
                                   shop_name="Mine", created_at=issued_at)
            db.add(receipt)
            db.flush()
            amount = D(qty)
            balance -= amount
            db.add(DistributionItem(distribution_id=receipt.id, commodity_id=rice.id, commodity_name="Rice",
                                    unit="kg", quantity=amount))
            db.add(StockTransaction(shop_id=shop, commodity_id=rice.id, actor_id=operator, kind=StockKind.DISTRIBUTION,
                                    distribution_id=receipt.id, quantity_delta=-amount, balance_after=balance,
                                    created_at=issued_at))
        db.commit()
        return client, shop_id, other, admin, staff, other_admin, customer, str(rice.id), str(dal.id), month


def test_forecast_uses_actual_history_remaining_demand_and_buffer(fixture):
    client, shop, other, admin, staff, other_admin, customer, rice_id, dal_id, month = build_history(fixture)
    url = f"{SHOPS}/{shop}/demand-forecast"
    assert client.get(url, headers=staff).status_code == 403
    assert client.get(url, headers=customer).status_code == 403
    assert client.get(url, headers=other_admin).status_code == 403
    assert client.get(f"{SHOPS}/{other}/demand-forecast/{rice_id}", headers=other_admin).status_code == 404
    page = client.get(url, headers=admin, params={"limit": 1}).json()
    assert len(page["items"]) == 1 and page["has_more"]
    matches = client.get(url, headers=admin, params={"q": "அரிசி"}).json()["items"]
    assert len(matches) == 1 and matches[0]["commodity"]["id"] == rice_id
    assert client.get(url, headers=admin, params={"q": "%"}).json()["items"] == []
    rice = matches[0]
    assert rice["distributed_this_month"] == "12.000"
    assert rice["forecast"]["monthly_demand"] == "30.000"
    assert rice["forecast"]["expected_remaining"] == "18.000"
    assert rice["forecast"]["next_month_demand"] == "30.000"
    assert rice["forecast"]["next_month_shortage_without_deliveries"] == "30.000"
    assert rice["forecast"]["shortage_quantity"] == "8.000"
    assert rice["forecast"]["recommended_replenishment"] == "13.000"
    dal = client.get(f"{url}/{dal_id}", headers=admin).json()["item"]
    assert dal["low_stock"] and dal["forecast"] is None


def test_stock_utilization_respects_ist_month_edges_and_csv_protects_formulas(fixture):
    client, shop, _, admin, staff, _, _, rice_id, _, month = build_history(fixture)
    url = f"{SHOPS}/{shop}/demand-forecast"
    response = client.get(f"{url}/{rice_id}", headers=admin)
    assert response.status_code == 200, response.text
    history = response.json()["history"]
    assert len(history) == 12
    assert history[0]["opening"] == "100.000"
    period = next(row for row in history if row["month"] == demand.shift_month(month, -3).isoformat())
    assert period["opening"] == "100.000" and period["received"] == "14.000"
    assert period["adjustments"] == "-2.000" and period["distributed"] == "20.000"
    assert period["closing"] == "92.000" and period["utilization_percent"] == "17.9"
    assert history[-1]["closing"] == "22.000"

    exported = client.get(url + ".csv", headers=admin)
    assert exported.status_code == 200 and exported.headers["Content-Disposition"].startswith("attachment")
    assert exported.headers["Cache-Control"] == "no-store"
    assert client.get(url + ".csv", headers=staff).status_code == 403
    rows = list(csv.DictReader(StringIO(exported.text.lstrip("\ufeff"))))
    assert len(rows) == 3
    assert next(row for row in rows if row["Commodity code"] == "FORMULA")["Commodity"] == "'=2+3"
    assert next(row for row in rows if row["Commodity code"] == "DAL")["Recommended replenishment"] == ""
    assert next(row for row in rows if row["Commodity code"] == "RICE")["Recommended replenishment"] == "13.000"
