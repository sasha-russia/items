import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import Response as RawResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import settings
from app.deps import current_user, ensure_not_own_asset, ensure_sees, get_db, require
from app.domain import ACCOUNT_KINDS, CONDITIONS
from app.models import Asset, Photo, User
from app.present import asset_out
from app.schemas import AssetIn, AssetPatch, AssignIn, ScanIn
from app.services.images import compress_image
from app.services.labels import render_label, stamp
from app.services.fuzzy import rank
from app.services.lookup import extract_code, number_core
from app.services.numbers import allocate_number
from app.services.storage import get_bytes, put_jpeg, remove

router = APIRouter(prefix="/api/assets", tags=["assets"])

_LOAD = (
    joinedload(Asset.category),
    joinedload(Asset.location),
    joinedload(Asset.mol),
    selectinload(Asset.photos),
)


def _one(db: Session, asset_id: str) -> Asset:
    asset = db.scalar(select(Asset).where(Asset.id == asset_id).options(*_LOAD))
    if asset is None:
        raise HTTPException(status_code=404, detail="Объект не найден")
    return asset


def _find(db: Session, code: str) -> list[Asset]:
    exact = db.scalars(
        select(Asset)
        .where(or_(Asset.old_number == code, Asset.new_number == code, Asset.id == code))
        .options(*_LOAD)
    ).unique().all()
    if exact:
        return list(exact)
    folded = code.casefold()
    found = list(
        db.scalars(
            select(Asset)
            .where(or_(func.lower(Asset.old_number) == folded, func.lower(Asset.new_number) == folded))
            .options(*_LOAD)
        ).unique().all()
    )
    if found:
        return found
    # Запасной путь: совпадение по цифрам без ведущих нулей и хвостов.
    # «00000303» найдёт «00000303 (1)» и «00000303 (2)» — сотрудник выберет нужный.
    core = number_core(code)
    if core and len(core) >= 3:
        rough = db.scalars(
            select(Asset).where(Asset.old_number.ilike(f"%{core}%")).options(*_LOAD).limit(50)
        ).unique().all()
        by_core = [asset for asset in rough if number_core(asset.old_number) == core]
        if by_core:
            return by_core
    # У части имущества номера нет вовсе: даём найти его по словам из наименования.
    words = [word for word in code.split() if len(word) >= 2]
    if not any(char.isalpha() for char in code) or not words:
        return []
    query = select(Asset).options(*_LOAD)
    for word in words[:5]:
        escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(Asset.name.ilike(f"%{escaped}%", escape="\\"))
    return list(db.scalars(query.order_by(Asset.old_number.is_(None).desc(), Asset.name).limit(20)).unique().all())


def _apply_accounting(asset: Asset, payload, *, creating: bool) -> None:
    data = payload.model_dump(exclude_unset=True) if not creating else payload.model_dump()
    if "account_kind" in data and data["account_kind"] is not None:
        if data["account_kind"] not in ACCOUNT_KINDS:
            raise HTTPException(status_code=400, detail="Неизвестный вид учёта")
        asset.account_kind = data["account_kind"]
    for field in ("account_code", "initial_cost", "book_value", "residual_value", "acquired_on"):
        if field in data:
            setattr(asset, field, data[field])


@router.get("")
def list_assets(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    q: str = "",
    category_id: int | None = None,
    location_id: int | None = None,
    mol_id: int | None = None,
    pending: bool = Query(default=False, description="Только ещё без нового номера"),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
):
    filters = []
    if user.role == "mol":
        filters.append(Asset.mol_id == user.id)
    elif mol_id is not None:
        filters.append(Asset.mol_id == mol_id)
    if category_id is not None:
        filters.append(Asset.category_id == category_id)
    if location_id is not None:
        filters.append(Asset.location_id == location_id)
    if pending:
        filters.append(Asset.new_number.is_(None))
    text = " ".join(q.split())
    if text:
        like = f"%{text}%"
        filters.append(or_(Asset.name.ilike(like), Asset.old_number.ilike(like), Asset.new_number.ilike(like)))
    total = db.scalar(select(func.count()).select_from(Asset).where(*filters))
    rows = db.scalars(
        select(Asset)
        .where(*filters)
        .options(*_LOAD)
        .order_by(Asset.new_number.asc().nulls_last(), Asset.name.asc())
        .limit(limit)
        .offset(offset)
    ).unique().all()
    return {"total": total or 0, "items": [asset_out(row, user) for row in rows]}


@router.post("/scan")
def scan(payload: ScanIn, db: Session = Depends(get_db), user: User = Depends(require("admin", "commission", "mol"))):
    code = extract_code(payload.code)
    if not code:
        raise HTTPException(status_code=400, detail="Пустой код")
    items = _find(db, code)
    matches: dict[str, str] = {}
    if not items:
        # Рукописный номер: предлагаем несколько похожих объектов, человек выбирает.
        numbers = {
            row.id: row.old_number
            for row in db.execute(select(Asset.id, Asset.old_number).where(Asset.old_number.is_not(None)))
        }
        ranked = rank(code, numbers)
        if ranked:
            by_id = {
                item.id: item
                for item in db.scalars(select(Asset).where(Asset.id.in_([c.key for c in ranked])).options(*_LOAD)).unique()
            }
            items = [by_id[c.key] for c in ranked if c.key in by_id]
            matches = {c.key: c.reason for c in ranked}
    if user.role == "mol":
        items = [item for item in items if item.mol_id == user.id]
    out = []
    for item in items:
        data = asset_out(item, user)
        if item.id in matches:
            data["match"] = matches[item.id]
        out.append(data)
    return {"code": code, "items": out, "fuzzy": bool(matches)}


