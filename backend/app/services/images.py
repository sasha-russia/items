from io import BytesIO

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 24_000_000


def compress_image(data: bytes, *, max_edge: int, quality: int) -> tuple[bytes, int, int]:
    """Сжать снимок сразу при загрузке: JPEG без EXIF, длинная сторона не больше max_edge."""
    quality = min(80, max(70, quality))
    max_edge = min(2400, max(800, max_edge))
    with Image.open(BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source)
        image = image.convert("RGB")
        image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue(), image.width, image.height
