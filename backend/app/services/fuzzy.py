"""Подбор объектов по плохо читаемому номеру.

Старые номера чаще всего написаны от руки: маркером, краской, на ткани и металле.
Комиссия вводит то, что видит, а система предлагает несколько похожих объектов.
"""

import re
from dataclasses import dataclass

# Символы, которые на рукописных номерах путают с цифрами. Кириллица и латиница вместе.
_LOOKALIKE = {
    "O": "0", "О": "0", "D": "0", "Q": "0", "Ø": "0", "o": "0", "о": "0",
    "I": "1", "L": "1", "l": "1", "i": "1", "|": "1", "!": "1", "І": "1", "Г": "1",
    "Z": "2", "z": "2",
    "З": "3", "з": "3", "Э": "3",
    "Ч": "4", "ч": "4", "A": "4",
    "S": "5", "s": "5",
    "Б": "6", "б": "6", "G": "6",
    "T": "7", "Т": "7",
    "B": "8", "В": "8",
    "g": "9", "q": "9",
}
UNKNOWN = "?"


def normalize(text: str | None, *, strip_zeros: bool = True) -> str:
    """Цифровой «скелет» номера: похожие буквы → цифры, всё прочее убрано, ведущие нули сняты.

    «?» и «*» сохраняются: так человек помечает символ, который не может прочитать.
    """
    if not text:
        return ""
    out = []
    for char in text.strip():
        if char.isdigit():
            out.append(char)
        elif char in ("?", "*", "_"):
            out.append(UNKNOWN)
        elif char in _LOOKALIKE:
            out.append(_LOOKALIKE[char])
        elif char in " \t-–—.,/\\":
            continue
        else:
            # Скобки, суффиксы вроде «(2)» или «М077НМ» заканчивают основную часть номера.
            if out:
                break
    value = "".join(out)
    return value.lstrip("0") if strip_zeros else value


def _distance(a: str, b: str, limit: int) -> int:
    """Расстояние Левенштейна с «?» как любым символом; выше limit не считаем."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        best = i
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb or ca == UNKNOWN or cb == UNKNOWN else 1
            value = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            cur.append(value)
            best = min(best, value)
        if best > limit:
            return limit + 1
        prev = cur
    return prev[-1]


@dataclass(frozen=True)
class Candidate:
    key: str
    score: int
    reason: str


def rank(query: str, numbers: dict[str, str], limit: int = 8) -> list[Candidate]:
    """numbers: ключ объекта → его старый номер. Возвращает лучших кандидатов по убыванию."""
    q = normalize(query)
    q_raw = normalize(query, strip_zeros=False)
    digits = q.replace(UNKNOWN, "")
    if len(digits) < 3:
        return []
    pattern = re.compile("^" + re.escape(q).replace(re.escape(UNKNOWN), ".") + "$") if UNKNOWN in q else None
    found: list[Candidate] = []
    for key, number in numbers.items():
        n = normalize(number)
        if not n:
            continue
        if n == q or (pattern and pattern.match(n)):
            found.append(Candidate(key, 100, "совпадает с учётом похожих символов"))
        elif len(q_raw) >= 3 and UNKNOWN not in q_raw and normalize(number, strip_zeros=False).endswith(q_raw):
            found.append(Candidate(key, 85, "совпадают последние цифры"))
        elif len(q) >= 4 and UNKNOWN not in q and q in n:
            found.append(Candidate(key, 70, "номер содержит эти цифры"))
        else:
            allowed = 1 if len(q) <= 5 else 2
            d = _distance(q, n, allowed)
            if d <= allowed:
                found.append(Candidate(key, 65 - 10 * d, f"отличается на {d} симв."))
            elif len(q) >= 5:
                # Конец номера пишут чаще всего: сравниваем хвост той же длины.
                tail = n[-len(q):]
                d = _distance(q, tail, 1)
                if d <= 1 and len(tail) == len(q):
                    found.append(Candidate(key, 50, "похожи последние цифры"))
    found.sort(key=lambda item: (-item.score, numbers[item.key]))
    return found[:limit]
