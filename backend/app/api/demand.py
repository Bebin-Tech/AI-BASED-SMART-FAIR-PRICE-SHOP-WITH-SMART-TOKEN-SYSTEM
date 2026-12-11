import csv
from io import StringIO
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.booking import ShopAdmin, ShopOperator
from app.api.customer import Offset, PageSize, Search
from app.api.dependencies import DB
from app.api.operations import no_store
from app.schemas.demand import CommodityForecast, ForecastPage
from app.services import bookings, demand

router = APIRouter(prefix="/api/v1/shops", tags=["stock demand forecasting"])


@router.get("/{shop_id}/demand-forecast")
def shop_forecast(
    shop_id: UUID, admin: ShopAdmin, operator: ShopOperator, db: DB, response: Response,
    q: Search = "", limit: PageSize = 20, offset: Offset = 0,
) -> ForecastPage:
    now = bookings.now_utc()
    month = bookings.service_today(now).replace(day=1)
    shop = bookings.shop_for_booking(db, shop_id)
    items, more = demand.forecast_page(db, shop_id, month, search=q, limit=limit, offset=offset)
    no_store(response)
    return ForecastPage(shop_name=shop.name, month=month, as_of=now, items=items, has_more=more)


def spreadsheet_text(value: str) -> str:
    return f"'{value}" if value.lstrip().startswith(("=", "+", "-", "@")) else value


@router.get("/{shop_id}/demand-forecast.csv")
def export_forecast(
    shop_id: UUID, admin: ShopAdmin, operator: ShopOperator, db: DB, q: Search = "",
) -> StreamingResponse:
    now = bookings.now_utc()
    month = bookings.service_today(now).replace(day=1)
    engine = db.get_bind()

    def report():
        buffer = StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow([
            "As of UTC", "Shop ID", "Commodity code", "Commodity", "Unit", "Month", "Available stock",
            "Low stock threshold", "Low stock", "Distributed this month", "History months", "Forecast method",
            "Estimated monthly demand", "Expected remaining demand", "Projected shortage",
            "Recommended replenishment", "Estimated demand next month", "Validation MAE",
            "Next-month shortage without new deliveries",
        ])
        yield "\ufeff" + buffer.getvalue()
        page_size = 100
        offset = 0
        with Session(engine) as session:
            more = True
            while more:
                items, more = demand.forecast_page(session, shop_id, month, search=q, limit=page_size, offset=offset)
                offset += page_size
                buffer.seek(0)
                buffer.truncate(0)
                for item in items:
                    projection = item.forecast
                    writer.writerow([
                        now.isoformat(), str(shop_id), spreadsheet_text(item.commodity.code),
                        spreadsheet_text(item.commodity.name), spreadsheet_text(item.commodity.unit),
                        month.isoformat(), item.on_hand, item.low_stock_level, item.low_stock,
                        item.distributed_this_month, item.contiguous_history_months,
                        *([projection.method, projection.monthly_demand, projection.expected_remaining,
                           projection.shortage_quantity, projection.recommended_replenishment,
                           projection.next_month_demand, projection.mae, projection.next_month_shortage_without_deliveries]
                          if projection else ["insufficient_history", "", "", "", "", "", "", ""]),
                    ])
                yield buffer.getvalue()

    return StreamingResponse(report(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="stock-forecast-{shop_id}.csv"',
        "Cache-Control": "no-store",
    })


@router.get("/{shop_id}/demand-forecast/{commodity_id}")
def commodity_forecast(
    shop_id: UUID, commodity_id: UUID, admin: ShopAdmin, operator: ShopOperator, db: DB, response: Response,
) -> CommodityForecast:
    now = bookings.now_utc()
    month = bookings.service_today(now).replace(day=1)
    shop = bookings.shop_for_booking(db, shop_id)
    items, _ = demand.forecast_page(db, shop_id, month, commodity_id=commodity_id, limit=1)
    if not items:
        raise HTTPException(404, "Commodity not configured at this shop")
    no_store(response)
    return CommodityForecast(
        shop_name=shop.name, month=month, as_of=now, item=items[0],
        history=demand.utilization(db, shop_id, commodity_id, month),
    )
