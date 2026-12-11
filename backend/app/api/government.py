from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select

from app.api.customer import Offset, PageSize
from app.api.dependencies import DB, Principal, require_roles
from app.api.operations import no_store
from app.models.booking import TokenStatus
from app.models.customer import Commodity
from app.models.identity import District, Role, Shop
from app.schemas.government import DirectoryEntry, GovernmentOverview, ReportDirectory, ShopOption
from app.services import bookings
from app.services.government import Scope, build_report

router = APIRouter(prefix="/api/v1/government", tags=["government reporting"])
Government = Annotated[Principal, Depends(require_roles(Role.GOVERNMENT_ADMIN))]
MAX_EXPORT_ROWS = 1000


def report_scope(start: date | None = None, end: date | None = None, district_id: UUID | None = None,
                 shop_id: UUID | None = None, commodity_id: UUID | None = None, status: TokenStatus | None = None,
                 group: Literal["shop", "district"] = "shop") -> Scope:
    end = end or bookings.service_today(bookings.now_utc())
    start = start or end - timedelta(days=min((end - date.min).days, 29))
    if start > end or (end - start).days >= 366:
        raise HTTPException(422, "Choose an ordered date range of at most 366 days")
    return Scope(start, end, district_id, shop_id, commodity_id, status, group)


ReportScope = Annotated[Scope, Depends(report_scope)]


@router.get("/report-options")
def options(admin: Government, db: DB, response: Response) -> ReportDirectory:
    no_store(response)
    return ReportDirectory(
        today=bookings.service_today(bookings.now_utc()),
        districts=[DirectoryEntry(**row) for row in db.execute(select(District.id, District.name)
            .order_by(District.name, District.id)).mappings()],
        shops=[ShopOption(**row) for row in db.execute(select(Shop.id, Shop.name, Shop.code, Shop.district_id, Shop.is_active)
            .order_by(Shop.name, Shop.id)).mappings()],
        commodities=[DirectoryEntry(**row) for row in db.execute(select(Commodity.id, Commodity.name)
            .order_by(Commodity.name, Commodity.id)).mappings()],
    )


@router.get("/overview")
def overview(admin: Government, db: DB, scope: ReportScope, response: Response, limit: PageSize = 20,
             offset: Offset = 0) -> GovernmentOverview:
    no_store(response)
    return build_report(db, scope, bookings.now_utc(), limit, offset)


@router.get("/reports/{format}")
def export(format: Literal["csv", "pdf"], admin: Government, db: DB, scope: ReportScope) -> Response:
    from app.services.government_export import csv_report, pdf_report

    report = build_report(db, scope, bookings.now_utc(), MAX_EXPORT_ROWS)
    if report.total_rows > MAX_EXPORT_ROWS:
        raise HTTPException(422, "Narrow the shop or district filters to export up to 1000 rows")
    body = csv_report(report) if format == "csv" else pdf_report(report)
    response = Response(body, media_type="text/csv" if format == "csv" else "application/pdf", headers={
        "Content-Disposition": f'attachment; filename="pds-{scope.group}-report.{format}"',
    })
    no_store(response)
    return response
