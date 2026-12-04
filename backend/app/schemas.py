from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    email: str
    password: str


class UserIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=200)
    email: str = Field(min_length=5, max_length=200)
    password: str = Field(min_length=8, max_length=200)
    role: str


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=3, max_length=200)
    role: str | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=200)


class OrgIn(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    inn: str | None = Field(default=None, max_length=12)
    director_title: str = Field(min_length=2, max_length=120)
    director_name: str = Field(default="", max_length=200)
    city: str = Field(default="", max_length=120)


class CategoryIn(BaseModel):
    code: str = Field(min_length=1, max_length=6)
    name: str = Field(min_length=2, max_length=200)
    pad: int = Field(default=5, ge=3, le=8)


class CategoryPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    pad: int | None = Field(default=None, ge=3, le=8)
    next_seq: int | None = Field(default=None, ge=1, le=999999)
    active: bool | None = None


class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class AssetIn(BaseModel):
    name: str = Field(min_length=2, max_length=400)
    old_number: str | None = Field(default=None, max_length=80)
    quantity: int = Field(default=1, ge=1, le=100000)
    category_id: int | None = None
    location_id: int | None = None
    mol_id: int | None = None
    account_code: str | None = Field(default=None, max_length=20)
    account_kind: str = "balance"
    initial_cost: Decimal | None = None
    book_value: Decimal | None = None
    residual_value: Decimal | None = None
    acquired_on: date | None = None
    condition: str | None = None
    note: str | None = None


class AssetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=400)
    old_number: str | None = Field(default=None, max_length=80)
    quantity: int | None = Field(default=None, ge=1, le=100000)
    category_id: int | None = None
    location_id: int | None = None
    mol_id: int | None = None
    account_code: str | None = None
    account_kind: str | None = None
    initial_cost: Decimal | None = None
    book_value: Decimal | None = None
    residual_value: Decimal | None = None
    acquired_on: date | None = None
    condition: str | None = None
    retired: bool | None = None
    note: str | None = None
    clear_old_number: bool = False


class ScanIn(BaseModel):
    code: str = Field(min_length=1, max_length=500)


class AssignIn(BaseModel):
    category_id: int | None = None


class CampaignIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    reason: str
    as_of_date: date
    start_date: date
    end_date: date
    location_id: int | None = None
    order_number: str | None = Field(default=None, max_length=80)
    order_date: date | None = None


class CampaignPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=300)
    reason: str | None = None
    as_of_date: date | None = None
    start_date: date | None = None
    end_date: date | None = None
    location_id: int | None = None
    order_number: str | None = None
    order_date: date | None = None
    head_name: str | None = Field(default=None, max_length=200)
    head_approved_on: date | None = None


class MemberIn(BaseModel):
    user_id: int
    is_chair: bool = False


class PresenceIn(BaseModel):
    present: bool


class LineIn(BaseModel):
    actual_qty: int | None = Field(default=None, ge=0, le=100000)
    condition: str | None = None
    presence_method: str | None = None
    comment: str | None = None
    qualification: str | None = None
    valuation_basis: str | None = None
    valuation_amount: Decimal | None = None
    recovery: str | None = None


class UnaccountedIn(BaseModel):
    old_number: str | None = Field(default=None, max_length=80)
    name: str = Field(min_length=2, max_length=400)
    category_id: int
    location_id: int | None = None
    mol_id: int
    note: str | None = None


class ReceiptIn(BaseModel):
    kind: str
    # Председатель или администратор отмечает расписку, подписанную МОЛ на бумаге.
    user_id: int | None = None


class MarkMissingIn(BaseModel):
    recovery: str | None = None
