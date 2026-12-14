from pydantic import BaseModel, ConfigDict

from app.shared.types import Email, Password, Phone, text


class BuyerRegisterIn(BaseModel):
    full_name: text(100)
    email: Email
    phone: Phone | None = None
    password: Password


class BuyerUpdateIn(BaseModel):
    full_name: text(100) | None = None
    phone: Phone | None = None


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: Password


class BuyerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    buyer_id: int
    full_name: str
    email: str
    phone: str | None
    account_status: str


class AddressIn(BaseModel):
    recipient_name: text(100)
    phone: Phone
    street: text(255)
    ward: text(100)
    province: text(100)
    is_default: bool = False


class AddressUpdateIn(BaseModel):
    recipient_name: text(100) | None = None
    phone: Phone | None = None
    street: text(255) | None = None
    ward: text(100) | None = None
    province: text(100) | None = None
    is_default: bool | None = None


class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    address_id: int
    recipient_name: str
    phone: str
    street: str
    ward: str
    province: str
    is_default: bool
