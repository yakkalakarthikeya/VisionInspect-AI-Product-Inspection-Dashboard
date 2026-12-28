"""Inspection using explicit, product-specific defect models."""
from time import perf_counter
from inspection.condition_assessor import assess_condition, LIMITATIONS
from inspection.category_inspector import inspection_criteria
from inspection.profiles import load_profiles, resolve_weight
from inspection.schemas import (Analysis, Assessment, Box, Defect, InspectionResult,
                                ValidatedFinding, Visualization)
from preprocessing.image_quality import assess_quality
from models.defect_models import DefectModels, anomaly_overlay
from utils.logging_utils import get_logger

log = get_logger(__name__)


def inspect_vision_image(image, inspector, settings, profile_id=None, on_stage=lambda _: None):
    started = perf_counter()
    on_stage("Checking image quality")
    quality = assess_quality(image)
    if quality.status == "unsuitable":
        raise ValueError("Image is unsuitable. Upload a larger image.")
    on_stage("Recognizing product with Florence-2")
    recognition = inspector.recognize(image)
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
    defects = []
    engines = inspector.defect_models
    if profile is None:
        if not notes:
            notes.append("No matching defect profile is configured. Configure a product profile to inspect damage.")
    else:
        if profile.yolo_weights:
            on_stage("Checking known defects with YOLO")
            try:
                weights = resolve_weight(settings.data_dir, profile.yolo_weights)
                detections = engines.detect(image, weights, profile.yolo_confidence)
                for label, score, coords in detections:
                    x1, y1, x2, y2 = coords
                    box = Box(x1=x1, y1=y1, x2=x2, y2=y2)
                    location = "Highlighted image region"
                    defect = Defect(name=label[:120], description=("YOLO detected " + label + " in the highlighted region.")[:700],
                        location=location, severity=profile.severity_by_label.get(label, "unknown"),
                        evidence=("The trained detector predicted " + label + " in the highlighted region.")[:700],
                        observation="observed", uncertainty="Model prediction; verify the highlighted area.", box=box)
                    defects.append(defect)
                    findings.append(ValidatedFinding(defect=defect, verdict="supported", confidence="limited",
                        review_note=f"YOLO confidence {score:.2f}; detector prediction, not independent verification."))
                complete = True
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
                    complete = False
            except Exception as exc:
                log.exception("PatchCore inspection failed")
                notes.append("PatchCore could not run. Check its checkpoint and threshold. " + str(exc)[:180])
                complete = False
        else:
            notes.append("PatchCore was not configured for this profile.")
    analysis = Analysis(complete=complete, defects=defects, notes=notes)
    assessment = assess_condition(recognition, analysis, quality, findings)
    if not complete and quality.status != "unsuitable":
        assessment = assessment.model_copy(update={
            "explanation": notes[0] if profile is None else
                "A reliable grade is unavailable. Review the inspection notes and any highlighted regions."
        })
    return InspectionResult(recognition=recognition, analysis=analysis, findings=findings, quality=quality,
        criteria=inspection_criteria(recognition.category, recognition.product_name), assessment=assessment,
        visualizations=visualizations, elapsed_seconds=round(perf_counter() - started, 3),
        model_config_used={"engine": "Florence-2 + configured defect models", "profile": profile.id if profile else None,
                           "checkpoint": settings.florence_checkpoint})
