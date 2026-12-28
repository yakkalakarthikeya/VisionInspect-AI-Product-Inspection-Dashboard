import re

from config import Settings
from inspection.inspection_pipeline import inspect_image
from reporting.pdf_generator import generate_pdf
from conftest import FakeInspector


def test_pdf_with_and_without_findings(image, result):
    for record in [result, inspect_image(image, FakeInspector(defects=[]), Settings())]:
        pdf = generate_pdf("test-id", "2026-01-01T00:00:00+00:00", image, record)
        assert pdf.startswith(b"%PDF-")
        assert b"%%EOF" in pdf[-100:]
        assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 2
