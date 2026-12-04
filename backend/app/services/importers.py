import csv
import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, Category, Location, User
from app.security import hash_password
from app.services.numbers import bump_sequence

_ALIASES = {
    "old_number": (
        "старый номер",
        "старый инвентарный номер",
        "инвентарный номер",
        "инв номер",
        "инвентарный",
    ),
    "new_number": ("новый номер", "новый инвентарный номер"),
    "name": (
        "наименование",
        "название",
        "объект",
        "основное средство",
        "наименование объекта",
        "наименование основного средства",
        "наименование имущества",
        "имущество",
        "оборудование",
    ),
    "quantity": ("количество", "кол во", "колво", "шт", "количество шт"),
    "category": ("категория", "группа", "код категории"),
    "location": ("место", "местонахождение", "помещение", "кабинет", "место нахождения", "подразделение"),
    "mol": ("мол", "материально ответственное лицо", "ответственный", "ответственное лицо"),
    "email": ("email", "почта", "эл почта"),
    "initial_cost": ("первоначальная", "первоначальная стоимость"),
    "book_value": ("балансовая", "балансовая стоимость", "стоимость"),
    "residual_value": ("остаточная", "остаточная стоимость"),
    "acquired_on": ("дата принятия", "дата принятия к учету", "дата ввода", "дата ввода в эксплуатацию"),
    "account_code": ("счет", "счет учета"),
    "off_balance": ("забалансовый", "забаланс"),
    "retired": ("списан", "выбыл"),
    "note": ("примечание", "комментарий"),
}


class ImportFailed(Exception):
    def __init__(self, errors: list[str]) -> None:
        self.errors = errors


def _header(value: str) -> str:
    text = value.strip().lower().replace("ё", "е").replace("№", " номер ")
    for char in ".,-()/:\n\t":
        text = text.replace(char, " ")
    return " ".join(text.split())


_LOOKUP = {_header(alias): field for field, aliases in _ALIASES.items() for alias in aliases}


def _yes(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"да", "yes", "true", "1", "истина"}


