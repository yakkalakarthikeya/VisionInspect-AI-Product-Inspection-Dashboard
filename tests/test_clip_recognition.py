from types import SimpleNamespace

import numpy as np
import pytest

from config import Settings
from inspection.schemas import Recognition, ProductCandidate
from inspection.vision_pipeline import inspect_vision_image
from models.clip_inspector import confirmed_recognition, image_tensor, normalize
from models.product_catalog import CATALOG


def test_preprocessing_and_catalog(image):
    tensor = image_tensor(image)
    assert tensor.shape == (1, 3, 224, 224)
    assert tensor.dtype == np.float32
    assert np.isfinite(tensor).all()
    assert len(CATALOG) > 40
    assert confirmed_recognition("power_adapter").user_confirmed
    with pytest.raises(ValueError):
        confirmed_recognition("not-a-product")
    assert np.allclose(np.linalg.norm(normalize(np.array([[3., 4.]])), axis=-1), 1)


def test_suggestions_require_confirmation_before_profile_use(image, tmp_path):
    import json
    (tmp_path / "inspection_profiles.json").write_text(json.dumps([
        {"id": "adapter", "label": "Adapter", "match_terms": ["power adapter"]}
    ]), encoding="utf-8")
    suggestion = Recognition(product_name=CATALOG["power_adapter"][0], category="Electronics",
        visible_components=[], uncertainty="Catalog match", needs_confirmation=True,
        candidates=[ProductCandidate(id="power_adapter", label=CATALOG["power_adapter"][0], similarity=.29)])
    inspector = SimpleNamespace(recognize=lambda _: suggestion, defect_models=object())
    settings = Settings(data_dir=tmp_path)
    result = inspect_vision_image(image, inspector, settings)
    assert "Confirm the suggested product" in result.analysis.notes[0]
    assert not result.analysis.complete
    confirmed = inspect_vision_image(image, inspector, settings,
        recognition_override=confirmed_recognition("power_adapter"))
    assert confirmed.recognition.user_confirmed
    assert "Plug pins and alignment" in confirmed.criteria
    assert "No trained YOLO" in confirmed.analysis.notes[0]


def test_confirmed_product_can_reinspect_without_loading_recognizer(image, tmp_path):
    from io import BytesIO
    from fastapi.testclient import TestClient
    from app import create_app
    from models.florence_inspector import FlorenceInspector
    from test_api import wait_job

    settings = Settings(data_dir=tmp_path)
    inspector = FlorenceInspector(settings)
    inspector.load = lambda: (_ for _ in ()).throw(AssertionError("Unexpected model load"))
    body = BytesIO()
    image.save(body, format="PNG")
    with TestClient(create_app(settings, inspector)) as client:
        headers = {"Content-Type": "image/png"}
        invalid = client.post("/api/jobs?product=invalid", content=body.getvalue(), headers=headers)
        assert invalid.status_code == 422
        response = client.post("/api/jobs?mode=inspect&product=power_adapter&manufacturer=Anker&model_name=Nano%2020W",
                               content=body.getvalue(), headers=headers)
        job = wait_job(client, response.json()["job_id"])
        assert job["state"] == "completed"
        record = client.get("/api/inspections/" + job["result"]["inspection_id"]).json()
        assert record["result"]["recognition"]["user_confirmed"]
        assert record["result"]["recognition"]["product_name"].startswith("Power adapter")
        assert record["result"]["recognition"]["manufacturer"] == "Anker"
        assert record["result"]["recognition"]["model_name"] == "Nano 20W"
        assert "power adapter supplies electrical power" in record["result"]["recognition"]["product_overview"]
        assert client.get(record["report_url"]).content.startswith(b"%PDF-")
