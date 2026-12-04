from decimal import Decimal

from app.models import Asset, User
from app.services.numbers import format_number


def money(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return f"{Decimal(value):.2f}"


def user_out(user: User, *, with_email: bool) -> dict:
    data = {
        "id": user.id,
        "full_name": user.full_name,
        "role": user.role,
        "active": user.active,
    }
    if with_email:
        data["email"] = user.email
    return data


def category_out(category) -> dict:
    return {
        "id": category.id,
        "code": category.code,
        "name": category.name,
        "pad": category.pad,
        "next_seq": category.next_seq,
        "next_number": format_number(category.code, category.next_seq, category.pad),
        "active": category.active,
    }


def asset_out(asset: Asset, viewer: User) -> dict:
    show_money = viewer.role != "mol"
    data = {
        "id": asset.id,
        "old_number": asset.old_number,
        "new_number": asset.new_number,
        "name": asset.name,
        "category_id": asset.category_id,
        "category_code": asset.category.code if asset.category else None,
        "category_name": asset.category.name if asset.category else None,
        "location_id": asset.location_id,
        "location_name": asset.location.name if asset.location else None,
        "mol_id": asset.mol_id,
        "mol_name": asset.mol.full_name if asset.mol else None,
        "condition": asset.condition,
        "retired": asset.retired,
        "note": asset.note,
        "account_kind": asset.account_kind,
        "quantity": asset.quantity,
        "labeled_at": asset.labeled_at.isoformat() if asset.labeled_at else None,
        "photos": [{"id": photo.id} for photo in asset.photos],
    }
    if show_money:
        data.update(
            {
                "account_code": asset.account_code,
                "initial_cost": money(asset.initial_cost),
                "book_value": money(asset.book_value),
                "residual_value": money(asset.residual_value),
                "acquired_on": asset.acquired_on.isoformat() if asset.acquired_on else None,
            }
        )
    return data
