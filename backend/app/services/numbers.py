from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, Category


def format_number(code: str, seq: int, pad: int) -> str:
    return f"{code}-{seq:0{pad}d}"


def allocate_number(db: Session, category_id: int) -> str:
    """Выдать следующий номер категории. Пропуски занятых номеров не переиспользует молча: сдвигает счётчик."""
    category = db.scalar(select(Category).where(Category.id == category_id).with_for_update())
    if category is None or not category.active:
        raise LookupError("Категория не найдена или выключена")
    for _ in range(1000):
        number = format_number(category.code, category.next_seq, category.pad)
        category.next_seq += 1
        taken = db.scalar(select(Asset.id).where(Asset.new_number == number))
        if taken is None:
            return number
    raise RuntimeError("Не удалось подобрать свободный номер")


def bump_sequence(category: Category, number: str) -> None:
    """После импорта готового номера счётчик должен смотреть дальше него."""
    prefix = f"{category.code}-"
    if not number.startswith(prefix):
        return
    tail = number[len(prefix) :]
    if tail.isdigit():
        category.next_seq = max(category.next_seq, int(tail) + 1)