@router.post("")
def create_asset(payload: AssetIn, db: Session = Depends(get_db), user: User = Depends(require("admin", "commission"))):
    if payload.condition is not None and payload.condition not in CONDITIONS:
        raise HTTPException(status_code=400, detail="Неизвестное состояние")
    asset = Asset(id=str(uuid.uuid4()), name=" ".join(payload.name.split()))
    asset.old_number = (payload.old_number or "").strip() or None
    asset.quantity = payload.quantity
    asset.category_id = payload.category_id
    asset.location_id = payload.location_id
    asset.mol_id = payload.mol_id
    asset.condition = payload.condition
    asset.note = payload.note
    _apply_accounting(asset, payload, creating=True)
    db.add(asset)
    db.flush()
    return asset_out(_one(db, asset.id), user)


@router.get("/{asset_id}")
def get_asset(asset_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    asset = _one(db, asset_id)
    ensure_sees(user, asset)
    return asset_out(asset, user)


@router.patch("/{asset_id}")
def patch_asset(
    asset_id: str,
    payload: AssetPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    asset = _one(db, asset_id)
    if user.role != "admin":
        ensure_not_own_asset(user, asset)
    data = payload.model_dump(exclude_unset=True)
    if user.role != "admin":
        for field in ("account_code", "account_kind", "initial_cost", "book_value", "residual_value", "acquired_on"):
            data.pop(field, None)
    if "condition" in data and data["condition"] is not None and data["condition"] not in CONDITIONS:
        raise HTTPException(status_code=400, detail="Неизвестное состояние")
    if payload.clear_old_number:
        asset.old_number = None
    elif "old_number" in data:
        asset.old_number = (data["old_number"] or "").strip() or None
    if data.get("quantity"):
        asset.quantity = data["quantity"]
    for field in ("name", "category_id", "location_id", "mol_id", "condition", "retired", "note"):
        if field in data and field != "name":
            setattr(asset, field, data[field])
    if "name" in data and data["name"]:
        asset.name = " ".join(data["name"].split())
    if user.role == "admin":
        _apply_accounting(asset, payload, creating=False)
    db.flush()
    return asset_out(_one(db, asset.id), user)


@router.post("/{asset_id}/assign")
def assign_number(
    asset_id: str,
    payload: AssignIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    asset = _one(db, asset_id)
    ensure_not_own_asset(user, asset)
    if asset.new_number:
        return asset_out(asset, user)
    category_id = payload.category_id or asset.category_id
    if category_id is None:
        raise HTTPException(status_code=400, detail="Сначала выберите категорию")
    asset.category_id = category_id
    try:
        asset.new_number = allocate_number(db, category_id)
    except LookupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.flush()
    return asset_out(_one(db, asset.id), user)


@router.post("/{asset_id}/photos")
async def add_photo(
    asset_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    asset = _one(db, asset_id)
    ensure_sees(user, asset)
    if user.role == "commission":
        ensure_not_own_asset(user, asset)
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Файл больше 20 МБ")
    if len(raw) < 32:
        raise HTTPException(status_code=400, detail="Файл пустой")
    try:
        jpeg, width, height = compress_image(
            raw,
            max_edge=settings.photo_max_edge,
            quality=settings.photo_jpeg_quality,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Нужен JPEG, PNG или WebP. На iPhone включите «Наиболее совместимые».",
        ) from exc
    key = f"assets/{asset.id}/{uuid.uuid4().hex}.jpg"
    try:
        put_jpeg(key, jpeg)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Хранилище фото недоступно") from exc
    photo = Photo(
        asset_id=asset.id,
        object_key=key,
        byte_size=len(jpeg),
        width=width,
        height=height,
        created_by=user.id,
    )
    db.add(photo)
    db.flush()
    return {"id": photo.id, "byte_size": photo.byte_size, "width": width, "height": height}


@router.get("/{asset_id}/photos/{photo_id}")
def get_photo(asset_id: str, photo_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    asset = _one(db, asset_id)
    ensure_sees(user, asset)
    photo = db.get(Photo, photo_id)
    if photo is None or photo.asset_id != asset.id:
        raise HTTPException(status_code=404, detail="Фото не найдено")
    try:
        data = get_bytes(photo.object_key)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Хранилище фото недоступно") from exc
    return RawResponse(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.delete("/{asset_id}/photos/{photo_id}")
def delete_photo(
    asset_id: str,
    photo_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    photo = db.get(Photo, photo_id)
    if photo is None or photo.asset_id != asset_id:
        raise HTTPException(status_code=404, detail="Фото не найдено")
    remove(photo.object_key)
    db.delete(photo)
    return {"ok": True}


@router.get("/{asset_id}/label.png")
def label_png(asset_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    asset = _one(db, asset_id)
    ensure_sees(user, asset)
    if not asset.new_number:
        raise HTTPException(status_code=400, detail="Сначала присвойте новый номер")
    png = render_label(
        asset_id=asset.id,
        new_number=asset.new_number,
        name=asset.name,
        old_number=asset.old_number,
        labeled_at=stamp(asset),
    )
    filename = quote(f"{asset.new_number}.png")
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{filename}"},
    )
