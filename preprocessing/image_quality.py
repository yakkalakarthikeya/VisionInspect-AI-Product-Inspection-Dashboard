"""Lightweight quality signals for the visible image."""
import cv2
import numpy as np
from PIL import Image
from inspection.schemas import Quality


def assess_quality(image: Image.Image) -> Quality:
    width, height = image.size
    notes = []
    if min(width, height) < 64 or width * height < 4096:
        return Quality(width=width, height=height, sharpness=0, status="unsuitable",
                       notes=["Image is too small to inspect. Upload a larger image."])
    gray = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
    # Limit computation while preserving aspect ratio.
    if max(width, height) > 1600:
        scale = 1600 / max(width, height)
        gray = cv2.resize(gray, (max(1, round(width * scale)), max(1, round(height * scale))),
                          interpolation=cv2.INTER_AREA)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if min(width, height) < 256:
        notes.append("Low resolution may hide small defects.")
    if sharpness < 55:
        notes.append("Low sharpness may obscure details. Try a clearer image.")
    if float(np.mean((gray < 12) | (gray > 243))) > 0.95:
        notes.append("Most pixels are extremely dark or bright.")
    return Quality(width=width, height=height, sharpness=round(sharpness, 2),
                   status="warning" if notes else "usable", notes=notes)
