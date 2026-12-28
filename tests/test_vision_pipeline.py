import json
from types import SimpleNamespace
import numpy as np
from PIL import Image
import pytest

from config import Settings
from inspection.profiles import load_profiles
from inspection.schemas import Recognition
from inspection.vision_pipeline import inspect_vision_image
from models.defect_models import anomaly_overlay
from models.florence_inspector import select_product


def recognition():
    return Recognition(product_name="laptop", category="Electronics", visible_components=["keyboard"],
                       uncertainty="Florence-2 caption: A laptop.")


def profile_file(tmp_path, **overrides):
    profile = dict(id="laptop", label="Laptop", match_terms=["laptop"], yolo_weights="weights/laptop.pt",
                   yolo_confidence=0.5, severity_by_label={"crack": "moderate"},
                   patchcore_checkpoint="weights/laptop.ckpt", anomaly_threshold=0.7)
    profile.update(overrides)
    (tmp_path / "inspection_profiles.json").write_text(json.dumps([profile]), encoding="utf-8")


class FakeModels:
    def detect(self, image, weights, confidence):
        return [("crack", 0.91, [100, 200, 500, 600])]

    def anomaly(self, image, checkpoint):
        return 0.4, np.full((10, 10), 0.3, dtype=np.float32)


def inspector(models=None):
    return SimpleNamespace(recognize=lambda image: recognition(), defect_models=models or FakeModels())


def test_select_product():
    name, category, parts = select_product({"labels": ["wall", "laptop", "keyboard"],
        "bboxes": [[0, 0, 100, 100], [5, 5, 90, 90], [10, 40, 80, 70]]}, "")
    assert name == "laptop" and category == "Electronics" and parts == ["keyboard"]
    assert select_product({}, "")[1] == "Other / Unknown"


def test_no_profile_does_not_claim_clean(image, tmp_path):
    result = inspect_vision_image(image, inspector(), Settings(data_dir=tmp_path))
    assert not result.analysis.complete
    assert "No matching" in result.analysis.notes[0]
    assert "Evidence" in result.assessment.grade


def test_profile_runs_both_models_and_persists_regions(image, tmp_path):
    profile_file(tmp_path)
    result = inspect_vision_image(image, inspector(), Settings(data_dir=tmp_path), "laptop")
    assert result.analysis.complete
    assert result.findings[0].defect.box.x1 == 100
    assert result.findings[0].defect.severity == "moderate"
    assert result.visualizations[0].image_data_url.startswith("data:image/jpeg;base64,")
    assert result.assessment.grade == "Good"
    from reporting.pdf_generator import generate_pdf
    assert generate_pdf("test", "2026-01-01", image, result).startswith(b"%PDF-")


def test_flagged_anomaly_prevents_grade(image, tmp_path):
    profile_file(tmp_path)
    class Flagged(FakeModels):
        def anomaly(self, image, checkpoint):
            return 0.9, np.ones((10, 10), dtype=np.float32)
    result = inspect_vision_image(image, inspector(Flagged()), Settings(data_dir=tmp_path), "laptop")
    assert not result.analysis.complete
    assert result.findings and result.visualizations
    assert "Evidence" in result.assessment.grade


def test_mismatch_and_missing_weights_are_visible(image, tmp_path):
    profile_file(tmp_path, match_terms=["shoe"])
    result = inspect_vision_image(image, inspector(), Settings(data_dir=tmp_path), "laptop")
    assert not result.analysis.complete and not result.findings
    assert "does not match" in result.analysis.notes[0]
    profile_file(tmp_path, yolo_weights=None, patchcore_checkpoint=None)
    result = inspect_vision_image(image, inspector(), Settings(data_dir=tmp_path))
    assert not result.analysis.complete
    assert "No trained YOLO" in result.analysis.notes[0]


def test_overlay_rejects_invalid_map():
    with pytest.raises(ValueError):
        anomaly_overlay(Image.new("RGB", (20, 20)), np.array([float("nan")]), 1)
