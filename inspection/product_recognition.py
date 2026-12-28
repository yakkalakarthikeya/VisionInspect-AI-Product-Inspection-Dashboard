from PIL import Image
from inspection.schemas import Recognition


def recognize_product(image: Image.Image, inspector) -> Recognition:
    return inspector.recognize(image)
