"""One interpretation of stored evidence for the dashboard and PDF."""
from models.product_catalog import CATALOG, overview_for

DETAILS = {
    "brand": "Brand",
    "model_name": "Model",
    "manufacturer": "Manufacturer",
    "made_in": "Manufactured in",
    "manufactured_on": "Manufacture date",
    "batch": "Batch or lot",
    "specifications": "Specifications",
}


def condition(result):
    supported = [f for f in result.findings if f.verdict == "supported"]
    possible = [f for f in result.findings if f.verdict == "uncertain"]
    graded = result.analysis.complete and result.assessment.grade != "Insufficient Evidence"
    if supported:
        status = "Damage detected"
        tone = "alert"
    elif possible:
        status = possible[0].defect.name if len(possible) == 1 else "Possible damage"
        tone = "review"
    elif graded:
        status = "No detected defects"
        tone = "clear"
    elif result.screening == "no_signal":
        status = "No obvious damage flagged"
        tone = "neutral"
    elif result.screening == "limited":
        status = "View too limited"
        tone = "neutral"
    else:
        status = "Condition unassessed"
        tone = "neutral"
    return status, tone, result.assessment.grade if graded else "Ungraded"


def report_view(result):
    rec = result.recognition
    status, tone, grade = condition(result)
    product_id = rec.product_id or next((k for k, v in CATALOG.items() if v[0].casefold() == rec.product_name.casefold()), None)
    info = result.model_config_used
    methods = []
    if info.get("yolo_ran"):
        methods.append("Trained defect detection")
    if info.get("patchcore_ran") or result.visualizations:
        methods.append("Reference comparison")
    if result.screening in ("flagged", "no_signal"):
        methods.append("Preliminary visual check")
    if not methods:
        methods.append("Visual inspection" if result.analysis.complete else "Limited inspection")
    fields = [{"key": key, "label": label, "value": getattr(rec, key),
               "source": rec.sources.get(key, "User entry" if rec.user_confirmed else "Previous record")
                        if getattr(rec, key) else None}
              for key, label in DETAILS.items()]
    advice = result.next_step
    if not advice:
        if result.quality.status == "warning":
            advice = "Take a sharper photo in even lighting, with the product filling the frame."
        elif tone in {"alert", "review"}:
            advice = "Inspect the indicated area in a close-up before making a decision."
        elif grade == "Ungraded":
            advice = "Confirm the product and recheck it with a matching inspection profile."
        else:
            advice = "Check the other sides and test the product separately."
    overview = rec.product_overview or (overview_for(product_id) if product_id else "")
    return {"status": status, "tone": tone, "grade": grade, "action": advice,
            "method": " + ".join(methods), "fields": fields, "overview": overview,
            "product_id": product_id, "explanation": result.assessment.explanation,
            "supported": sum(f.verdict == "supported" for f in result.findings),
            "possible": sum(f.verdict == "uncertain" for f in result.findings)}
