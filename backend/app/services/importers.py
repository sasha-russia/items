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
_BY_LENGTH = sorted(_LOOKUP, key=len, reverse=True)


def _field(cell) -> str | None:
    """Колонка по заголовку. «Балансовая стоимость, руб.» тоже узнаётся: по началу заголовка."""
    if cell is None:
        return None
    header = _header(str(cell))
    if not header:
        return None
    if header in _LOOKUP:
        return _LOOKUP[header]
    for alias in _BY_LENGTH:
        if len(alias) >= 4 and header.startswith(alias + " "):
            return _LOOKUP[alias]
    return None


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
        fields = [_field(cell) for cell in row]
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
    if number != number.to_integral_value():
        raise ValueError("количество должно быть целым")
    return int(number)


def _fresh_email(db: Session) -> str:
    taken = set(db.scalars(select(User.email)))
    n = 1
    while True:
        email = f"mol{n}@items.local"
        if email not in taken:
            return email
        n += 1


def import_assets(
    db: Session,
    data: bytes,
    filename: str,
    *,
    default_mol_id: int | None = None,
    default_location: str | None = None,
) -> dict:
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
            old = str(row.get("old_number") or "").strip().rstrip(".").strip() or None
            raw_old = str(row.get("old_number") or "").strip()
            if old and raw_old != old:
                warnings.append(f"Строка {index}: номер «{raw_old}» записан как «{old}» (лишняя точка)")
            quantity = _qty(row.get("quantity"))
            if quantity < 1:
                warnings.append(f"Строка {index}: количество {quantity} заменено на 1, проверьте по учёту")
                quantity = 1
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
                    "quantity": quantity,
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
                    # Какие колонки есть в файле: остальное в карточке не трогаем при повторной загрузке.
                    "present": {key for key in row if not key.startswith("_")},
                }
            )
        except ValueError as exc:
            errors.append(f"Строка {index}: {exc}")

    if errors:
        raise ImportFailed(errors[:30])

    default_mol = None
    if default_mol_id is not None:
        default_mol = db.get(User, default_mol_id)
        if default_mol is None or not default_mol.active:
            raise ImportFailed(["МОЛ по умолчанию не найден"])
    default_location = (default_location or "").strip() or None

    # Строки без инвентарного номера при повторной загрузке сопоставляем по наименованию и дате,
    # иначе каждая загрузка плодила бы дубли.
    numberless: dict[tuple, list[Asset]] = {}
    for item in db.scalars(select(Asset).where(Asset.old_number.is_(None)).order_by(Asset.created_at, Asset.id)):
        numberless.setdefault((item.name.casefold(), item.acquired_on), []).append(item)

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
        location_name = row["location"] or default_location
        if location_name:
            location = db.scalar(select(Location).where(Location.name == location_name))
            if location is None:
                location = Location(name=location_name)
                db.add(location)
                db.flush()
        asset = None
        if row["old_number"]:
            asset = db.scalar(select(Asset).where(Asset.old_number == row["old_number"]))
        else:
            pool = numberless.get((row["name"].casefold(), row["acquired_on"]))
            if pool:
                asset = pool.pop(0)
        is_new = asset is None
        if is_new:
            asset = Asset(id=_new_id(), name=row["name"], old_number=row["old_number"])
            db.add(asset)
            created += 1
        else:
            updated += 1
        present = row["present"]

        def put(field: str, value, column: str | None = None) -> None:
            # Новая карточка получает всё; существующая — только то, что есть в файле.
            if is_new or (column or field) in present:
                setattr(asset, field, value)

        asset.name = row["name"]
        put("quantity", row["quantity"])
        if row["category"] is not None or (is_new and "category" in present):
            asset.category = row["category"]
        if location is not None:
            asset.location = location
        elif "location" in present:
            asset.location = None
        if mol is None and default_mol is not None and (is_new or asset.mol_id is None):
            mol = default_mol
        if mol is not None:
            asset.mol = mol
        elif "mol" in present:
            asset.mol = None
        put("initial_cost", row["initial_cost"])
        put("book_value", row["book_value"])
        put("residual_value", row["residual_value"])
        put("acquired_on", row["acquired_on"])
        put("account_code", row["account_code"])
        put("account_kind", row["account_kind"], "off_balance")
        put("retired", row["retired"])
        put("note", row["note"])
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
