from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deps import get_db, require
from app.domain import ROLES
from app.models import Category, Location, Organization, User
from app.present import category_out, user_out
from app.schemas import CategoryIn, CategoryPatch, LocationIn, OrgIn, UserIn, UserPatch
from app.security import hash_password
from app.services.importers import ImportFailed, import_assets

router = APIRouter(prefix="/api", tags=["catalog"])


def _clean_code(code: str) -> str:
    cleaned = code.strip().upper().replace("Ё", "Е")
    if not cleaned or len(cleaned) > 6 or any(char.isspace() for char in cleaned):
        raise HTTPException(status_code=400, detail="Код категории — до 6 знаков без пробелов")
    return cleaned


@router.get("/org")
def get_org(db: Session = Depends(get_db), _: User = Depends(require("admin", "commission", "mol"))):
    org = db.get(Organization, 1)
    return {
        "name": org.name,
        "inn": org.inn,
        "director_title": org.director_title,
        "director_name": org.director_name,
        "city": org.city,
    }


@router.put("/org")
def put_org(payload: OrgIn, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    org = db.get(Organization, 1)
    if org is None:
        org = Organization(id=1)
        db.add(org)
    org.name = payload.name.strip()
    org.inn = (payload.inn or "").strip() or None
    org.director_title = payload.director_title.strip()
    org.director_name = payload.director_name.strip()
    org.city = payload.city.strip()
    return {
        "name": org.name,
        "inn": org.inn,
        "director_title": org.director_title,
        "director_name": org.director_name,
        "city": org.city,
    }


@router.get("/categories")
def list_categories(db: Session = Depends(get_db), _: User = Depends(require("admin", "commission", "mol"))):
    rows = db.scalars(select(Category).order_by(Category.code)).all()
    return [category_out(row) for row in rows]


@router.post("/categories")
def create_category(payload: CategoryIn, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    code = _clean_code(payload.code)
    if db.scalar(select(Category.id).where(Category.code == code)):
        raise HTTPException(status_code=409, detail="Такой код уже есть")
    row = Category(code=code, name=payload.name.strip(), pad=payload.pad, next_seq=1, active=True)
    db.add(row)
    db.flush()
    return category_out(row)


@router.patch("/categories/{category_id}")
def patch_category(
    category_id: int,
    payload: CategoryPatch,
    db: Session = Depends(get_db),
    _: User = Depends(require("admin")),
):
    row = db.get(Category, category_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Категория не найдена")
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.pad is not None:
        row.pad = payload.pad
    if payload.next_seq is not None:
        row.next_seq = payload.next_seq
    if payload.active is not None:
        row.active = payload.active
    return category_out(row)


@router.get("/locations")
def list_locations(db: Session = Depends(get_db), _: User = Depends(require("admin", "commission", "mol"))):
    rows = db.scalars(select(Location).order_by(Location.name)).all()
    return [{"id": row.id, "name": row.name} for row in rows]


@router.post("/locations")
def create_location(payload: LocationIn, db: Session = Depends(get_db), _: User = Depends(require("admin", "commission"))):
    name = " ".join(payload.name.split())
    existing = db.scalar(select(Location).where(Location.name == name))
    if existing:
        return {"id": existing.id, "name": existing.name}
    row = Location(name=name)
    db.add(row)
    db.flush()
    return {"id": row.id, "name": row.name}


@router.get("/users")
def list_users(db: Session = Depends(get_db), actor: User = Depends(require("admin", "commission"))):
    rows = db.scalars(select(User).order_by(User.full_name)).all()
    return [user_out(row, with_email=actor.role == "admin") for row in rows]


@router.post("/users")
def create_user(payload: UserIn, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    if payload.role not in ROLES:
        raise HTTPException(status_code=400, detail="Неизвестная роль")
    email = payload.email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Такая почта уже есть")
    row = User(
        full_name=" ".join(payload.full_name.split()),
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        active=True,
    )
    db.add(row)
    db.flush()
    return user_out(row, with_email=True)


@router.patch("/users/{user_id}")
def patch_user(user_id: int, payload: UserPatch, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    row = db.get(User, user_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Сотрудник не найден")
    if payload.role is not None and payload.role not in ROLES:
        raise HTTPException(status_code=400, detail="Неизвестная роль")
    losing_admin = row.role == "admin" and row.active and (
        (payload.role is not None and payload.role != "admin") or payload.active is False
    )
    if losing_admin:
        admins = db.scalar(
            select(func.count()).select_from(User).where(User.role == "admin", User.active.is_(True))
        )
        if admins <= 1:
            raise HTTPException(status_code=409, detail="Должен остаться хотя бы один администратор")
    if payload.full_name is not None:
        row.full_name = " ".join(payload.full_name.split())
    if payload.role is not None:
        row.role = payload.role
    if payload.active is not None:
        row.active = payload.active
    if payload.password is not None:
        row.password_hash = hash_password(payload.password)
    return user_out(row, with_email=True)


@router.post("/import")
async def import_registry(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=False, description="Только проверить файл и показать, что будет загружено"),
    default_mol_id: int | None = Query(default=None, description="МОЛ для строк, где он не указан"),
    default_location: str | None = Query(default=None, max_length=200, description="Место для строк без места"),
    db: Session = Depends(get_db),
    _: User = Depends(require("admin")),
):
    name = file.filename or "import.csv"
    if not name.lower().endswith((".csv", ".xlsx")):
        raise HTTPException(status_code=400, detail="Нужен файл CSV или XLSX")
    data = await file.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Файл больше 15 МБ")
    try:
        report = import_assets(db, data, name, default_mol_id=default_mol_id, default_location=default_location)
    except ImportFailed as exc:
        raise HTTPException(status_code=400, detail={"errors": exc.errors}) from exc
    if dry_run:
        db.rollback()
        report["dry_run"] = True
        report["new_mols"] = [item["full_name"] for item in report["users"]]
        report["users"] = []
    return report
