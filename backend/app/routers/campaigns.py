import zipfile
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.deps import ensure_not_own_asset, get_db, require
from app.domain import CONDITIONS, PRESENCE_METHODS, QUALIFICATIONS, REASONS, RECOVERY, VALUATION_BASES
from app.models import Asset, Campaign, CampaignMember, InventoryLine, Organization, Receipt, User
from app.present import money
from app.schemas import CampaignIn, CampaignPatch, LineIn, MarkMissingIn, MemberIn, PresenceIn, ReceiptIn, UnaccountedIn
from app.services.closing import LineState, close_problems, effective_qualification
from app.services.exports import (
    build_1c,
    build_opis,
    build_order_results,
    build_order_start,
    build_variance,
)
from app.services.labels import render_label, stamp

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])

_ASSET = (
    joinedload(Asset.category),
    joinedload(Asset.location),
    joinedload(Asset.mol),
)


def _campaign(db: Session, campaign_id: int) -> Campaign:
    row = db.scalar(
        select(Campaign)
        .where(Campaign.id == campaign_id)
        .options(
            joinedload(Campaign.location),
            selectinload(Campaign.members).joinedload(CampaignMember.user),
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Инвентаризация не найдена")
    return row


def _lines(db: Session, campaign_id: int) -> list[InventoryLine]:
    return list(
        db.scalars(
            select(InventoryLine)
            .where(InventoryLine.campaign_id == campaign_id)
            .options(joinedload(InventoryLine.asset).options(*_ASSET))
            .order_by(InventoryLine.id)
        ).unique().all()
    )


def _scope(db: Session, campaign: Campaign) -> list[Asset]:
    query = select(Asset).where(Asset.retired.is_(False)).options(*_ASSET)
    if campaign.location_id:
        query = query.where(Asset.location_id == campaign.location_id)
    return list(db.scalars(query.order_by(Asset.name)).unique().all())


def _conflicts(campaign: Campaign, assets: list[Asset]) -> list[str]:
    by_mol: dict[int, str] = {}
    for asset in assets:
        if asset.mol_id:
            by_mol.setdefault(asset.mol_id, asset.mol.full_name if asset.mol else str(asset.mol_id))
    problems = []
    for member in campaign.members:
        if member.user_id in by_mol:
            problems.append(
                f"{member.user.full_name} входит в комиссию и является МОЛ в границах этой инвентаризации (п. 20)."
            )
    return problems


def _state(line: InventoryLine) -> LineState:
    asset = line.asset
    return LineState(
        asset_name=asset.name,
        mol_id=asset.mol_id,
        mol_name=asset.mol.full_name if asset.mol else None,
        book_qty=line.book_qty,
        actual_qty=line.actual_qty,
        condition=line.condition,
        qualification=line.qualification,
        valuation_basis=line.valuation_basis,
        valuation_amount=None if line.valuation_amount is None else str(line.valuation_amount),
        recovery=line.recovery,
    )


def _problems(db: Session, campaign: Campaign) -> list[str]:
    lines = _lines(db, campaign.id)
    assets = [line.asset for line in lines]
    present = sum(1 for member in campaign.members if member.present)
    receipts = {
        (row.user_id, row.kind)
        for row in db.scalars(select(Receipt).where(Receipt.campaign_id == campaign.id))
    }
    return _conflicts(campaign, assets) + close_problems(
        present=present,
        total=len(campaign.members),
        has_chair=any(member.is_chair for member in campaign.members),
        lines=[_state(line) for line in lines],
        receipts=receipts,
        head_name=campaign.head_name or "",
        head_approved=campaign.head_approved_on is not None,
    )


def _brief(campaign: Campaign) -> dict:
    return {
        "id": campaign.id,
        "title": campaign.title,
        "reason": campaign.reason,
        "as_of_date": campaign.as_of_date.isoformat(),
        "start_date": campaign.start_date.isoformat(),
        "end_date": campaign.end_date.isoformat(),
        "status": campaign.status,
        "location_id": campaign.location_id,
        "location_name": campaign.location.name if campaign.location else None,
        "order_number": campaign.order_number,
        "order_date": campaign.order_date.isoformat() if campaign.order_date else None,
        "head_name": campaign.head_name,
        "head_approved_on": campaign.head_approved_on.isoformat() if campaign.head_approved_on else None,
    }


def _line_out(line: InventoryLine, viewer: User) -> dict:
    asset = line.asset
    state = _state(line)
    data = {
        "id": line.id,
        "asset_id": asset.id,
        "name": asset.name,
        "old_number": asset.old_number,
        "new_number": asset.new_number,
        "labeled_at": asset.labeled_at.isoformat() if asset.labeled_at else None,
        "location_name": asset.location.name if asset.location else None,
        "mol_id": asset.mol_id,
        "mol_name": asset.mol.full_name if asset.mol else None,
        "account_kind": asset.account_kind,
        "book_qty": line.book_qty,
        "actual_qty": line.actual_qty,
        "condition": line.condition,
        "presence_method": line.presence_method,
        "comment": line.comment,
        "qualification": line.qualification,
        "suggested": effective_qualification(state) if line.qualification is None else line.qualification,
        "valuation_basis": line.valuation_basis,
        "recovery": line.recovery,
    }
    if viewer.role != "mol":
        data["residual_value"] = money(asset.residual_value)
        data["valuation_amount"] = money(line.valuation_amount)
    return data


def _detail(db: Session, campaign: Campaign, viewer: User) -> dict:
    lines = _lines(db, campaign.id)
    if viewer.role == "mol":
        lines = [line for line in lines if line.asset.mol_id == viewer.id]
    receipts = list(db.scalars(select(Receipt).where(Receipt.campaign_id == campaign.id)))
    data = _brief(campaign)
    data["members"] = [
        {
            "user_id": member.user_id,
            "full_name": member.user.full_name,
            "is_chair": member.is_chair,
            "present": member.present,
        }
        for member in campaign.members
    ]
    data["lines"] = [_line_out(line, viewer) for line in lines]
    data["receipts"] = [
        {"user_id": row.user_id, "kind": row.kind, "signed_at": row.signed_at.isoformat()} for row in receipts
    ]
    data["summary"] = _summary(lines)
    data["problems"] = _problems(db, campaign) if viewer.role != "mol" and campaign.status == "open" else []
    return data


def _summary(lines: list[InventoryLine]) -> dict:
    """Сверка перечня с фактом: что нашли, чего нет («воздух»), что ещё не смотрели."""
    out = {"total": 0, "found": 0, "missing": 0, "partial": 0, "unchecked": 0, "surplus": 0, "unaccounted": 0}
    for line in lines:
        if line.book_qty == 0 or line.asset.account_kind == "unaccounted":
            # Не было в перечне, нашли на месте.
            out["unaccounted"] += 1
            continue
        out["total"] += 1
        if line.actual_qty is None:
            out["unchecked"] += 1
        elif line.actual_qty <= 0 or line.condition == "missing":
            out["missing"] += 1
        elif line.actual_qty < line.book_qty:
            out["partial"] += 1
        else:
            out["found"] += 1
            if line.actual_qty > line.book_qty:
                out["surplus"] += 1
    return out


def _file(payload: tuple[bytes, str, str]) -> Response:
    data, filename, media = payload
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("")
def list_campaigns(db: Session = Depends(get_db), user: User = Depends(require("admin", "commission", "mol"))):
    rows = db.scalars(
        select(Campaign).options(joinedload(Campaign.location)).order_by(Campaign.id.desc())
    ).unique().all()
    if user.role == "mol":
        mine = set(
            db.scalars(
                select(InventoryLine.campaign_id)
                .join(Asset, Asset.id == InventoryLine.asset_id)
                .where(Asset.mol_id == user.id)
            )
        )
        rows = [row for row in rows if row.id in mine]
    return [_brief(row) for row in rows]


@router.get("/current")
def current_campaign(db: Session = Depends(get_db), user: User = Depends(require("admin", "commission", "mol"))):
    row = db.scalar(
        select(Campaign)
        .where(Campaign.status == "open")
        .options(joinedload(Campaign.location))
        .order_by(Campaign.id.desc())
    )
    if row is None:
        return None
    if user.role == "mol":
        linked = db.scalar(
            select(InventoryLine.id)
            .join(Asset, Asset.id == InventoryLine.asset_id)
            .where(InventoryLine.campaign_id == row.id, Asset.mol_id == user.id)
        )
        if linked is None:
            return None
    return _brief(row)


@router.post("")
def create_campaign(
    payload: CampaignIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    if payload.reason not in REASONS:
        raise HTTPException(status_code=400, detail="Неизвестный повод")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="Дата окончания раньше даты начала")
    row = Campaign(
        title=payload.title.strip(),
        reason=payload.reason,
        as_of_date=payload.as_of_date,
        start_date=payload.start_date,
        end_date=payload.end_date,
        location_id=payload.location_id,
        order_number=(payload.order_number or "").strip() or None,
        order_date=payload.order_date,
        created_by=user.id,
        status="draft",
        head_name="",
    )
    db.add(row)
    db.flush()
    return _detail(db, _campaign(db, row.id), user)


@router.get("/{campaign_id}")
def get_campaign(campaign_id: int, db: Session = Depends(get_db), user: User = Depends(require("admin", "commission", "mol"))):
    return _detail(db, _campaign(db, campaign_id), user)


@router.patch("/{campaign_id}")
def patch_campaign(
    campaign_id: int,
    payload: CampaignPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    row = _campaign(db, campaign_id)
    if row.status == "closed":
        raise HTTPException(status_code=409, detail="Инвентаризация уже завершена")
    data = payload.model_dump(exclude_unset=True)
    if row.status != "draft":
        for field in ("reason", "as_of_date", "location_id"):
            data.pop(field, None)
    if "reason" in data and data["reason"] not in REASONS:
        raise HTTPException(status_code=400, detail="Неизвестный повод")
    for field in (
        "title",
        "reason",
        "as_of_date",
        "start_date",
        "end_date",
        "location_id",
        "order_number",
        "order_date",
        "head_name",
        "head_approved_on",
    ):
        if field in data:
            value = data[field]
            if isinstance(value, str):
                value = value.strip()
            setattr(row, field, value)
    return _detail(db, _campaign(db, row.id), user)


@router.delete("/{campaign_id}")
def delete_campaign(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    row = _campaign(db, campaign_id)
    if row.status != "draft":
        raise HTTPException(status_code=409, detail="Удалить можно только черновик")
    db.execute(delete(Receipt).where(Receipt.campaign_id == row.id))
    db.delete(row)
    return {"ok": True}


@router.post("/{campaign_id}/members")
def add_member(
    campaign_id: int,
    payload: MemberIn,
    db: Session = Depends(get_db),
    _: User = Depends(require("admin", "commission")),
):
    row = _campaign(db, campaign_id)
    if row.status == "closed":
        raise HTTPException(status_code=409, detail="Инвентаризация уже завершена")
    person = db.get(User, payload.user_id)
    if person is None or not person.active:
        raise HTTPException(status_code=404, detail="Сотрудник не найден")
    assets = _scope(db, row) if row.status == "draft" else [line.asset for line in _lines(db, row.id)]
    if any(asset.mol_id == person.id for asset in assets):
        raise HTTPException(
            status_code=409,
            detail=f"{person.full_name} — МОЛ объектов этой инвентаризации и не может входить в комиссию (п. 20).",
        )
    existing = next((member for member in row.members if member.user_id == person.id), None)
    if payload.is_chair:
        for member in row.members:
            member.is_chair = False
    if existing:
        existing.is_chair = payload.is_chair or existing.is_chair
    else:
        db.add(CampaignMember(campaign_id=row.id, user_id=person.id, is_chair=payload.is_chair, present=False))
    db.flush()
    db.expire(row)
    return _detail(db, _campaign(db, row.id), _)


@router.patch("/{campaign_id}/members/{user_id}")
def mark_presence(
    campaign_id: int,
    user_id: int,
    payload: PresenceIn,
    db: Session = Depends(get_db),
    actor: User = Depends(require("admin", "commission")),
):
    row = _campaign(db, campaign_id)
    if row.status == "closed":
        raise HTTPException(status_code=409, detail="Инвентаризация уже завершена")
    is_chair = any(member.is_chair and member.user_id == actor.id for member in row.members)
    if actor.role != "admin" and not is_chair:
        raise HTTPException(status_code=403, detail="Явку отмечает председатель или администратор")
    member = next((item for item in row.members if item.user_id == user_id), None)
    if member is None:
        raise HTTPException(status_code=404, detail="Этого человека нет в комиссии")
    member.present = payload.present
    return _detail(db, row, actor)


@router.post("/{campaign_id}/open")
def open_campaign(campaign_id: int, db: Session = Depends(get_db), user: User = Depends(require("admin", "commission"))):
    row = _campaign(db, campaign_id)
    if row.status != "draft":
        raise HTTPException(status_code=409, detail="Открыть можно только черновик")
    if not row.members or not any(member.is_chair for member in row.members):
        raise HTTPException(status_code=400, detail="Нужны председатель и хотя бы он один в комиссии")
    assets = _scope(db, row)
    conflict = _conflicts(row, assets)
    if conflict:
        raise HTTPException(status_code=409, detail={"problems": conflict})
    already = db.scalar(select(Campaign.id).where(Campaign.status == "open", Campaign.id != row.id))
    if already:
        raise HTTPException(status_code=409, detail="Уже есть другая открытая инвентаризация. Сначала завершите её.")
    for asset in assets:
        db.add(InventoryLine(campaign_id=row.id, asset_id=asset.id, book_qty=asset.quantity or 1))
    row.status = "open"
    db.flush()
    return _detail(db, _campaign(db, row.id), user)


@router.post("/{campaign_id}/sync")
def sync_campaign(campaign_id: int, db: Session = Depends(get_db), user: User = Depends(require("admin", "commission"))):
    row = _campaign(db, campaign_id)
    if row.status != "open":
        raise HTTPException(status_code=409, detail="Пополнять список можно у открытой инвентаризации")
    existing = {line.asset_id for line in _lines(db, row.id)}
    added = 0
    for asset in _scope(db, row):
        if asset.id in existing:
            continue
        db.add(InventoryLine(campaign_id=row.id, asset_id=asset.id, book_qty=asset.quantity or 1))
        added += 1
    db.flush()
    detail = _detail(db, _campaign(db, row.id), user)
    detail["added"] = added
    return detail


@router.post("/{campaign_id}/lines/by-asset/{asset_id}")
def mark_asset(
    campaign_id: int,
    asset_id: str,
    payload: LineIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    return _save_line(db, _campaign(db, campaign_id), asset_id, payload, user)


@router.patch("/{campaign_id}/lines/{line_id}")
def patch_line(
    campaign_id: int,
    line_id: int,
    payload: LineIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    row = _campaign(db, campaign_id)
    line = db.get(InventoryLine, line_id)
    if line is None or line.campaign_id != row.id:
        raise HTTPException(status_code=404, detail="Строка не найдена")
    return _save_line(db, row, line.asset_id, payload, user)


def _save_line(db: Session, campaign: Campaign, asset_id: str, payload: LineIn, user: User) -> dict:
    if campaign.status != "open":
        raise HTTPException(status_code=409, detail="Отметки ставятся в открытой инвентаризации")
    line = db.scalar(
        select(InventoryLine)
        .where(InventoryLine.campaign_id == campaign.id, InventoryLine.asset_id == asset_id)
        .options(joinedload(InventoryLine.asset).options(*_ASSET))
    )
    if line is None:
        raise HTTPException(status_code=404, detail="Этого объекта нет в описи. Если он новый, заведите его как неучтённый.")
    ensure_not_own_asset(user, line.asset)
    data = payload.model_dump(exclude_unset=True)
    if "condition" in data and data["condition"] is not None and data["condition"] not in CONDITIONS:
        raise HTTPException(status_code=400, detail="Неизвестное состояние")
    if "presence_method" in data and data["presence_method"] is not None and data["presence_method"] not in PRESENCE_METHODS:
        raise HTTPException(status_code=400, detail="Неизвестный способ проверки")
    if "qualification" in data and data["qualification"] is not None and data["qualification"] not in QUALIFICATIONS:
        raise HTTPException(status_code=400, detail="Неизвестная квалификация")
    if "valuation_basis" in data and data["valuation_basis"] is not None and data["valuation_basis"] not in VALUATION_BASES:
        raise HTTPException(status_code=400, detail="Неизвестное основание оценки")
    if "recovery" in data and data["recovery"] is not None and data["recovery"] not in RECOVERY:
        raise HTTPException(status_code=400, detail="Неизвестный способ отнесения")
    for field in (
        "actual_qty",
        "condition",
        "presence_method",
        "comment",
        "qualification",
        "valuation_basis",
        "valuation_amount",
        "recovery",
    ):
        if field in data:
            setattr(line, field, data[field])
    if "condition" in data and data["condition"]:
        line.asset.condition = data["condition"]
    line.scanned_by = user.id
    line.scanned_at = datetime.now(timezone.utc)
    db.flush()
    return _line_out(line, user)


@router.post("/{campaign_id}/lines/mark-missing")
def mark_missing(
    campaign_id: int,
    payload: MarkMissingIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    """Конец обхода: всё, что так и не нашли, — «нет на месте». Свои объекты МОЛ не трогает (п. 20)."""
    row = _campaign(db, campaign_id)
    if row.status != "open":
        raise HTTPException(status_code=409, detail="Отметки ставятся в открытой инвентаризации")
    if payload.recovery is not None and payload.recovery not in RECOVERY:
        raise HTTPException(status_code=400, detail="Неизвестный способ отнесения")
    now = datetime.now(timezone.utc)
    marked = skipped = 0
    for line in _lines(db, row.id):
        if line.actual_qty is not None:
            continue
        if line.asset.mol_id == user.id:
            skipped += 1
            continue
        line.actual_qty = 0
        line.condition = "missing"
        line.presence_method = "inspection"
        if payload.recovery:
            line.recovery = payload.recovery
        line.scanned_by = user.id
        line.scanned_at = now
        marked += 1
    db.flush()
    return {"marked": marked, "skipped_own": skipped}


@router.post("/{campaign_id}/unaccounted")
def add_unaccounted(
    campaign_id: int,
    payload: UnaccountedIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission")),
):
    row = _campaign(db, campaign_id)
    if row.status != "open":
        raise HTTPException(status_code=409, detail="Неучтённый объект добавляется в открытую инвентаризацию")
    if payload.mol_id == user.id:
        raise HTTPException(status_code=409, detail="Нельзя оформить объект, за который отвечаете вы сами (п. 20).")
    mol = db.get(User, payload.mol_id)
    if mol is None:
        raise HTTPException(status_code=404, detail="МОЛ не найден")
    import uuid

    asset = Asset(
        id=str(uuid.uuid4()),
        name=" ".join(payload.name.split()),
        old_number=(payload.old_number or "").strip() or None,
        category_id=payload.category_id,
        location_id=payload.location_id,
        mol_id=payload.mol_id,
        account_kind="unaccounted",
        condition="ok",
        note=payload.note,
    )
    db.add(asset)
    db.flush()
    line = InventoryLine(
        campaign_id=row.id,
        asset_id=asset.id,
        book_qty=0,
        actual_qty=1,
        condition="ok",
        presence_method="inspection",
        qualification="surplus",
        scanned_by=user.id,
        scanned_at=datetime.now(timezone.utc),
    )
    db.add(line)
    db.flush()
    return {"asset_id": asset.id, "line_id": line.id}


@router.post("/{campaign_id}/receipts")
def sign_receipt(
    campaign_id: int,
    payload: ReceiptIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("admin", "commission", "mol")),
):
    if payload.kind not in {"documents", "acceptance"}:
        raise HTTPException(status_code=400, detail="Неизвестный вид расписки")
    row = _campaign(db, campaign_id)
    if row.status != "open":
        raise HTTPException(status_code=409, detail="Расписка подписывается в открытой инвентаризации")
    signer_id = user.id
    if payload.user_id is not None and payload.user_id != user.id:
        is_chair = any(member.is_chair and member.user_id == user.id for member in row.members)
        if user.role != "admin" and not is_chair:
            raise HTTPException(status_code=403, detail="Бумажную расписку отмечает председатель или администратор")
        signer_id = payload.user_id
    owns = db.scalar(
        select(InventoryLine.id)
        .join(Asset, Asset.id == InventoryLine.asset_id)
        .where(InventoryLine.campaign_id == row.id, Asset.mol_id == signer_id)
    )
    if owns is None:
        raise HTTPException(status_code=403, detail="Расписку подписывает МОЛ объектов этой инвентаризации")
    existing = db.scalar(
        select(Receipt).where(Receipt.campaign_id == row.id, Receipt.user_id == signer_id, Receipt.kind == payload.kind)
    )
    if existing is None:
        db.add(Receipt(campaign_id=row.id, user_id=signer_id, kind=payload.kind))
        db.flush()
    return _detail(db, _campaign(db, row.id), user)


@router.post("/{campaign_id}/close")
def close_campaign(campaign_id: int, db: Session = Depends(get_db), user: User = Depends(require("admin", "commission"))):
    row = _campaign(db, campaign_id)
    if row.status != "open":
        raise HTTPException(status_code=409, detail="Завершить можно открытую инвентаризацию")
    problems = _problems(db, row)
    if problems:
        raise HTTPException(status_code=422, detail={"problems": problems})
    for line in _lines(db, row.id):
        if line.qualification is None:
            line.qualification = effective_qualification(_state(line))
    row.status = "closed"
    row.closed_at = datetime.now(timezone.utc)
    db.flush()
    return _detail(db, _campaign(db, row.id), user)


def _export_lines(db: Session, campaign_id: int) -> tuple[Campaign, list[InventoryLine], Organization]:
    campaign = _campaign(db, campaign_id)
    org = db.get(Organization, 1)
    if org is None:
        raise HTTPException(status_code=500, detail="Не заполнено учреждение")
    return campaign, _lines(db, campaign_id), org


@router.get("/{campaign_id}/export/1c")
def export_1c(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    campaign, lines, _org = _export_lines(db, campaign_id)
    return _file(build_1c(campaign, lines))


@router.get("/{campaign_id}/export/opis")
def export_opis(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin", "commission"))):
    campaign, lines, _org = _export_lines(db, campaign_id)
    return _file(build_opis(campaign, lines))


@router.get("/{campaign_id}/export/variance")
def export_variance(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin", "commission"))):
    campaign, lines, _org = _export_lines(db, campaign_id)
    return _file(build_variance(campaign, lines))


@router.get("/{campaign_id}/export/order-start")
def export_order_start(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin", "commission"))):
    campaign, _lines_rows, org = _export_lines(db, campaign_id)
    return _file(build_order_start(org, campaign))


@router.get("/{campaign_id}/export/order-results")
def export_order_results(
    campaign_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin", "commission"))
):
    campaign, lines, org = _export_lines(db, campaign_id)
    return _file(build_order_results(org, campaign, lines))


@router.get("/{campaign_id}/labels.zip")
def labels_zip(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin", "commission"))):
    _campaign(db, campaign_id)
    lines = _lines(db, campaign_id)
    buffer = BytesIO()
    count = 0
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for line in lines:
            asset = line.asset
            if not asset.new_number:
                continue
            archive.writestr(
                f"{asset.new_number}.png",
                render_label(
                    asset_id=asset.id,
                    new_number=asset.new_number,
                    name=asset.name,
                    old_number=asset.old_number,
                    labeled_at=stamp(asset),
                ),
            )
            count += 1
            if count >= 500:
                break
    if count == 0:
        raise HTTPException(status_code=400, detail="Нет объектов с новым номером")
    filename = quote(f"nakleyki-{campaign_id}.zip")
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )
