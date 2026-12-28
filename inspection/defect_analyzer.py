from PIL import Image
from inspection.schemas import Analysis, Recognition


def analyze_defects(image: Image.Image, recognition: Recognition, criteria: list[str], inspector) -> Analysis:
    return inspector.analyze(image, recognition, criteria)
