import pytest
from config import Settings
from inspection.inspection_pipeline import inspect_image
from inspection.evidence_validator import validate_findings
from inspection.schemas import Analysis, Review, ReviewItem
from conftest import FakeInspector, make_defect


@pytest.mark.parametrize("product,category,expected", [
    ("Laptop", "Electronics", "Good"), ("Smartphone", "Electronics", "Good"),
    ("Shoe", "Footwear", "Good"), ("Kettle", "Appliance", "Good"),
    ("Chair", "Furniture", "Good"), ("Vase", "Decor", "Good")])
def test_category_pipeline(image, product, category, expected):
    result = inspect_image(image, FakeInspector(product, category), Settings())
    assert result.assessment.grade == expected
    assert result.findings[0].verdict == "supported"
    assert result.criteria


def test_no_defect_and_incomplete(image):
    clean = inspect_image(image, FakeInspector(defects=[]), Settings())
    assert clean.assessment.grade == "Excellent"
    incomplete = inspect_image(image, FakeInspector(defects=[], complete=False), Settings())
    assert incomplete.assessment.grade == "Insufficient Evidence"
    unknown = inspect_image(image, FakeInspector("Unknown", "Other / Unknown"), Settings())
    assert unknown.assessment.grade == "Insufficient Evidence"


def test_uncertain_and_functional_claim(image):
    uncertain = inspect_image(image, FakeInspector(defects=[make_defect(observation="possible")]), Settings())
    assert uncertain.assessment.grade == "Insufficient Evidence"
    claim = make_defect(description="The product is working properly.")
    result = inspect_image(image, FakeInspector(defects=[claim]), Settings())
    assert result.findings[0].verdict == "unsupported"
    assert result.assessment.grade == "Insufficient Evidence"


def test_duplicate_review_and_crop(image):
    analysis = Analysis(complete=True, defects=[make_defect()], notes=[])
    item = ReviewItem(index=0, verdict="supported", rationale="A thin mark is visible.")
    assert validate_findings(analysis, Review(items=[item, item]))[0].verdict == "uncertain"
    inspector = FakeInspector(defects=[make_defect(box={"x1": 100, "y1": 100, "x2": 400, "y2": 400})])
    result = inspect_image(image, inspector, Settings())
    assert inspector.crops == 1
    assert result.findings[0].verdict == "supported"


def test_severity_and_critical_area(image):
    result = inspect_image(image, FakeInspector(defects=[make_defect(severity="severe", location="Screen")]), Settings())
    assert result.assessment.grade == "Poor"
    assert "1.15" in result.assessment.explanation
