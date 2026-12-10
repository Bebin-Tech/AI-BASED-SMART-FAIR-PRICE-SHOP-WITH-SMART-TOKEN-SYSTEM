from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import func, select, update

from app.api.customer import Customer, Offset, PageSize
from app.api.dependencies import Current, DB, Principal, active_assignment, require_roles
from app.api.operations import no_store
from app.models.engagement import Complaint, ComplaintCategory, ComplaintResponse, ComplaintStatus, Notification
from app.models.identity import AuditLog, Role, Shop
from app.services.notifications import notify

router = APIRouter(prefix="/api/v1", tags=["notifications and complaints"])
ComplaintAdmin = Annotated[Principal, Depends(require_roles(Role.SHOP_ADMIN, Role.GOVERNMENT_ADMIN))]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=3000)]


class NotificationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: str
    target_id: UUID
    created_at: datetime
    read_at: datetime | None


class ComplaintInput(BaseModel):
    shop_id: UUID
    category: ComplaintCategory
    subject: Subject
    description: Message


class ComplaintUpdate(BaseModel):
    status: ComplaintStatus
    message: Message


class ResponseView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: ComplaintStatus
    message: str
    created_at: datetime


class ComplaintSummary(BaseModel):
    id: UUID
    shop_id: UUID
    shop_name: str
    subject: str
    category: ComplaintCategory
    status: ComplaintStatus
    created_at: datetime


class ComplaintDetail(ComplaintSummary):
    description: str
    responses: list[ResponseView]


class NotificationPage(BaseModel):
    items: list[NotificationView]
    has_more: bool


class ComplaintPage(BaseModel):
    items: list[ComplaintSummary]
    has_more: bool


@router.get("/notifications", response_model=NotificationPage)
def inbox(principal: Current, db: DB, response: Response, limit: PageSize = 20, offset: Offset = 0):
    no_store(response)
    rows = db.scalars(select(Notification).where(Notification.user_id == principal.user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit + 1).offset(offset)).all()
    return {"items": rows[:limit], "has_more": len(rows) > limit}


@router.get("/notifications/unread-count")
def unread_count(principal: Current, db: DB, response: Response) -> dict[str, int]:
    no_store(response)
    return {"count": db.scalar(select(func.count()).select_from(Notification)
        .where(Notification.user_id == principal.user.id, Notification.read_at.is_(None)))}


@router.post("/notifications/read-all", status_code=204)
def read_all(principal: Current, db: DB):
    db.execute(update(Notification).where(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC)))
    db.commit()


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_one(notification_id: UUID, principal: Current, db: DB):
    row = db.scalar(select(Notification).where(Notification.id == notification_id,
        Notification.user_id == principal.user.id).with_for_update())
    if row is None:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
        db.commit()


def visible_complaints(principal: Principal):
    query = select(Complaint, Shop.name).join(Shop, Shop.id == Complaint.shop_id)
    if principal.user.role == Role.CUSTOMER:
        return query.where(Complaint.customer_id == principal.user.id)
    if principal.user.role == Role.SHOP_ADMIN:
        return query.where(Complaint.shop_id.in_(active_assignment(principal.user.id)))
    return query


def summary(row: Complaint, shop_name: str) -> ComplaintSummary:
    return ComplaintSummary(id=row.id, shop_id=row.shop_id, shop_name=shop_name, subject=row.subject,
        category=row.category, status=row.status, created_at=row.created_at)


def complaint_page(db: DB, principal: Principal, limit: int, offset: int, status, shop_id=None) -> ComplaintPage:
    query = visible_complaints(principal)
    if status:
        query = query.where(Complaint.status == status)
    if shop_id:
        query = query.where(Complaint.shop_id == shop_id)
    rows = db.execute(query.order_by(Complaint.created_at.desc(), Complaint.id.desc()).offset(offset).limit(limit + 1)).all()
    return ComplaintPage(items=[summary(*row) for row in rows[:limit]], has_more=len(rows) > limit)


