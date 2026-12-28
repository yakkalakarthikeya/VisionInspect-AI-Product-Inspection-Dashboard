"""Local label reading. Never infer a production site from a company or address."""
from functools import lru_cache
import logging
import re
from threading import Lock

from inspection.schemas import ProductDetails

log = logging.getLogger(__name__)
_lock = Lock()
BRANDS = ("Apple", "Samsung", "Lenovo", "HP", "Dell", "ASUS", "Acer", "Sony", "Microsoft",
          "Vivo", "OPPO", "Xiaomi", "Realme", "Anker", "OnePlus", "Noise", "Logitech", "Philips",
          "Bose", "Canon", "Nikon", "Huawei", "Nokia", "Motorola", "Mansion House", "Adidas", "Nike")
FIELDS = {
    "brand": r"brand(?: name)?",
    "manufacturer": r"manufacturer|(?:manufactured|made|mfd\.?)\s*by",
    "made_in": r"made\s*in|manufactured\s*in|country\s*of\s*(?:origin|manufacture)",
    "model_name": r"model(?:\s*(?:no\.?|number|#|name))?",
    "manufactured_on": r"manufactured\s*(?:on|date)|date of manufacture|mfg\.?\s*date|mfd\.?",
    "batch": r"(?:lot|batch)(?:\s*(?:no\.?|number|#))?",
}
RATING = re.compile(r"^(?:(?:input|output|capacity|rating|power|volume|material)\s*[:\-]?\s*(?:.{1,65})|"
                    r"\d+(?:\.\d+)?\s*(?:W|mAh|Wh|GB|TB|ml|kg|g|L))$", re.I)


@lru_cache(maxsize=1)
def _countries():
    import pycountry
    names = {c.name.casefold(): c.name for c in pycountry.countries}
    names.update({"usa": "United States", "u.s.a.": "United States", "uk": "United Kingdom",
                  "prc": "China", "p.r.c.": "China", "south korea": "South Korea",
                  "vietnam": "Vietnam", "taiwan": "Taiwan"})
    return names


def parse_lines(lines):
    """Accept explicit, unambiguous label lines, leaving conflicting readings blank."""
    candidates = {}
    ratings = []
    for raw, score in lines:
        line = " ".join(raw.split()).strip("| ")
        if len(line) > 160 or score < .65:
            continue
        for brand in BRANDS:
            if line.casefold() == brand.casefold() and (score >= .85 or len(brand) >= 5):
                candidates.setdefault("brand", set()).add(brand)
        if score >= .75 and re.fullmatch(r"\d{1,4}(?:\.\d+)?\s*(?:W|mAh|Wh|GB|TB|ml|kg)", line, re.I):
            ratings.append(line)
            continue
        if score < .83:
            continue
        for key, prefix in FIELDS.items():
            match = re.fullmatch(rf"(?:{prefix})(?:\s*[:#\-]\s*|\s+)(.{{1,120}})", line, re.I)
            if not match:
                continue
            value = match[1].strip()
            if key == "made_in":
                value = _countries().get(value.casefold())
            elif key == "manufactured_on" and not re.fullmatch(r"(?=.*\d)[A-Za-z0-9./ -]{4,24}", value):
                value = None
            elif key in {"batch", "model_name"} and not re.fullmatch(r"[\w./ -]{2,60}", value):
                value = None
            if value:
                candidates.setdefault(key, set()).add(value)
            break
        else:
            if RATING.fullmatch(line) and (re.search(r"\d", line) or line.lower().startswith("material")):
                ratings.append(line)
    result = {k: next(iter(values)) for k, values in candidates.items() if len(values) == 1}
    if ratings:
        result["specifications"] = " · ".join(dict.fromkeys(ratings))[:320]
    return ProductDetails(**result).model_dump(exclude_none=True)


@lru_cache(maxsize=1)
def _reader():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(det_limit_type="max", det_max_candidates=90, intra_op_num_threads=2, inter_op_num_threads=1)


def label_lines(rows):
    """Join a standalone field heading to its adjacent value on the same row."""
    rows = rows or []
    for box, text, score in rows:
        heading = text.strip().rstrip(":#- ").strip()
        if not any(re.fullmatch(prefix, heading, re.I) for prefix in FIELDS.values()):
            yield text, float(score)
            continue
        height = max(1, box[2][1] - box[0][1])
        center = (box[0][1] + box[2][1]) / 2
        adjacent = [(other[0][0] - box[2][0], value, confidence)
                    for other, value, confidence in rows
                    if 0 <= other[0][0] - box[2][0] <= height * 5
                    and abs((other[0][1] + other[2][1]) / 2 - center) < height * .45]
        if adjacent:
            _, value, confidence = min(adjacent, key=lambda item: item[0])
            yield f"{heading}: {value}", min(float(score), float(confidence))


def scan(image, closeup=False):
    """Bound CPU and memory. A second photograph can be reserved for small print."""
    maximum = 1152 if closeup else 736
    scale = min(3, maximum / max(image.size))
    if min(image.size) * scale < 32:
        return {}
    sample = image.resize(tuple(round(d * scale) for d in image.size))
    with _lock:
        rows, _ = _reader()(sample)
        lines = list(label_lines(rows))
        # A vertical wordmark or rating often reads better horizontally.
        if any(abs(b[2][1] - b[0][1]) > 1.8 * abs(b[2][0] - b[0][0]) for b, _, _ in (rows or [])):
            rotated, _ = _reader()(sample.rotate(90, expand=True))
            lines.extend(label_lines(rotated))
    return parse_lines(lines)


def enrich(recognition, image, label_image=None):
    """Explicit user input takes priority. A separate label takes priority over the scene."""
    try:
        values = scan(label_image if label_image is not None else image, label_image is not None)
    except Exception:
        log.exception("Product label reading unavailable")
        return recognition.model_copy(update={"label_status": "unavailable"})
    source = "Label photo" if label_image is not None else "Product photo"
    sources = dict(recognition.sources)
    updates = {}
    for key, value in values.items():
        if not getattr(recognition, key) or (source == "Label photo" and sources.get(key) in {"Product photo", "Label photo"}):
            sources[key] = source
            updates[key] = value
    return recognition.model_copy(update={**updates, "sources": sources,
                                          "label_status": "read" if values else "unreadable"})
