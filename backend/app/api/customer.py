import hmac
from math import asin, cos, radians, sqrt
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import Float, String, and_, delete, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DB, Principal, require_roles
from app.models.customer import Commodity, CustomerProfile, HouseholdRepresentative, MonthlyEntitlement, OfficialShop, RationCard
from app.models.engagement import RestockAlert, RestockPushDevice
from app.models.identity import AuditLog, District, Role, Shop, User
from app.models.inventory import Inventory
from app.schemas.customer import (
    Card, CardInput, CollectionReadiness, CollectionReadinessItem, DistrictPage, EntitlementPage, NearbyShop, NearbyShopPage,
    NearestShopSearch, Profile, ProfileInput, ShopPage, ShopSummary,
    PushDeviceInput, PushEndpoint, RestockAlertPage, RestockAlertSummary,
)
from app.services import bookings, inventory
from app.services.web_push import public_key

router = APIRouter(prefix="/api/v1/customer", tags=["customer"])
Customer = Annotated[Principal, Depends(require_roles(Role.CUSTOMER))]
PageSize = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]
Search = Annotated[str, Query(max_length=120)]


def lock_customer(db: DB, user_id: UUID) -> None:
    db.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()


@router.get("/profile")
def get_profile(db: DB, customer: Customer, response: Response) -> Profile | None:
    response.headers["Cache-Control"] = "no-store"
    return db.get(CustomerProfile, customer.user.id)


@router.put("/profile")
def save_profile(data: ProfileInput, db: DB, customer: Customer, response: Response) -> Profile:
    user_id = customer.user.id
    lock_customer(db, user_id)
    if db.get(District, data.district_id) is None:
        raise HTTPException(422, "District not found")
    profile = db.get(CustomerProfile, user_id)
    if profile is None:
        profile = CustomerProfile(user_id=user_id, **data.model_dump())
        db.add(profile)
    else:
        profile.full_name = data.full_name
        profile.locality = data.locality
        profile.district_id = data.district_id
    db.add(AuditLog(actor_id=user_id, action="customer.profile_saved"))
    result = Profile.model_validate(profile)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


def card_response(card: RationCard) -> Card:
    return Card(masked_number=f"•••• {card.number_suffix}", household_size=card.household_size)


@router.get("/ration-card")
def get_card(db: DB, customer: Customer, response: Response) -> Card | None:
    response.headers["Cache-Control"] = "no-store"
    card = db.scalar(select(RationCard).where(RationCard.user_id == customer.user.id))
    return card_response(card) if card else None


@router.put("/ration-card")
def save_card(data: CardInput, db: DB, customer: Customer, request: Request, response: Response) -> Card:
    user_id = customer.user.id
    lock_customer(db, user_id)
    card = db.scalar(select(RationCard).where(RationCard.user_id == user_id).with_for_update())
    number = data.number.get_secret_value() if data.number is not None else None
    digest = None
    if number is not None:
        key = request.app.state.settings.ration_card_key.encode()
        if len(key) < 32:
            raise HTTPException(503, "Ration card registration is not configured")
        digest = hmac.new(key, number.encode(), "sha256").hexdigest()
    if card is None:
        if number is None:
            raise HTTPException(422, "Ration card number required")
        card = RationCard(
            user_id=user_id, number_digest=digest,
            number_suffix=number[-4:], household_size=data.household_size,
        )
        db.add(card)
    else:
        if digest is not None and not hmac.compare_digest(digest, card.number_digest):
            raise HTTPException(409, "Ration card number is already registered")
        active_grants = db.scalar(select(func.count()).select_from(HouseholdRepresentative).where(
            HouseholdRepresentative.card_id == card.id, HouseholdRepresentative.active.is_(True)))
        if data.household_size <= active_grants:
            raise HTTPException(409, "Revoke representatives before reducing household size")
        card.household_size = data.household_size
    db.add(AuditLog(actor_id=user_id, action="customer.ration_card_saved"))
    result = card_response(card)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ration card registration could not be completed") from None
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/districts")
def list_districts(db: DB, customer: Customer, q: Search = "", limit: PageSize = 50, offset: Offset = 0) -> DistrictPage:
    query = select(District)
    if q.strip():
        query = query.where(District.name.icontains(q.strip(), autoescape=True))
    rows = list(db.scalars(query.order_by(District.name, District.id).offset(offset).limit(limit + 1)))
    return DistrictPage(items=rows[:limit], has_more=len(rows) > limit)


