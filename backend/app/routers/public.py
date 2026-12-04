"""Что видит человек без входа, наведя телефон на QR наклейки.

Только номер, наименование, категория и учреждение: без стоимости, МОЛ и места.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.deps import get_db
from app.models import Asset, Organization
from app.services.lookup import is_uuid

router = APIRouter(prefix="/api/public", tags=["public"])


@router.get("/assets/{asset_id}")
def public_asset(asset_id: str, db: Session = Depends(get_db)):
    if not is_uuid(asset_id):
        raise HTTPException(status_code=404, detail="Объект не найден")
    asset = db.scalar(select(Asset).where(Asset.id == asset_id).options(joinedload(Asset.category)))
    if asset is None:
        raise HTTPException(status_code=404, detail="Объект не найден")
    org = db.get(Organization, 1)
    return {
        "id": asset.id,
        "new_number": asset.new_number,
        "name": asset.name,
        "category_name": asset.category.name if asset.category else None,
        "retired": asset.retired,
        "labeled_at": asset.labeled_at.isoformat() if asset.labeled_at else None,
        "organization": org.name if org else None,
    }
