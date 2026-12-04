from urllib.parse import parse_qs, urlparse
import re

_UUID = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def extract_code(raw: str) -> str:
    """Достать номер из ввода сканера, ссылки с наклейки или голого идентификатора."""
    text = " ".join(raw.strip().split())
    if not text:
        return ""
    if "://" in text:
        parsed = urlparse(text)
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[-2] == "a":
            return parts[-1]
        query = parse_qs(parsed.query)
        if "code" in query and query["code"]:
            return query["code"][0].strip()
        if parts:
            return parts[-1]
    return text


def is_uuid(value: str) -> bool:
    return bool(_UUID.match(value))


_LEADING_DIGITS = re.compile(r"^\s*(\d+)")


def number_core(value: str | None) -> str | None:
    """Цифровое ядро инвентарного номера: «00000303 (1)» → «303», «000101340400242.» → «101340400242».

    Старые наклейки и перечень часто расходятся в ведущих нулях и хвостах вроде « (2)» или «М077НМ».
    """
    if not value:
        return None
    match = _LEADING_DIGITS.match(value)
    if not match:
        return None
    core = match.group(1).lstrip("0")
    return core or None