def active_shops():
    return select(Shop, District.name).join(District, Shop.district_id == District.id).where(Shop.is_active.is_(True))


def shop_summary(shop: Shop, district_name: str) -> ShopSummary:
    return ShopSummary(
        id=shop.id, code=shop.code, name=shop.name, locality=shop.locality, address=shop.address,
        working_hours=shop.working_hours, district_id=shop.district_id, district_name=district_name,
    )


def official_shops():
    return select(
        OfficialShop.id, OfficialShop.code, (literal("Fair Price Shop ") + OfficialShop.code).label("name"),
        OfficialShop.locality, OfficialShop.address, OfficialShop.working_hours, OfficialShop.district_id,
        District.name.label("district_name"), OfficialShop.taluk, literal(True).label("directory_only"),
        OfficialShop.details_source, OfficialShop.latitude, OfficialShop.longitude,
    ).join(District, District.id == OfficialShop.district_id)


def discovery_shops(include_directory: bool, *, with_coordinates: bool = False):
    managed = select(
        Shop.id, Shop.code, Shop.name, Shop.locality, Shop.address, Shop.working_hours,
        Shop.district_id, District.name.label("district_name"), literal(None, String()).label("taluk"),
        literal(False).label("directory_only"),
        literal(None, String()).label("details_source"),
        OfficialShop.latitude if with_coordinates else literal(None, Float()).label("latitude"),
        OfficialShop.longitude if with_coordinates else literal(None, Float()).label("longitude"),
    ).join(District, District.id == Shop.district_id).where(Shop.is_active.is_(True))
    if with_coordinates:
        managed = managed.join(OfficialShop, and_(OfficialShop.code == Shop.code, OfficialShop.district_id == Shop.district_id))
    if not include_directory:
        return managed.subquery()
    duplicate = select(Shop.id).where(Shop.code == OfficialShop.code, Shop.is_active.is_(True))
    if with_coordinates:
        duplicate = duplicate.where(Shop.district_id == OfficialShop.district_id)
    return managed.union_all(official_shops().where(~duplicate.exists())).subquery()


def filtered_shops(catalog, q, district_id):
    fields = catalog.c
    query = select(catalog)
    if district_id:
        query = query.where(fields.district_id == district_id)
    if term := q.strip():
        conditions = [
            column.icontains(term, autoescape=True)
            for column in (fields.name, fields.code, fields.locality, fields.taluk, fields.address, fields.district_name)
        ]
        try:
            conditions.append(fields.id == UUID(term))
        except ValueError:
            pass
        query = query.where(or_(*conditions))
    return query


@router.get("/shops")
def list_shops(
    db: DB, customer: Customer, q: Search = "", district_id: UUID | None = None,
    limit: PageSize = 12, offset: Offset = 0, include_directory: bool = False,
) -> ShopPage:
    catalog = discovery_shops(include_directory)
    fields = catalog.c
    query = filtered_shops(catalog, q, district_id)
    rows = db.execute(query.order_by(fields.directory_only, fields.name, fields.id)
                      .offset(offset).limit(limit + 1)).mappings().all()
    return ShopPage(items=[ShopSummary.model_validate(row) for row in rows[:limit]], has_more=len(rows) > limit)


@router.post("/shops/nearest")
def nearest_shops(data: NearestShopSearch, db: DB, customer: Customer, response: Response) -> NearbyShopPage:
    response.headers["Cache-Control"] = "no-store"
    catalog = discovery_shops(include_directory=True, with_coordinates=True)
    fields = catalog.c
    lat = radians(data.latitude)
    # The haversine term increases with distance. Sort by it before converting the returned page to kilometres.
    distance = (
        func.power(func.sin((func.radians(fields.latitude) - lat) / 2), 2)
        + cos(lat) * func.cos(func.radians(fields.latitude))
        * func.power(func.sin((func.radians(fields.longitude) - radians(data.longitude)) / 2), 2)
    ).label("distance_term")
    query = filtered_shops(catalog, data.q, data.district_id).add_columns(distance).where(
        fields.latitude.is_not(None), fields.longitude.is_not(None),
    )
    rows = db.execute(query.order_by(distance, fields.id).offset(data.offset).limit(data.limit + 1)).mappings().all()
    return NearbyShopPage(
        items=[NearbyShop.model_validate({
            **row, "distance_km": round(12742 * asin(sqrt(min(1.0, max(0.0, row["distance_term"])))), 3),
        }) for row in rows[:data.limit]],
        has_more=len(rows) > data.limit,
    )


