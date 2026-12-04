from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role in ('admin','commission','mol')", name="user_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Organization(Base):
    __tablename__ = "organization"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300), default="Учреждение")
    inn: Mapped[str | None] = mapped_column(String(12))
    director_title: Mapped[str] = mapped_column(String(120), default="Руководитель")
    director_name: Mapped[str] = mapped_column(String(200), default="")
    city: Mapped[str] = mapped_column(String(120), default="")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(6), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    pad: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    next_seq: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            "account_kind in ('balance','off_balance','unaccounted')",
            name="asset_account_kind",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    old_number: Mapped[str | None] = mapped_column(String(80), unique=True)
    new_number: Mapped[str | None] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(400))
    # Количество по учёту: в перечне одна строка может означать несколько штук.
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    mol_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    account_code: Mapped[str | None] = mapped_column(String(20))
    account_kind: Mapped[str] = mapped_column(String(32), default="balance", server_default="balance")
    initial_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    book_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    residual_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    acquired_on: Mapped[date | None] = mapped_column(Date)
    condition: Mapped[str | None] = mapped_column(String(32))
    retired: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    note: Mapped[str | None] = mapped_column(Text)
    # Постановка на учёт под новым номером = первая печать наклейки. Перепечатка дату не меняет.
    labeled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    category: Mapped[Category | None] = relationship()
    location: Mapped[Location | None] = relationship()
    mol: Mapped[User | None] = relationship()
    photos: Mapped[list["Photo"]] = relationship(back_populates="asset")


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    object_key: Mapped[str] = mapped_column(String(300))
    byte_size: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    asset: Mapped[Asset] = relationship(back_populates="photos")


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("status in ('draft','open','closed')", name="campaign_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    reason: Mapped[str] = mapped_column(String(32))
    as_of_date: Mapped[date] = mapped_column(Date)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="draft", server_default="draft")
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    order_number: Mapped[str | None] = mapped_column(String(80))
    order_date: Mapped[date | None] = mapped_column(Date)
    head_name: Mapped[str] = mapped_column(String(200), default="")
    head_approved_on: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    location: Mapped[Location | None] = relationship()
    members: Mapped[list["CampaignMember"]] = relationship(back_populates="campaign", passive_deletes=True)
    lines: Mapped[list["InventoryLine"]] = relationship(back_populates="campaign", passive_deletes=True)


class CampaignMember(Base):
    __tablename__ = "campaign_members"
    __table_args__ = (UniqueConstraint("campaign_id", "user_id", name="member_once"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    is_chair: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Явку отмечают явно: иначе правило кворума (п. 21) никогда не срабатывает.
    present: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    campaign: Mapped[Campaign] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class InventoryLine(Base):
    __tablename__ = "inventory_lines"
    __table_args__ = (UniqueConstraint("campaign_id", "asset_id", name="line_once"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"))
    book_qty: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    actual_qty: Mapped[int | None] = mapped_column(Integer)
    condition: Mapped[str | None] = mapped_column(String(32))
    presence_method: Mapped[str | None] = mapped_column(String(32))
    comment: Mapped[str | None] = mapped_column(Text)
    qualification: Mapped[str | None] = mapped_column(String(32))
    valuation_basis: Mapped[str | None] = mapped_column(String(32))
    valuation_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    recovery: Mapped[str | None] = mapped_column(String(32))
    scanned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    campaign: Mapped[Campaign] = relationship(back_populates="lines")
    asset: Mapped[Asset] = relationship()


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (UniqueConstraint("campaign_id", "user_id", "kind", name="receipt_once"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32))
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
