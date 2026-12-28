import pytest
from PIL import Image
from config import Settings
from inspection.inspection_pipeline import inspect_image
from models.model_loader import ModelError
from utils.json_parser import ModelOutputError
from conftest import FakeInspector, make_defect


@pytest.mark.parametrize("product,category,defect", [
    ("Laptop", "Electronics", "Casing scratch"),
    ("Smartphone", "Electronics", "Screen crack"),
    ("Shoe", "Footwear", "Sole wear"),
    ("Kettle", "Appliance", "Housing dent"),
])
def test_distinct_visible_findings(image, product, category, defect):
    inspector = FakeInspector(product, category, [make_defect(name=defect)])
    result = inspect_image(image, inspector, Settings())
    assert result.findings[0].defect.name == defect
    assert result.findings[0].verdict == "supported"


def test_malformed_recognition_and_analysis(image):
    class BadRecognition(FakeInspector):
        def recognize(self, image):
            raise ModelOutputError("invalid JSON")
    class BadAnalysis(FakeInspector):
        def analyze(self, image, recognition, criteria):
            raise ModelOutputError("invalid JSON")
    for inspector in [BadRecognition(), BadAnalysis()]:
        result = inspect_image(image, inspector, Settings())
        assert not result.analysis.complete
        assert result.assessment.grade == "Insufficient Evidence"


def test_failed_review_is_uncertain(image):
    class FailedReview(FakeInspector):
        def review(self, image, analysis):
            raise ModelError("out of memory")
    result = inspect_image(image, FailedReview(), Settings())
    assert result.findings[0].verdict == "uncertain"
    assert result.assessment.grade == "Insufficient Evidence"


def test_tiny_image_never_calls_model():
    with pytest.raises(ValueError, match="unsuitable"):
        inspect_image(Image.new("RGB", (20, 20)), object(), Settings())