@router.get("/shops/{shop_id}")
def get_shop(shop_id: UUID, db: DB, customer: Customer) -> ShopSummary:
    row = db.execute(active_shops().where(Shop.id == shop_id)).one_or_none()
    if row is not None:
        return shop_summary(*row)
    official = db.execute(official_shops().where(OfficialShop.id == shop_id)).mappings().one_or_none()
    if official is not None:
        return ShopSummary.model_validate(official)
    raise HTTPException(404, "Shop not found")


@router.get("/entitlements")
def get_entitlements(db: DB, customer: Customer, response: Response) -> EntitlementPage:
    response.headers["Cache-Control"] = "no-store"
    month = bookings.service_today(bookings.now_utc()).replace(day=1)
    card_id = db.scalar(select(RationCard.id).where(RationCard.user_id == customer.user.id))
    if card_id is None:
        return EntitlementPage(month=month, has_ration_card=False, items=[])
    rows = db.execute(
        select(MonthlyEntitlement, Commodity).join(Commodity).where(
            MonthlyEntitlement.ration_card_id == card_id, MonthlyEntitlement.month == month,
        ).order_by(Commodity.name, Commodity.id)
    )
    return EntitlementPage(
        month=month, has_ration_card=True, items=[inventory.entitlement_values(*row) for row in rows],
    )


@router.get("/shops/{shop_id}/collection-readiness")
def collection_readiness(shop_id: UUID, db: DB, customer: Customer, response: Response) -> CollectionReadiness:
    response.headers["Cache-Control"] = "no-store"
    bookings.shop_for_booking(db, shop_id)
    month = bookings.service_today(bookings.now_utc()).replace(day=1)
    card_id = db.scalar(select(RationCard.id).where(RationCard.user_id == customer.user.id))
    if card_id is None:
        return CollectionReadiness(month=month, has_ration_card=False, items=[])
    rows = db.execute(
        select(MonthlyEntitlement, Commodity, Inventory.on_hand, RestockAlert.id)
        .select_from(MonthlyEntitlement)
        .join(Commodity, MonthlyEntitlement.commodity_id == Commodity.id)
        .outerjoin(Inventory, and_(Inventory.commodity_id == Commodity.id, Inventory.shop_id == shop_id))
        .outerjoin(RestockAlert, and_(RestockAlert.shop_id == shop_id, RestockAlert.card_id == card_id,
                                     RestockAlert.commodity_id == Commodity.id, RestockAlert.month == month))
        .where(MonthlyEntitlement.ration_card_id == card_id, MonthlyEntitlement.month == month,
               MonthlyEntitlement.allocated_quantity > MonthlyEntitlement.distributed_quantity)
        .order_by(Commodity.name, Commodity.id)
    )
    return CollectionReadiness(month=month, has_ration_card=True, items=[
        CollectionReadinessItem(**inventory.entitlement_values(record, commodity).model_dump(),
                                shop_quantity=stock, restock_alert=alert_id is not None)
        for record, commodity, stock, alert_id in rows
    ])


@router.get("/restock-alerts")
def list_restock_alerts(db: DB, customer: Customer, response: Response,
                        limit: PageSize = 20, offset: Offset = 0) -> RestockAlertPage:
    response.headers["Cache-Control"] = "no-store"
    month = bookings.service_today(bookings.now_utc()).replace(day=1)
    rows = db.execute(
        select(RestockAlert.id, RestockAlert.shop_id, Shop.name.label("shop_name"), Shop.code.label("shop_code"),
               Shop.is_active.label("shop_active"), RestockAlert.commodity_id, Commodity.name.label("commodity_name"),
               Commodity.name_ta.label("commodity_name_ta"), RestockAlert.month)
        .join(RationCard, RationCard.id == RestockAlert.card_id)
        .join(Shop, Shop.id == RestockAlert.shop_id)
        .join(Commodity, Commodity.id == RestockAlert.commodity_id)
        .where(RationCard.user_id == customer.user.id, RestockAlert.month == month)
        .order_by(Shop.name, Commodity.name, RestockAlert.id)
        .offset(offset).limit(limit + 1)
    ).mappings().all()
    return RestockAlertPage(items=[RestockAlertSummary.model_validate(row) for row in rows[:limit]],
                            has_more=len(rows) > limit)