def _money(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01"))
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    text = str(value).strip().replace("\u00a0", "").replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValueError("не понял сумму") from exc


def _day(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("не понял дату")


def _rows_from_csv(data: bytes) -> list[dict]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Excel в русской Windows сохраняет CSV в cp1251.
        text = data.decode("cp1251")
    delimiter = ";" if text.count(";") > text.count(",") else ","
    reader = csv.reader(StringIO(text), delimiter=delimiter)
    table = list(reader)
    return _map_table(table)


def _rows_from_xlsx(data: bytes) -> list[dict]:
    book = load_workbook(BytesIO(data), read_only=True, data_only=True)
    sheet = book.active
    table = [list(row) for row in sheet.iter_rows(values_only=True)]
    return _map_table(table)


def _map_table(table: list[list]) -> list[dict]:
    if not table:
        raise ImportFailed(["Файл пустой"])
    start, fields = _find_header(table)
    if start is None:
        raise ImportFailed(
            ["В первых 30 строках не нашлась строка заголовков с колонкой «Наименование» или «Инвентарный номер»"]
        )
    rows = []
    for offset, raw in enumerate(table[start + 1 :], start=start + 2):
        if raw is None or all(cell is None or str(cell).strip() == "" for cell in raw):
            continue
        item: dict = {"_row": offset}
        for field, cell in zip(fields, raw, strict=False):
            if field and field not in item:
                item[field] = cell
        # Строки «Итого» в конце выгрузок из 1С пропускаем.
        first = next((str(cell).strip().lower() for cell in raw if cell not in (None, "")), "")
        if first.startswith("итого") or first.startswith("всего"):
            continue
        rows.append(item)
    return rows


def _find_header(table: list[list]) -> tuple[int | None, list[str | None]]:
    """Выгрузки из 1С начинаются с шапки отчёта. Ищем строку, где больше всего знакомых колонок."""
    best: tuple[int | None, list[str | None], int] = (None, [], 0)
    for index, row in enumerate(table[:30]):
        fields = [_LOOKUP.get(_header(str(cell))) if cell is not None else None for cell in row]
        if "name" not in fields and "old_number" not in fields:
            continue
        score = len({field for field in fields if field})
        if score > best[2]:
            best = (index, fields, score)
    return best[0], best[1]


def _qty(value) -> int:
    if value is None or value == "":
        return 1
    try:
        number = Decimal(str(value).strip().replace(",", ".").replace("\u00a0", "").replace(" ", ""))
    except InvalidOperation as exc:
        raise ValueError("не понял количество") from exc
    if number != number.to_integral_value() or number < 1:
        raise ValueError("количество должно быть целым и не меньше 1")
    return int(number)


def _fresh_email(db: Session) -> str:
    taken = set(db.scalars(select(User.email)))
    n = 1
    while True:
        email = f"mol{n}@items.local"
        if email not in taken:
            return email
        n += 1


def import_assets(db: Session, data: bytes, filename: str) -> dict:
    try:
        parsed = _rows_from_xlsx(data) if filename.lower().endswith(".xlsx") else _rows_from_csv(data)
    except ImportFailed:
        raise
    except Exception as exc:
        raise ImportFailed([f"Не удалось прочитать файл: {exc}"]) from exc

    categories = db.scalars(select(Category)).all()
    by_code = {item.code.casefold(): item for item in categories}
    by_cat_name = {item.name.casefold(): item for item in categories}
    users = db.scalars(select(User)).all()
    by_user_name: dict[str, User] = {}
    duplicate_names: set[str] = set()
    for user in users:
        key = user.full_name.casefold()
        if key in by_user_name:
            duplicate_names.add(key)
        by_user_name[key] = user

    errors: list[str] = []
    warnings: list[str] = []
    prepared: list[dict] = []
    seen_old: set[str] = set()
    for row in parsed:
        index = row["_row"]
        try:
            name = str(row.get("name") or "").strip()
            old = str(row.get("old_number") or "").strip() or None
            if not name:
                raise ValueError("нет наименования")
            if old and old.casefold() in seen_old:
                raise ValueError(f"номер {old} повторяется в файле")
            if old:
                seen_old.add(old.casefold())
            category = None
            raw_category = str(row.get("category") or "").strip()
            if raw_category:
                category = by_code.get(raw_category.casefold()) or by_cat_name.get(raw_category.casefold())
                if category is None:
                    # Категорию проставят при присвоении нового номера: не останавливаем загрузку.
                    warnings.append(f"Строка {index}: категория «{raw_category}» не найдена, оставлена пустой")
            new_number = str(row.get("new_number") or "").strip() or None
            if new_number and category and not new_number.casefold().startswith(f"{category.code.casefold()}-"):
                raise ValueError("новый номер не начинается с кода категории")
            prepared.append(
                {
                    "name": name,
                    "old_number": old,
                    "quantity": _qty(row.get("quantity")),
                    "new_number": new_number,
                    "category": category,
                    "location": str(row.get("location") or "").strip() or None,
                    "mol": str(row.get("mol") or "").strip() or None,
                    "email": str(row.get("email") or "").strip().lower() or None,
                    "initial_cost": _money(row.get("initial_cost")),
                    "book_value": _money(row.get("book_value")),
                    "residual_value": _money(row.get("residual_value")),
                    "acquired_on": _day(row.get("acquired_on")),
                    "account_code": str(row.get("account_code") or "").strip() or None,
                    "account_kind": "off_balance" if _yes(row.get("off_balance")) else "balance",
                    "retired": _yes(row.get("retired")),
                    "note": str(row.get("note") or "").strip() or None,
                }
            )
        except ValueError as exc:
            errors.append(f"Строка {index}: {exc}")

    if errors:
        raise ImportFailed(errors[:30])

    created_users: list[dict] = []
    created = 0
    updated = 0
    for row in prepared:
        mol = None
        if row["mol"]:
            key = row["mol"].casefold()
            if key in duplicate_names:
                raise ImportFailed([f"В базе два сотрудника с именем «{row['mol']}». Уточните учётку вручную."])
            mol = by_user_name.get(key)
            if mol is None:
                email = row["email"] or _fresh_email(db)
                if db.scalar(select(User.id).where(User.email == email)):
                    raise ImportFailed([f"Почта {email} уже занята"])
                password = secrets.token_urlsafe(9)
                mol = User(
                    full_name=row["mol"],
                    email=email,
                    password_hash=hash_password(password),
                    role="mol",
                    active=True,
                )
                db.add(mol)
                db.flush()
                by_user_name[key] = mol
                created_users.append({"full_name": mol.full_name, "email": email, "password": password})
        location = None
        if row["location"]:
            location = db.scalar(select(Location).where(Location.name == row["location"]))
            if location is None:
                location = Location(name=row["location"])
                db.add(location)
                db.flush()
        asset = None
        if row["old_number"]:
            asset = db.scalar(select(Asset).where(Asset.old_number == row["old_number"]))
        if asset is None:
            asset = Asset(id=_new_id(), name=row["name"], old_number=row["old_number"])
            db.add(asset)
            created += 1
        else:
            updated += 1
        asset.name = row["name"]
        asset.quantity = row["quantity"]
        asset.category = row["category"]
        asset.location = location
        asset.mol = mol
        asset.initial_cost = row["initial_cost"]
        asset.book_value = row["book_value"]
        asset.residual_value = row["residual_value"]
        asset.acquired_on = row["acquired_on"]
        asset.account_code = row["account_code"]
        asset.account_kind = row["account_kind"]
        asset.retired = row["retired"]
        asset.note = row["note"]
        if row["new_number"]:
            other = db.scalar(select(Asset).where(Asset.new_number == row["new_number"], Asset.id != asset.id))
            if other is not None:
                raise ImportFailed([f"Номер {row['new_number']} уже занят"])
            asset.new_number = row["new_number"]
            if row["category"] is not None:
                bump_sequence(row["category"], row["new_number"])
    return {
        "created": created,
        "updated": updated,
        "rows": len(prepared),
        "pieces": sum(row["quantity"] for row in prepared),
        "without_number": sum(1 for row in prepared if not row["old_number"]),
        "users": created_users,
        "warnings": warnings[:30],
        "warnings_total": len(warnings),
    }


def _new_id() -> str:
    import uuid

    return str(uuid.uuid4())
