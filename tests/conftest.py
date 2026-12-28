import pytest
from PIL import Image
import numpy as np
from config import Settings
from inspection.schemas import Analysis, Defect, Recognition, Review, ReviewItem
from inspection.inspection_pipeline import inspect_image


@pytest.fixture
def image():
    rng = np.random.default_rng(17)
    return Image.fromarray(rng.integers(0, 256, (480, 640, 3), dtype=np.uint8))


def make_defect(**changes):
    fields = dict(name="Surface scratch", description="A thin linear mark on the casing.",
                  location="Outer casing", severity="minor", evidence="A thin pale line crosses the dark casing.",
                  observation="observed", uncertainty="Depth cannot be determined.")
    return Defect(**(fields | changes))


class FakeInspector:
    """Deterministic test double. Never used by the application."""
    def __init__(self, product="Laptop", category="Electronics", defects=None, complete=True):
        self.product, self.category = product, category
        self.defects = defects if defects is not None else [make_defect()]
        self.complete = complete
        self.crops = 0

    def recognize(self, image):
        return Recognition(product_name=self.product, category=self.category,
                           visible_components=["Outer surface"], uncertainty="Only one view.")

    def analyze(self, image, recognition, criteria):
        return Analysis(complete=self.complete, defects=self.defects, notes=[])

    def review(self, image, analysis):
        return Review(items=[ReviewItem(index=i, verdict="supported", rationale="A visible line on the surface.")
                             for i in range(len(analysis.defects))])

    def review_crop(self, image, crop, index, defect):
        self.crops += 1
        return Review(items=[ReviewItem(index=index, verdict="supported", rationale="The crop shows a line.")])


@pytest.fixture
def result(image):
    return inspect_image(image, FakeInspector(), Settings())
