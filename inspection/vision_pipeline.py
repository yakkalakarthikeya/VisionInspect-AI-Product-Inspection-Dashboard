"""Local label reading, preliminary damage screening and trained defect checks."""
from time import perf_counter
from inspection.condition_assessor import assess_condition
from inspection.product_label import enrich
from inspection.category_inspector import inspection_criteria
from inspection.profiles import load_profiles, resolve_weight
from inspection.schemas import (Analysis, Box, Defect, InspectionResult,
                                ValidatedFinding, Visualization)
from preprocessing.image_quality import assess_quality
from models.defect_models import anomaly_overlay
from models.damage_screen import region
from utils.logging_utils import get_logger

log = get_logger(__name__)


def inspect_vision_image(image, inspector, settings, profile_id=None, on_stage=lambda _: None,
                         recognition_override=None, label_image=None):
    started = perf_counter()
    on_stage("Checking image quality")
    quality = assess_quality(image)
    if quality.status == "unsuitable":
        raise ValueError("Image is unsuitable. Upload a larger image.")
    on_stage("Identifying product")
    recognition = recognition_override or inspector.recognize(image)
    if label_image is not None or recognition.label_status == "not_scanned":
        on_stage("Reading product markings")
        recognition = enrich(recognition, image, label_image)
    profiles = load_profiles(settings.data_dir)
    notes, findings, visualizations = [], [], []
    profile = None
    if profile_id:
        if profile_id not in profiles:
            raise ValueError("The selected inspection profile does not exist.")
        profile = profiles[profile_id]
        if not profile.matches(recognition):
            notes.append("The identified product does not match the selected profile. Select a matching profile.")
            profile = None
    else:
        matches = [p for p in profiles.values() if p.matches(recognition)]
        if len(matches) == 1:
            profile = matches[0]
        elif len(matches) > 1:
            notes.append("Several profiles match. Select the correct product profile.")
    complete = False
    anomaly_flagged = False
    detector_ran = False
    defects = []
    engines = inspector.defect_models
    if profile is not None and recognition.needs_confirmation and not recognition.user_confirmed:
        notes.append("Confirm the suggested product before running its defect inspection profile.")
        profile = None
    if profile is None:
        if not notes:
            notes.append("No matching trained profile is installed. A product-specific grade is unavailable.")
    else:
        if profile.yolo_weights:
            on_stage("Checking known defects with YOLO")
            try:
                weights = resolve_weight(settings.data_dir, profile.yolo_weights)
                detections = engines.detect(image, weights, profile.yolo_confidence)
                for label, score, coords in detections:
                    x1, y1, x2, y2 = coords
                    box = Box(x1=x1, y1=y1, x2=x2, y2=y2)
                    location = region(box).capitalize() + " of photo"
                    defect = Defect(name=label[:120], description=("YOLO detected " + label + " in the highlighted region.")[:700],
                        location=location, severity=profile.severity_by_label.get(label, "unknown"),
                        evidence=("The trained detector predicted " + label + " in the highlighted region.")[:700],
                        observation="observed", uncertainty="Verify the highlighted area in a close-up.", box=box)
                    defects.append(defect)
                    findings.append(ValidatedFinding(defect=defect, verdict="supported", confidence="limited",
                        review_note=f"YOLO detector score {score:.2f}. Check the outlined region."))
                complete = True
                detector_ran = True
                notes.append("YOLO checked the defect classes in the selected trained model.")
            except Exception as exc:
                log.exception("YOLO inspection failed")
                notes.append("YOLO could not run. Check the configured weights and dependencies. " + str(exc)[:180])
        else:
            notes.append("No trained YOLO defect weights are configured for this profile.")
        if profile.patchcore_checkpoint:
            on_stage("Checking anomalies with PatchCore")
            try:
                if profile.anomaly_threshold is None:
                    raise ValueError("Set a calibrated anomaly_threshold in the profile.")
                checkpoint = resolve_weight(settings.data_dir, profile.patchcore_checkpoint)
                score, heat = engines.anomaly(image, checkpoint)
                flagged = score >= profile.anomaly_threshold
                visualizations.append(Visualization(kind="anomaly", image_data_url=anomaly_overlay(image, heat, profile.anomaly_threshold),
                    caption=f"PatchCore raw score {score:.3f}, threshold {profile.anomaly_threshold:.3f}. Red indicates higher scores in the evaluated area. The model may crop image edges."))
                notes.append("PatchCore flagged a possible anomaly for review." if flagged
                             else "PatchCore score was below the configured threshold.")
                if flagged:
                    anomaly_flagged = True
                    complete = False
            except Exception as exc:
                log.exception("PatchCore inspection failed")
                notes.append("PatchCore could not run. Check its checkpoint and threshold. " + str(exc)[:180])
                complete = False
        else:
            notes.append("PatchCore was not configured for this profile.")
    screening, action = "not_run", ""
    if anomaly_flagged and len(findings) < 20:
        defect = Defect(name="Unusual appearance", location="Anomaly map", severity="unknown",
            description="The view differs from normal reference images for this profile.",
            evidence="The PatchCore score reached the configured review threshold.", observation="possible",
            uncertainty="Lighting and framing changes can also cause a difference.")
        defects.append(defect)
        action = "Compare the marked area with an intact unit in the same position and lighting."
        findings.append(ValidatedFinding(defect=defect, verdict="uncertain", confidence="limited", review_note=action))
    # When a trained detector returns no boxes, a conflicting preliminary
    # finding must still go to review rather than receiving a clean grade.
    if not findings and hasattr(inspector, "screen_damage"):
        on_stage("Checking for visible damage")
        if quality.sharpness < 15 or any("extremely dark" in n for n in quality.notes):
            screening, action = "limited", "Retake the photo in even light with the product in focus."
        else:
            try:
                screening, candidates, action = inspector.screen_damage(image, recognition)
                if candidates:
                    defects.extend(candidate.defect for candidate in candidates)
                    findings.extend(candidates)
                    complete = False
            except Exception:
                log.exception("Preliminary damage screening failed")
                screening, action = "unavailable", "Check the local CLIP model files and try again."
    if complete and screening == "unavailable":
        notes.append("The additional preliminary check was unavailable. The grade covers trained classes only.")
        action = ""
    analysis = Analysis(complete=complete, defects=defects, notes=notes)
    assessment = assess_condition(recognition, analysis, quality, findings)
    if not complete:
        explanation = {
            "no_signal": "The preliminary check found no clear damage pattern in this view. Small or hidden defects may be missed.",
            "limited": "This image or product type does not support a reliable damage check.",
            "unavailable": "The preliminary check could not run. The product remains ungraded.",
        }.get(screening, notes[0] if profile is None else "The checks were incomplete. Review the inspection notes.")
        if findings:
            explanation = findings[0].defect.description
        assessment = assessment.model_copy(update={"explanation": explanation})
    return InspectionResult(recognition=recognition, analysis=analysis, findings=findings, quality=quality,
        criteria=inspection_criteria(recognition.category, recognition.product_name), assessment=assessment,
        visualizations=visualizations, elapsed_seconds=round(perf_counter() - started, 3),
        screening=screening, next_step=action,
        model_config_used={"engine": settings.vision_backend, "yolo_ran": detector_ran,
                           "patchcore_ran": bool(visualizations), "profile": profile.id if profile else None})
