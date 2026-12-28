"""Explainable visual grading based on reviewed findings."""
from inspection.category_inspector import category_group
from inspection.schemas import Analysis, Assessment, Quality, Recognition, ValidatedFinding

DEDUCTIONS = {"minor": 6, "moderate": 18, "severe": 40, "unknown": 0}
CRITICAL_AREAS = {
    "electronics": ("screen", "hinge", "connector"),
    "footwear": ("sole", "stitch"),
    "furniture": ("leg", "joint", "frame"),
    "appliances": ("housing", "control"),
}
LIMITATIONS = [
    "Assessment covers only the visible area in this image.",
    "Function, safety, internal condition and unseen surfaces require separate checks.",
    "Model review and qualitative confidence are not calibrated measurements.",
]


def assess_condition(recognition: Recognition, analysis: Analysis, quality: Quality,
                     findings: list[ValidatedFinding]) -> Assessment:
    def insufficient(reason):
        return Assessment(grade="Insufficient Evidence", explanation=reason, limitations=LIMITATIONS)
    if quality.status == "unsuitable" or (quality.status == "warning" and
            (quality.sharpness < 15 or any("extremely dark" in n for n in quality.notes))):
        return insufficient("Image quality does not support a reliable visual grade.")
    if not analysis.complete:
        return insufficient("The model did not complete the visible inspection.")
    if recognition.category.lower() in {"unknown", "other / unknown", "unrecognized"}:
        return insufficient("The product category could not be identified reliably.")
    if any(f.verdict == "uncertain" or (f.verdict == "supported" and f.defect.severity == "unknown")
           for f in findings):
        return insufficient("One or more findings remain uncertain or have unknown severity. Request another view.")
    supported = [f for f in findings if f.verdict == "supported"]
    if findings and not supported:
        return insufficient("No proposed finding could be supported by the image review.")
    group = category_group(recognition.category, recognition.product_name)
    score = 100.0
    seen = set()
    for finding in supported:
        defect = finding.defect
        key = (defect.name.lower(), defect.location.lower())
        if key in seen:
            continue
        seen.add(key)
        area_text = (defect.name + " " + defect.location).lower()
        weight = 1.15 if any(area in area_text for area in CRITICAL_AREAS.get(group, ())) else 1
        score -= DEDUCTIONS[defect.severity] * weight
    grade = "Excellent" if score >= 95 else "Good" if score >= 80 else "Fair" if score >= 55 else "Poor"
    if quality.status == "warning" and grade == "Excellent":
        grade = "Good"
    explanation = (f"Visual score {max(0, score):.1f}/100 from {len(seen)} distinct supported finding(s). "
                   "Deductions are 6 for minor, 18 for moderate and 40 for severe findings, "
                   "with a 1.15 multiplier for configured category areas.")
    if quality.status == "warning":
        explanation += " Image quality limits the highest grade to Good."
    if not findings:
        explanation += " No significant defect was detected in the supplied view."
    return Assessment(grade=grade, explanation=explanation, limitations=LIMITATIONS)
