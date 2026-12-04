from dataclasses import dataclass


@dataclass(frozen=True)
class LineState:
    asset_name: str
    mol_id: int | None
    mol_name: str | None
    book_qty: int
    actual_qty: int | None
    condition: str | None
    qualification: str | None
    valuation_basis: str | None
    valuation_amount: str | None
    recovery: str | None


def quorum_holds(present: int, total: int) -> bool:
    """Меньше одной пятой состава отсутствует (п. 21 ФСБУ 28/2023)."""
    if total <= 0 or present < 0 or present > total:
        return False
    absent = total - present
    return absent * 5 < total


def suggest_qualification(book_qty: int, actual_qty: int | None, condition: str | None) -> str | None:
    if actual_qty is None:
        return None
    if condition == "missing" or actual_qty < book_qty:
        return "shortage"
    if actual_qty > book_qty:
        return "surplus"
    if condition == "damaged":
        return None
    return "match"


def effective_qualification(line: LineState) -> str | None:
    return line.qualification or suggest_qualification(line.book_qty, line.actual_qty, line.condition)


def close_problems(
    *,
    present: int,
    total: int,
    has_chair: bool,
    lines: list[LineState],
    receipts: set[tuple[int, str]],
    head_name: str,
    head_approved: bool,
) -> list[str]:
    problems: list[str] = []
    if total < 1:
        problems.append("В комиссии никого нет.")
    elif not has_chair:
        problems.append("Не назначен председатель комиссии.")
    if total >= 1 and not quorum_holds(present, total):
        problems.append(
            "Отсутствует одна пятая или больше членов комиссии. "
            "ФСБУ 28/2023 (п. 21) считает такие результаты недействительными."
        )

    unchecked = [line.asset_name for line in lines if line.actual_qty is None]
    if unchecked:
        problems.append(f"Нет фактической проверки у {len(unchecked)} объектов. Первый: {unchecked[0]}.")

    mols: dict[int, str] = {}
    nameless: list[str] = []
    for line in lines:
        if line.mol_id is None:
            nameless.append(line.asset_name)
        else:
            mols[line.mol_id] = line.mol_name or f"сотрудник {line.mol_id}"
    if nameless:
        problems.append(f"Не указан МОЛ у {len(nameless)} объектов. Первый: {nameless[0]}.")

    for mol_id, mol_name in mols.items():
        if (mol_id, "documents") not in receipts:
            problems.append(f"{mol_name} не подписал расписку о сдаче документов (п. 27).")
        if (mol_id, "acceptance") not in receipts:
            problems.append(f"{mol_name} не подписал расписку о проверке в его присутствии (п. 31).")

    # Сводим однотипные замечания: при сотне недостач список из сотни строк никто не прочитает.
    undecided: list[str] = []
    unvalued: list[str] = []
    unrecovered: list[str] = []
    for line in lines:
        if line.actual_qty is None:
            continue
        kind = effective_qualification(line)
        if kind is None:
            undecided.append(line.asset_name)
        elif kind == "surplus" and (not line.valuation_basis or not line.valuation_amount):
            unvalued.append(line.asset_name)
        elif kind in {"shortage", "damaged_unusable"} and not line.recovery:
            unrecovered.append(line.asset_name)
    if undecided:
        problems.append(
            f"У {len(undecided)} повреждённых объектов не указано, можно ли их использовать. Первый: «{undecided[0]}»."
        )
    if unvalued:
        problems.append(f"У {len(unvalued)} излишков нет оценки и её основания (п. 11). Первый: «{unvalued[0]}».")
    if unrecovered:
        problems.append(
            f"У {len(unrecovered)} недостач и порчи не указано, на кого отнести стоимость: на лиц или на расходы. "
            f"Первая: «{unrecovered[0]}»."
        )

    if not head_name.strip() or not head_approved:
        problems.append("Руководитель ещё не утвердил квалификацию результатов (п. 9). Укажите ФИО и дату.")

    return problems
