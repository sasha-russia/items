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
