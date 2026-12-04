"""Количество прописью для инвентаризационной описи (п. 31 ФСБУ 28/2023)."""

_ONES = (
    "",
    "один",
    "два",
    "три",
    "четыре",
    "пять",
    "шесть",
    "семь",
    "восемь",
    "девять",
)
_ONES_F = ("", "одна", "две", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять")
_TEENS = (
    "десять",
    "одиннадцать",
    "двенадцать",
    "тринадцать",
    "четырнадцать",
    "пятнадцать",
    "шестнадцать",
    "семнадцать",
    "восемнадцать",
    "девятнадцать",
)
_TENS = (
    "",
    "",
    "двадцать",
    "тридцать",
    "сорок",
    "пятьдесят",
    "шестьдесят",
    "семьдесят",
    "восемьдесят",
    "девяносто",
)
_HUNDREDS = (
    "",
    "сто",
    "двести",
    "триста",
    "четыреста",
    "пятьсот",
    "шестьсот",
    "семьсот",
    "восемьсот",
    "девятьсот",
)


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n) % 100
    if 11 <= n <= 14:
        return many
    last = n % 10
    if last == 1:
        return one
    if 2 <= last <= 4:
        return few
    return many


def _under_1000(n: int, *, feminine: bool) -> str:
    words: list[str] = []
    if n >= 100:
        words.append(_HUNDREDS[n // 100])
        n %= 100
    if 10 <= n <= 19:
        words.append(_TEENS[n - 10])
        return " ".join(words)
    if n >= 20:
        words.append(_TENS[n // 10])
        n %= 10
    if n:
        words.append((_ONES_F if feminine else _ONES)[n])
    return " ".join(words)


def ru_cardinal(n: int, *, feminine: bool = False) -> str:
    if n == 0:
        return "ноль"
    if n < 0:
        return "минус " + ru_cardinal(-n, feminine=feminine)
    parts: list[str] = []
    millions, n = divmod(n, 1_000_000)
    thousands, rest = divmod(n, 1000)
    if millions:
        parts.append(_under_1000(millions, feminine=False))
        parts.append(plural(millions, "миллион", "миллиона", "миллионов"))
    if thousands:
        parts.append(_under_1000(thousands, feminine=True))
        parts.append(plural(thousands, "тысяча", "тысячи", "тысяч"))
    if rest or not parts:
        parts.append(_under_1000(rest, feminine=feminine))
    return " ".join(part for part in parts if part)


def ru_qty(n: int) -> str:
    return f"{ru_cardinal(n, feminine=True)} {plural(n, 'штука', 'штуки', 'штук')}"
