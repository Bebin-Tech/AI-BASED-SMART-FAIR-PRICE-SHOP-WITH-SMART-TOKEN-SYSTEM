from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.api.dependencies import DB
from app.api.government import Government
from app.api.operations import no_store
from app.models.booking import TokenBooking
from app.models.identity import AuditLog, Shop
from app.models.inventory import Distribution, DistributionItem, StockKind, StockTransaction
from app.services.fraud import unusual_amount

router = APIRouter(prefix="/api/v1/government", tags=["audit"])
VERDICTS = ("fraud.dismissed", "fraud.escalated")


@router.get("/audit")
def audit(admin: Government, db: DB, response: Response):
    no_store(response)
    rows = db.scalars(select(AuditLog).where(
        AuditLog.action.not_in(("auth.login", "auth.logout")),
    ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(100))
    return [{"id": row.id, "action": row.action, "actor_id": row.actor_id, "target_id": row.target_id,
             "created_at": row.created_at} for row in rows]


def alerts(db, shop_id):
    found = []
    distributions = db.scalars(select(Distribution).where(Distribution.shop_id == shop_id)
                               .order_by(Distribution.created_at.desc(), Distribution.id.desc()).limit(50)).all()
    items = db.scalars(select(DistributionItem).where(
        DistributionItem.distribution_id.in_([row.id for row in distributions]))).all()
    booking = aliased(TokenBooking)
    for receipt in distributions:
        card = db.scalar(select(TokenBooking.ration_card_id).where(TokenBooking.id == receipt.booking_id))
        earlier = db.scalar(select(Distribution.id).join(booking, booking.id == Distribution.booking_id).where(
            booking.ration_card_id == card, Distribution.month == receipt.month,
            Distribution.created_at < receipt.created_at,
        ).limit(1))
        reasons = [{"code": "repeat_collection"}] if earlier else []
        for item in items:
            if item.distribution_id != receipt.id:
                continue
            past = db.scalars(select(DistributionItem.quantity).join(Distribution).where(
                Distribution.shop_id == shop_id, Distribution.created_at < receipt.created_at,
                DistributionItem.commodity_id == item.commodity_id,
            ).order_by(Distribution.created_at.desc()).limit(100)).all()
            if evidence := unusual_amount(item.quantity, past):
                reasons.append({"code": "distribution_outlier", "commodity": item.commodity_name, **evidence})
        if reasons:
            found.append({"id": receipt.id, "kind": "distribution", "created_at": receipt.created_at, "reasons": reasons})

    stock = db.scalars(select(StockTransaction).where(StockTransaction.shop_id == shop_id)
                       .order_by(StockTransaction.created_at.desc(), StockTransaction.id.desc()).limit(50)).all()
    for row in stock:
        if row.kind != StockKind.ADJUSTMENT:
            continue
        past = db.scalars(select(StockTransaction.quantity_delta).where(
            StockTransaction.shop_id == shop_id, StockTransaction.commodity_id == row.commodity_id,
            StockTransaction.kind == StockKind.ADJUSTMENT, StockTransaction.created_at < row.created_at,
        ).order_by(StockTransaction.created_at.desc()).limit(100)).all()
        if evidence := unusual_amount(abs(row.quantity_delta), [abs(amount) for amount in past]):
            found.append({"id": row.id, "kind": "stock", "created_at": row.created_at,
                          "reasons": [{"code": "adjustment_outlier", **evidence}]})
    reviews = dict(db.execute(select(AuditLog.target_id, AuditLog.action).where(
        AuditLog.target_id.in_([row["id"] for row in found]), AuditLog.action.in_(VERDICTS),
    )).all())
    return {"alerts": [{**row, "review": reviews.get(row["id"])} for row in found],
            "stock": [{"id": row.id, "kind": row.kind, "quantity": str(row.quantity_delta),
                       "balance": str(row.balance_after), "created_at": row.created_at,
                       "commodity_id": row.commodity_id, "actor_id": row.actor_id} for row in stock]}


@router.get("/shops/{shop_id}/risk")
def shop_risk(shop_id: UUID, admin: Government, db: DB, response: Response):
    no_store(response)
    if db.get(Shop, shop_id) is None:
        raise HTTPException(404, "Shop not found")
    return alerts(db, shop_id)


@router.post("/shops/{shop_id}/risk/{kind}/{target_id}/{decision}")
def review(shop_id: UUID, kind: Literal["distribution", "stock"], target_id: UUID,
           decision: Literal["dismissed", "escalated"], admin: Government, db: DB):
    model = Distribution if kind == "distribution" else StockTransaction
    target = db.scalar(select(model).where(model.shop_id == shop_id, model.id == target_id).with_for_update())
    if target is None:
        raise HTTPException(404, "Transaction not found")
    current = next((row for row in alerts(db, shop_id)["alerts"] if row["id"] == target_id), None)
    if current is None:
        raise HTTPException(404, "Alert not found")
    if current["review"]:
        raise HTTPException(409, "This alert has already been reviewed")
    db.add(AuditLog(actor_id=admin.user.id, target_id=target_id, action=f"fraud.{decision}"))
    db.commit()
    return {"review": f"fraud.{decision}"}
