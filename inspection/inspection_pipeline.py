"""Orchestrate the stages while keeping model and policy decisions separate."""
from time import perf_counter
from PIL import Image
from config import Settings
from inspection.category_inspector import inspection_criteria
from inspection.condition_assessor import assess_condition
from inspection.defect_analyzer import analyze_defects
from inspection.evidence_validator import validate_findings
from inspection.product_recognition import recognize_product
from inspection.schemas import Analysis, InspectionResult, Recognition, Review, ReviewItem
from models.model_loader import ModelError
from preprocessing.image_quality import assess_quality
from utils.json_parser import ModelOutputError
from utils.logging_utils import get_logger

log = get_logger(__name__)


def inspect_image(image: Image.Image, inspector, settings: Settings, on_stage=lambda _: None) -> InspectionResult:
    start = perf_counter()
    on_stage("Checking image quality")
    quality = assess_quality(image)
    if quality.status == "unsuitable":
        raise ValueError("Image is unsuitable. Upload a larger image.")
    on_stage("Recognizing product")
    try:
        recognition = recognize_product(image, inspector)
    except ModelOutputError as exc:
        log.warning("Recognition response invalid: %s", exc)
        recognition = Recognition(product_name="Unknown", category="Other / Unknown", visible_components=[],
                                  uncertainty="Recognition response could not be validated.")
    criteria = inspection_criteria(recognition.category, recognition.product_name)
    on_stage("Analyzing visible defects")
    if recognition.category.lower() in {"unknown", "other / unknown", "unrecognized"}:
        analysis = Analysis(complete=False, defects=[], notes=["Product recognition was insufficient."])
    else:
        try:
            analysis = analyze_defects(image, recognition, criteria, inspector)
        except ModelOutputError as exc:
            log.warning("Analysis response invalid: %s", exc)
            analysis = Analysis(complete=False, defects=[], notes=["Model analysis could not be validated. " + str(exc)[:500]])
    on_stage("Reviewing visual evidence")
    review = None
    if analysis.defects:
        try:
            review = inspector.review(image, analysis)
        except (ModelError, ModelOutputError) as exc:
            log.warning("Evidence review failed: %s", exc)
        if review:
            # A supplied box is checked against its crop before accepting a supported finding.
            revised = []
            for item in review.items:
                if item.index >= len(analysis.defects):
                    continue
                defect = analysis.defects[item.index]
                if item.verdict == "supported" and defect.box:
                    b = defect.box
                    w, h = image.size
                    bounds = (round(b.x1 * w / 1000), round(b.y1 * h / 1000),
                              round(b.x2 * w / 1000), round(b.y2 * h / 1000))
                    try:
                        if bounds[2] - bounds[0] < 3 or bounds[3] - bounds[1] < 3:
                            raise ValueError("Region too small")
                        crop_review = inspector.review_crop(image, image.crop(bounds), item.index, defect)
                        matching = [r for r in crop_review.items if r.index == item.index]
                        if len(matching) != 1 or matching[0].verdict != "supported":
                            item = ReviewItem(index=item.index, verdict="uncertain",
                                              rationale="The proposed crop did not confirm the finding.")
                    except (ValueError, ModelError, ModelOutputError) as exc:
                        log.warning("Crop review failed: %s", exc)
                        item = ReviewItem(index=item.index, verdict="uncertain",
                                          rationale="The proposed crop could not be reviewed.")
                revised.append(item)
            review = Review(items=revised)
    findings = validate_findings(analysis, review)
    on_stage("Assessing visual condition")
    assessment = assess_condition(recognition, analysis, quality, findings)
    return InspectionResult(recognition=recognition, analysis=analysis, findings=findings, quality=quality,
        criteria=criteria, assessment=assessment, elapsed_seconds=round(perf_counter() - start, 3),
        model_config_used={"checkpoint": settings.checkpoint, "device": settings.device,
                           "quantize_4bit": settings.quantize, "max_pixels": settings.max_pixels,
                           "max_new_tokens": settings.max_new_tokens,
                           "gpu_memory_gib": settings.gpu_memory_gib,
                           "local_files_only": settings.local_files_only,
                           "loaded_status": getattr(inspector, "status", "test or custom inspector")})
