from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import qrcode
from PIL import Image, ImageDraw, ImageFont

from app.config import settings

# 48 мм при 203 dpi — типичная ширина дешёвого NIIMBOT (B21 и аналоги), 30 мм высота.
LABEL_WIDTH = 384
LABEL_HEIGHT = 240

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)


def _font(size: int, *, bold: bool = False) -> ImageFont.ImageFont:
    paths = list(_FONT_CANDIDATES)
    if bold:
        paths.insert(0, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    for path in paths:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= width:
            current = trial
        else:
            lines.append(current)
            current = word
            if len(lines) == 2:
                break
    if len(lines) < 3:
        lines.append(current)
    if len(lines) > 3:
        lines = lines[:3]
    return lines[:3]


def stamp(asset) -> datetime:
    """Первая печать ставит объект на учёт под новым номером; дата фиксируется один раз."""
    if asset.labeled_at is None:
        asset.labeled_at = datetime.now(timezone.utc)
    return asset.labeled_at


def local_time(moment: datetime) -> str:
    return moment.astimezone(ZoneInfo(settings.timezone)).strftime("%d.%m.%Y %H:%M")


def render_label(
    *,
    asset_id: str,
    new_number: str,
    name: str,
    old_number: str | None,
    labeled_at: datetime | None = None,
) -> bytes:
    url = f"{settings.public_base_url.rstrip('/')}/a/{asset_id}"
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=1, box_size=6)
    code.add_data(url)
    code.make(fit=True)
    qr_image = code.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_image = qr_image.resize((188, 188), Image.Resampling.NEAREST)

    canvas = Image.new("RGB", (LABEL_WIDTH, LABEL_HEIGHT), "white")
    canvas.paste(qr_image, (12, 26))
    draw = ImageDraw.Draw(canvas)
    number_font = _font(26, bold=True)
    name_font = _font(15)
    old_font = _font(13)
    text_x = 214
    text_width = LABEL_WIDTH - text_x - 10
    draw.text((text_x, 28), new_number, fill="black", font=number_font)
    y = 68
    for line in _wrap(draw, name, name_font, text_width):
        draw.text((text_x, y), line, fill="black", font=name_font)
        y += 20
    if old_number:
        draw.text((text_x, 184), f"было {old_number}"[:28], fill="black", font=old_font)
    if labeled_at is not None:
        draw.text((text_x, 204), f"учёт {local_time(labeled_at)}", fill="black", font=old_font)

    buffer = BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()