def find_complaint(complaint_id: UUID, principal: Principal, db: DB, *, lock: bool = False):
    query = visible_complaints(principal).where(Complaint.id == complaint_id)
    row = db.execute(query.with_for_update(of=Complaint) if lock else query).one_or_none()
    if row is None:
        raise HTTPException(404, "Complaint not found")
    return row


def detail(db: DB, row: Complaint, shop_name: str) -> ComplaintDetail:
    responses = db.scalars(select(ComplaintResponse).where(ComplaintResponse.complaint_id == row.id)
        .order_by(ComplaintResponse.created_at, ComplaintResponse.id)).all()
    return ComplaintDetail(**summary(row, shop_name).model_dump(), description=row.description, responses=responses)


@router.get("/customer/complaints")
def customer_complaints(customer: Customer, db: DB, response: Response,
    limit: PageSize = 20, offset: Offset = 0, status: ComplaintStatus | None = None) -> ComplaintPage:
    no_store(response)
    return complaint_page(db, customer, limit, offset, status)


@router.post("/customer/complaints", status_code=201)
def submit_complaint(data: ComplaintInput, customer: Customer, db: DB, response: Response) -> ComplaintDetail:
    no_store(response)
    shop = db.get(Shop, data.shop_id)
    if shop is None or not shop.is_active:
        raise HTTPException(404, "Shop not found")
    row = Complaint(**data.model_dump(), customer_id=customer.user.id, status=ComplaintStatus.OPEN)
    db.add(row)
    db.flush()
    db.add(AuditLog(actor_id=customer.user.id, target_id=row.id, action="complaint.submitted"))
    result = detail(db, row, shop.name)
    db.commit()
    return result


@router.get("/customer/complaints/{complaint_id}")
def customer_complaint(complaint_id: UUID, customer: Customer, db: DB, response: Response) -> ComplaintDetail:
    no_store(response)
    return detail(db, *find_complaint(complaint_id, customer, db))


@router.get("/admin/complaints")
def administrative_complaints(admin: ComplaintAdmin, db: DB, response: Response, limit: PageSize = 20,
    offset: Offset = 0, status: ComplaintStatus | None = None, shop_id: UUID | None = None) -> ComplaintPage:
    no_store(response)
    return complaint_page(db, admin, limit, offset, status, shop_id)


@router.get("/admin/complaints/{complaint_id}")
def administrative_complaint(complaint_id: UUID, admin: ComplaintAdmin, db: DB, response: Response) -> ComplaintDetail:
    no_store(response)
    return detail(db, *find_complaint(complaint_id, admin, db))


TRANSITIONS = {
    ComplaintStatus.OPEN: {ComplaintStatus.OPEN, ComplaintStatus.IN_REVIEW, ComplaintStatus.RESOLVED},
    ComplaintStatus.IN_REVIEW: {ComplaintStatus.IN_REVIEW, ComplaintStatus.RESOLVED},
    ComplaintStatus.RESOLVED: {ComplaintStatus.RESOLVED, ComplaintStatus.IN_REVIEW, ComplaintStatus.CLOSED},
    ComplaintStatus.CLOSED: set(),
}


@router.post("/admin/complaints/{complaint_id}/responses", status_code=201)
def respond(complaint_id: UUID, data: ComplaintUpdate, admin: ComplaintAdmin, db: DB,
    response: Response) -> ComplaintDetail:
    no_store(response)
    row, shop_name = find_complaint(complaint_id, admin, db, lock=True)
    if data.status not in TRANSITIONS[row.status]:
        raise HTTPException(409, "Invalid complaint status transition")
    row.status = data.status
    reply = ComplaintResponse(complaint_id=row.id, author_id=admin.user.id,
        created_at=datetime.now(UTC), **data.model_dump())
    db.add(reply)
    db.flush()
    notify(db, row.customer_id, "complaint_updated", row.id, event_id=reply.id)
    db.add(AuditLog(actor_id=admin.user.id, target_id=row.id, action="complaint.responded"))
    result = detail(db, row, shop_name)
    db.commit()
    return result