@router.get("/restock-push")
def push_configuration(customer: Customer, response: Response) -> dict[str, str | None]:
    response.headers["Cache-Control"] = "no-store"
    return {"public_key": public_key()}


@router.post("/restock-push/status")
def push_status(data: PushEndpoint, db: DB, customer: Customer, response: Response) -> dict[str, bool]:
    response.headers["Cache-Control"] = "no-store"
    owner = db.scalar(select(RestockPushDevice.user_id).where(RestockPushDevice.endpoint == data.endpoint))
    return {"enabled": owner == customer.user.id}


@router.put("/restock-push", status_code=204)
def enable_push(data: PushDeviceInput, db: DB, customer: Customer) -> None:
    if not public_key():
        raise HTTPException(503, "Mobile push is unavailable")
    owner = customer.user.id
    lock_customer(db, owner)
    registrations = db.scalar(select(func.count()).select_from(RestockPushDevice).where(
        RestockPushDevice.user_id == owner, RestockPushDevice.endpoint != data.endpoint,
    ))
    if registrations >= 5:
        raise HTTPException(409, "Too many push devices")
    insert = postgres_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    fields = {"user_id": owner, "p256dh": data.keys.p256dh, "auth": data.keys.auth, "language": data.language}
    db.execute(insert(RestockPushDevice).values(endpoint=data.endpoint, **fields)
               .on_conflict_do_update(index_elements=["endpoint"], set_=fields))
    db.commit()


@router.delete("/restock-push", status_code=204)
def disable_push(data: PushEndpoint, db: DB, customer: Customer) -> None:
    db.execute(delete(RestockPushDevice).where(
        RestockPushDevice.endpoint == data.endpoint, RestockPushDevice.user_id == customer.user.id,
    ))
    db.commit()


@router.put("/shops/{shop_id}/restock-alerts/{commodity_id}", status_code=204)
def subscribe_restock(shop_id: UUID, commodity_id: UUID, db: DB, customer: Customer) -> None:
    bookings.shop_for_booking(db, shop_id, lock=True)
    month = bookings.service_today(bookings.now_utc()).replace(day=1)
    card_id = db.scalar(select(RationCard.id).where(RationCard.user_id == customer.user.id))
    entitlement = db.get(MonthlyEntitlement, (card_id, month, commodity_id)) if card_id else None
    if entitlement is None or entitlement.allocated_quantity <= entitlement.distributed_quantity:
        raise HTTPException(409, "No remaining entitlement for this commodity")
    stock = db.get(Inventory, (shop_id, commodity_id))
    if stock is not None and stock.on_hand >= entitlement.allocated_quantity - entitlement.distributed_quantity:
        raise HTTPException(409, "There is already enough recorded stock")
    alert = db.scalar(select(RestockAlert.id).where(
        RestockAlert.shop_id == shop_id, RestockAlert.card_id == card_id,
        RestockAlert.commodity_id == commodity_id, RestockAlert.month == month,
    ))
    if alert is None:
        db.add(RestockAlert(shop_id=shop_id, card_id=card_id, commodity_id=commodity_id, month=month))
    db.commit()


@router.delete("/shops/{shop_id}/restock-alerts/{commodity_id}", status_code=204)
def unsubscribe_restock(shop_id: UUID, commodity_id: UUID, db: DB, customer: Customer) -> None:
    if db.scalar(select(Shop.id).where(Shop.id == shop_id).with_for_update()) is None:
        raise HTTPException(404, "Shop not found")
    month = bookings.service_today(bookings.now_utc()).replace(day=1)
    card_id = db.scalar(select(RationCard.id).where(RationCard.user_id == customer.user.id))
    db.execute(delete(RestockAlert).where(
        RestockAlert.shop_id == shop_id, RestockAlert.card_id == card_id,
        RestockAlert.commodity_id == commodity_id, RestockAlert.month == month,
    ))
    db.commit()
