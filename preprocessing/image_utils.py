"""Decode untrusted uploads into a bounded, orientation-correct RGB image."""
from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PIXELS = 40_000_000
FORMATS = {"JPEG", "PNG", "WEBP"}


def decode_image(data: bytes, max_bytes: int) -> Image.Image:
    if not data or len(data) > max_bytes:
        raise ValueError("Image is empty or exceeds the upload size limit.")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in FORMATS:
                raise ValueError("Only JPEG, PNG and WEBP images are supported.")
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("Image exceeds the 40 megapixel limit.")
            image.verify()
        with Image.open(BytesIO(data)) as image:
            return ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("The file could not be decoded as a valid image.") from exc
