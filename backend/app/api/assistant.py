"""Read-only answers sourced from the authenticated customer's records."""
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select

from app.ai.assistant_model import classify
from app.api.booking import booking_select
from app.api.customer import Customer, get_entitlements, list_shops
from app.api.dependencies import DB
from app.api.operations import no_store
from app.models.customer import Commodity
from app.models.booking import TokenBooking
from app.models.inventory import Inventory
from app.services import bookings

router = APIRouter(prefix="/api/v1", tags=["assistant"])
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
ShopText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Text
    language: Literal["en", "ta"] = "en"
    shop: ShopText = ""


GUIDANCE = {
    "tokens": ("Book and view collection tokens in My bookings. Sign in to see your token and its status.",
               "எனது முன்பதிவுகள் பகுதியில் டோக்கனைப் பெறலாம். உங்கள் டோக்கன் மற்றும் அதன் நிலையைப் பார்க்க உள்நுழையவும்."),
    "stock": ("Sign in and enter the ration shop name or ID to see its recorded stock.",
              "பதிவுசெய்யப்பட்ட இருப்பைப் பார்க்க உள்நுழைந்து ரேஷன் கடையின் பெயர் அல்லது எண்ணை உள்ளிடவும்."),
    "entitlements": ("Sign in to see your monthly ration allocation and remaining balance.",
                     "உங்கள் மாதாந்திர ரேஷன் ஒதுக்கீடு மற்றும் மீதியைப் பார்க்க உள்நுழையவும்."),
    "shops": ("Sign in and enter a shop name, shop ID, or district to look up locations and hours.",
              "கடை முகவரி மற்றும் நேரத்தைப் பார்க்க உள்நுழைந்து கடை பெயர், கடை எண் அல்லது மாவட்டத்தை உள்ளிடவும்."),
    "unknown": ("Ask one question about a token, shop, stock, or monthly entitlement.",
                "டோக்கன், கடை, இருப்பு அல்லது மாதாந்திர ஒதுக்கீடு பற்றி ஒரு கேள்வி கேளுங்கள்."),
}


def answer(key: str, data: Question):
    return {"intent": key, "answer": GUIDANCE[key][data.language == "ta"], "items": []}


@router.post("/assistant")
def public_assistant(data: Question, response: Response):
    no_store(response)
    return answer(classify(data.question) or "unknown", data)


@router.post("/customer/assistant")
def customer_assistant(data: Question, customer: Customer, db: DB, response: Response):
    no_store(response)
    key = classify(data.question) or "unknown"
    tamil = data.language == "ta"
    if key == "unknown":
        return answer(key, data)
    if key == "tokens":
        recent = db.execute(booking_select().where(TokenBooking.customer_id == customer.user.id)
                            .order_by(TokenBooking.created_at.desc(), TokenBooking.id.desc()).limit(5))
        now = bookings.now_utc()
        rows = [bookings.booking_view(*row, now) for row in recent]
        return {"intent": key, "answer": "சமீபத்திய முன்பதிவுகள்" if tamil else "Your recent bookings",
                "items": [{k: getattr(row, k) for k in ("token_number", "shop_name", "status", "starts_at")} for row in rows]}
    if key == "entitlements":
        page = get_entitlements(db, customer, response)
        return {"intent": key, "answer": "இந்த மாதம் மீதமுள்ள ஒதுக்கீடு" if tamil else "Your remaining monthly entitlement",
                "items": page.items}
    if not data.shop and key == "stock":
        return {"intent": key, "answer": "கடையின் பெயர் அல்லது எண்ணை உள்ளிடவும்." if tamil else "Enter the shop name or ID.",
                "items": []}
    shops = list_shops(db, customer, q=data.shop, limit=5, offset=0).items
    if key == "shops":
        return {"intent": key, "answer": "பொருந்தும் கடைகள்" if tamil else "Matching active shops", "items": shops}
    exact = next((shop for shop in shops if data.shop.casefold() in (shop.code.casefold(), shop.name.casefold())), None)
    shop = exact or (shops[0] if len(shops) == 1 else None)
    if shop is None:
        return {"intent": key, "answer": "சரியான கடை எண்ணை உள்ளிடவும்." if tamil else "Enter the exact shop ID.",
                "items": []}
    rows = db.execute(select(Commodity, Inventory.on_hand).join(Inventory).where(
        Inventory.shop_id == shop.id,
    ).order_by(Commodity.name, Commodity.id).limit(30))
    return {"intent": key, "answer": shop.name,
            "items": [{"name": (item.name_ta if tamil else None) or item.name, "quantity": str(quantity), "unit": item.unit}
                      for item, quantity in rows]}
