"""Conservative zero-shot checks. Similarity scores cannot certify condition."""
from dataclasses import dataclass
import cv2
import numpy as np
from inspection.schemas import Box, Defect, ValidatedFinding


@dataclass(frozen=True)
class Check:
    name: str
    location: str
    subject: str
    intact: str
    damaged: str
    advice: str


DISPLAY = Check("Screen damage", "Display", "electronic display",
    "a clean intact screen showing a clear image",
    "a broken LCD screen with cracks, dark patches and colored lines",
    "Check the screen from another angle and compare it with the display switched off.")
GLASS = Check("Cracked glass", "Glass surface", "phone or tablet",
    "a smooth intact glass screen", "shattered glass with spiderweb cracks",
    "Take a close-up with the screen off to separate surface cracks from reflections.")
CABLE = Check("Damaged insulation", "Cable and connector", "charging cable",
    "smooth intact outer insulation", "a torn frayed jacket and exposed wires",
    "Inspect both ends and the strain relief on the disconnected cable.")
PLUG = Check("Damaged plug or casing", "Adapter body and pins", "wall charger",
    "an intact housing and straight metal pins", "a cracked or burnt housing and damaged plug pins",
    "Inspect the unplugged unit from both sides, including the pins and connector.")
TEAR = Check("Torn material", "Fabric and seams", "fabric product",
    "smooth intact fabric and stitching", "torn fabric with holes and ripped seams",
    "Check the fabric and stitching from both sides.")
BODY = Check("Surface damage", "Outer surface", "product",
    "a smooth undamaged outer surface", "a broken dented or badly cracked outer surface",
    "Inspect the outer surface under even lighting from another angle.")
ALL_CHECKS = (DISPLAY, GLASS, CABLE, PLUG, TEAR, BODY)


def checks_for(key):
    if key in {"laptop", "monitor", "television"}:
        return [DISPLAY]
    if key in {"phone", "tablet", "smartwatch"}:
        return [DISPLAY, GLASS]
    if key == "usb_cable":
        return [CABLE]
    if key in {"power_adapter", "extension_socket"}:
        return [PLUG]
    if key in {"shoe", "boot", "sandal", "backpack", "bag", "sofa"}:
        return [TEAR]
    return [] if not key or key == "other" else [BODY]


def prompts():
    return [[f"a photo of a {c.subject} with {state}.",
             f"a close-up of a {c.subject} with {state}."]
            for c in ALL_CHECKS for state in (c.intact, c.damaged)]


def radial_damage(image):
    """Find several thin edges radiating from one impact point, ignoring straight grids."""
    w, h = image.size
    scale = min(1, 800 / max(w, h))
    if min(w, h) * scale < 120:
        return None
    gray = cv2.cvtColor(np.asarray(image.resize((round(w * scale), round(h * scale)))), cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    span = min(w, h)
    lines = cv2.createLineSegmentDetector().detect(gray)[0]
    if lines is None:
        return None
    lines = lines.reshape(-1, 4)
    delta = lines[:, 2:] - lines[:, :2]
    length = np.linalg.norm(delta, axis=1)
    # Exclude regular horizontal and vertical features such as keyboard rows.
    keep = (length > span * .025) & (np.min(abs(delta), axis=1) > length * .14)
    lines, length, delta = lines[keep], length[keep], delta[keep]
    if len(lines) < 6:
        return None
    direction = delta / length[:, None]
    angles = (np.arctan2(direction[:, 1], direction[:, 0]) % np.pi)
    best, center = 0, None
    # Vote near segment ends. Distinct directions count once even for double edges.
    for point in np.vstack([lines[:, :2], lines[:, 2:]])[:600]:
        dx, dy = (point - lines[:, :2]).T
        near = np.minimum(np.hypot(dx, dy), np.linalg.norm(point - lines[:, 2:], axis=1)) < .083 * span
        aligned = abs(dx * direction[:, 1] - dy * direction[:, 0]) < max(2., span * .012)
        count = len(np.unique((angles[near & aligned] * 12 / np.pi).astype(int)))
        if count > best:
            best, center = count, point
    if best < 6:
        return None
    x, y = center
    radius = span * .15
    return Box(x1=max(0, round(1000 * (x-radius)/w)), x2=min(1000, round(1000 * (x+radius)/w)),
               y1=max(0, round(1000 * (y-radius)/h)), y2=min(1000, round(1000 * (y+radius)/h)))


def region(box):
    x, y = (box.x1 + box.x2) / 2, (box.y1 + box.y2) / 2
    return ("upper" if y < 360 else "lower" if y > 640 else "middle") + " " + (
        "left" if x < 360 else "right" if x > 640 else "center")


def screen(image, recognition, encode, features):
    """Use paired prompts on two views. Never infer a clean grade from a negative."""
    from PIL import ImageOps
    key = recognition.product_id
    checks = checks_for(key)
    if not checks:
        return "limited", None, "Confirm the type of product before checking for damage."
    width, height = image.size
    views = [image, image.crop((0, 0, width, round(.65 * height))) if key == "laptop"
             else ImageOps.mirror(image)]
    scores = (np.stack([encode(view) for view in views]) @ features.T).reshape(2, -1, 2)
    if not np.isfinite(scores).all():
        raise ValueError("Invalid image similarity values")
    # These conservative margins are screening heuristics, not probabilities.
    for check in checks:
        pair = scores[:, ALL_CHECKS.index(check)]
        margin = pair[:, 1] - pair[:, 0]
        box = None
        if check in (DISPLAY, GLASS) and max(pair[:, 1]) >= .23 and max(margin) >= 0:
            box = radial_damage(image)
            if box and key == "laptop" and (box.y1 + box.y2) / 2 > 650:
                box = None
        if box is None and (min(margin) < .015 or min(pair[:, 1]) < .24):
            continue
        location = check.location + (" · " + region(box) if box else " · location unconfirmed")
        if box:
            evidence = "Several thin lines radiate from one point on the display, a pattern consistent with an impact crack."
            name = "Possible screen fracture"
        else:
            evidence = f"Two passes over this photograph favored a description of {check.damaged}. Confirm in a close-up."
            name = "Possible " + check.name.lower()
        defect = Defect(name=name, severity="unknown", location=location, observation="possible",
            description=evidence, evidence=evidence, box=box,
            uncertainty="Reflections, graphics and background details can resemble damage.")
        finding = ValidatedFinding(defect=defect, verdict="uncertain", confidence="limited",
            review_note=check.advice)
        return "flagged", finding, check.advice
    return "no_signal", None, checks[0].advice
