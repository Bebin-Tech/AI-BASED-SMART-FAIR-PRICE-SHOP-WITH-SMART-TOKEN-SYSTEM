import re
from base64 import urlsafe_b64decode
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ec import SECP256R1, EllipticCurvePublicKey
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.services.web_push import allowed_endpoint


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: Annotated[str, Field(min_length=2, max_length=120)]
    locality: Annotated[str, Field(min_length=2, max_length=100)]
    district_id: UUID


class Profile(ProfileInput):
    model_config = ConfigDict(from_attributes=True)


class CardInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: Annotated[SecretStr, Field(max_length=32)] | None = None
    household_size: Annotated[int, Field(strict=True, ge=1, le=30)]

    @field_validator("number")
    @classmethod
    def normalize_card(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        number = value.get_secret_value().replace(" ", "").replace("-", "").upper()
        if not re.fullmatch(r"[A-Z0-9]{6,24}", number):
            raise ValueError("Enter a card number with 6 to 24 letters or digits")
        return SecretStr(number)


class Card(BaseModel):
    masked_number: str
    household_size: int


class DistrictSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class ShopSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    locality: str | None
    address: str | None
    working_hours: str | None
    district_id: UUID
    district_name: str
    taluk: str | None = None
    directory_only: bool = False
    details_source: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class DistrictPage(BaseModel):
    items: list[DistrictSummary]
    has_more: bool


class ShopPage(BaseModel):
    items: list[ShopSummary]
    has_more: bool


class NearestShopSearch(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    q: Annotated[str, Field(max_length=120)] = ""
    district_id: UUID | None = None
    limit: Annotated[int, Field(ge=1, le=100)] = 12
    offset: Annotated[int, Field(ge=0, le=100_000)] = 0


class NearbyShop(ShopSummary):
    distance_km: float


class NearbyShopPage(BaseModel):
    items: list[NearbyShop]
    has_more: bool


class EntitlementItem(BaseModel):
    commodity_id: UUID
    name: str
    name_ta: str | None
    unit: str
    allocated_quantity: Decimal
    distributed_quantity: Decimal
    remaining_quantity: Decimal


class EntitlementPage(BaseModel):
    month: date
    has_ration_card: bool
    items: list[EntitlementItem]


class CollectionReadinessItem(EntitlementItem):
    shop_quantity: Decimal | None
    restock_alert: bool


class CollectionReadiness(EntitlementPage):
    items: list[CollectionReadinessItem]


class RestockAlertSummary(BaseModel):
    id: UUID
    shop_id: UUID
    shop_name: str
    shop_code: str
    shop_active: bool
    commodity_id: UUID
    commodity_name: str
    commodity_name_ta: str | None
    month: date


class RestockAlertPage(BaseModel):
    items: list[RestockAlertSummary]
    has_more: bool


class PushEndpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: Annotated[str, Field(max_length=1024)]

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        if not allowed_endpoint(value):
            raise ValueError("Unsupported browser push provider")
        return value


class PushKeys(BaseModel):
    p256dh: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{87}$")]
    auth: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{22}$")]

    @field_validator("p256dh")
    @classmethod
    def validate_public_key(cls, value: str) -> str:
        EllipticCurvePublicKey.from_encoded_point(SECP256R1(), urlsafe_b64decode(value + "="))
        return value


class PushDeviceInput(PushEndpoint):
    keys: PushKeys
    language: Literal["en", "ta"] = "en"
