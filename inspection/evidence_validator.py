"""Combine image reinspection with conservative textual checks."""
import re
from inspection.schemas import Analysis, Review, ValidatedFinding

GENERIC = {"damage", "defect", "visible damage", "looks damaged", "unclear", "unknown", "none", "n/a"}
FUNCTIONAL = re.compile(
    r"\b(fully functional|works (?:fine|properly|perfectly)|(?:is|are) (?:working|functional)|"
    r"internal (?:failure|damage)|battery health|electrically (?:safe|sound))\b", re.I)


def validate_findings(analysis: Analysis, review: Review | None) -> list[ValidatedFinding]:
    items = {}
    if review is not None:
        for item in review.items:
            # Duplicate indices cannot be trusted.
            items[item.index] = None if item.index in items else item
    result = []
    for index, defect in enumerate(analysis.defects):
        item = items.get(index)
        evidence = defect.evidence.strip().lower().rstrip(".")
        specific = len(evidence.split()) >= 5 and evidence not in GENERIC
        claims = " ".join([defect.name, defect.description, defect.evidence, defect.location])
        if FUNCTIONAL.search(claims):
            verdict, note = "unsupported", "A photograph cannot establish functional or internal condition."
        elif not specific:
            verdict, note = "uncertain", "The evidence description is too general to validate."
        elif item is None:
            verdict, note = "uncertain", "No unique image review was returned for this finding."
        elif item.verdict == "supported" and defect.observation == "possible":
            verdict, note = "uncertain", "The original finding was marked possible. " + item.rationale
        else:
            verdict, note = item.verdict, item.rationale
        result.append(ValidatedFinding(defect=defect, verdict=verdict, review_note=note,
                                       confidence="moderate" if verdict == "supported" else "limited"))
    return result
