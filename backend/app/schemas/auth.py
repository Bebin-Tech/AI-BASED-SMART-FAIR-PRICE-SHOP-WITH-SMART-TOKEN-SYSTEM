from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from app.models.identity import Role


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[EmailStr, Field(max_length=254)]
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email: str) -> str:
        return email.casefold()


class Registration(Credentials):
    password: Annotated[SecretStr, Field(min_length=12, max_length=128)]


class FirebaseExchange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_token: Annotated[SecretStr, Field(min_length=1, max_length=8192)]


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str | None
    phone: str | None
    role: Role
    shop_ids: list[UUID]


class StaffRegistration(Registration):
    role: Role
    shop_id: UUID
