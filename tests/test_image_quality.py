from io import BytesIO
import pytest
from PIL import Image
from preprocessing.image_quality import assess_quality
from preprocessing.image_utils import decode_image


def test_decode_and_quality(image):
    data = BytesIO()
    image.save(data, format="WEBP")
    decoded = decode_image(data.getvalue(), 20_000_000)
    assert decoded.size == image.size
    assert assess_quality(image).status == "usable"


def test_small_and_blurry():
    assert assess_quality(Image.new("RGB", (32, 32))).status == "unsuitable"
    assert assess_quality(Image.new("RGB", (500, 500), "gray")).status == "warning"


def test_invalid_upload(image):
    with pytest.raises(ValueError):
        decode_image(b"not an image", 100)
    with pytest.raises(ValueError):
        decode_image(b"too big", 2)
    data = BytesIO()
    image.save(data, format="GIF")
    with pytest.raises(ValueError):
        decode_image(data.getvalue(), 20_000_000)
