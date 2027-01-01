import base64
from types import SimpleNamespace

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image, ImageDraw
import pytest

from app import create_app
from config import Settings
from database.db_manager import DatabaseManager
from inspection import product_label
from inspection.profiles import Profile
from inspection.vision_pipeline import inspect_vision_image
from models.clip_inspector import confirmed_recognition
from models.damage_screen import ALL_CHECKS, GLASS, SEPARATION, radial_damage, screen
from models.florence_inspector import FlorenceInspector
from reporting.summary import report_view
from reporting.pdf_generator import generate_pdf
from test_api import png, wait_job
from test_vision_pipeline import profile_file


def test_origin_is_never_guessed_from_company_or_assembly():
    parse = product_label.parse_lines
    assert parse([("Brand: Contoso", .99), ("Designed in Italy", .98), ("Assembled in France", .99),
                  ("Made in Taiwan", .5), ("Made in Notaland", .99)]) == {"brand": "Contoso"}
    assert "made_in" not in parse([("Made in India", .99), ("Made in Brazil", .99)])
    assert parse([("Manufacturer: Example Ltd", .97), ("Made in India", .99), ("Model: X-21", .93),
                  ("MFG Date: 2025-05", .97), ("Batch: 102", .98), ("Output: 5V 2A", .92)]) == {
        "manufacturer": "Example Ltd", "made_in": "India", "model_name": "X-21",
        "manufactured_on": "2025-05", "batch": "102", "specifications": "Output: 5V 2A"}


def test_label_fields_split_across_boxes_and_multiple_closeups(image, monkeypatch):
    def row(x, y, text):
        return ([[x, y], [x+95, y], [x+95, y+20], [x, y+20]], text, .96)
    lines = product_label.label_lines([row(0, 0, "Made in"), row(100, 0, "India"),
        row(0, 40, "Model name:"), row(100, 40, "K-11"), row(110, 80, "France")])
    first = product_label.parse_lines(lines)
    assert first == {"made_in": "India", "model_name": "K-11"}
    labels = iter([first, {"model_name": "K-12", "batch": "X44"}])
    monkeypatch.setattr(product_label, "scan", lambda *_: next(labels))
    rec = product_label.enrich(confirmed_recognition("phone"), image, image)
    rec = product_label.enrich(rec, image, image)
    assert (rec.made_in, rec.model_name, rec.batch) == ("India", "K-12", "X44")


def test_missing_ocr_does_not_erase_manual_metadata(image, monkeypatch):
    def missing(*_):
        raise ImportError()
    monkeypatch.setattr(product_label, "scan", missing)
    rec = product_label.enrich(confirmed_recognition("phone", "Manual Ltd"), image)
    assert rec.label_status == "unavailable"
    assert rec.manufacturer == "Manual Ltd" and rec.sources["manufacturer"] == "User entry"


def test_profile_matching_does_not_confuse_unrelated_substrings():
    assert not Profile(id="table", label="Table", match_terms=["table"]).matches(confirmed_recognition("tablet"))
    assert Profile(id="adapter", label="Adapter", match_terms=["adapter"]).matches(confirmed_recognition("power_adapter"))
    assert Profile(id="adaptor", label="Adaptor", match_terms=["adaptor"]).matches(confirmed_recognition("power_adapter"))


def test_screen_evidence_rejects_grids_and_locates_radial_lines():
    picture = Image.new("RGB", (500, 440), "black")
    draw = ImageDraw.Draw(picture)
    for pos in range(10, 420, 20):
        draw.line((0, pos, 500, pos), "gray")
        draw.line((pos, 0, pos, 440), "gray")
    assert radial_damage(picture) is None
    picture = Image.new("RGB", (500, 440), "black")
    draw = ImageDraw.Draw(picture)
    for theta in np.arange(.2, 6.25, np.pi / 11):
        draw.line((330, 140, 330+95*np.cos(theta), 140+95*np.sin(theta)), "white", width=2)
    box = radial_damage(picture)
    assert box.x1 < 660 < box.x2 and box.y1 < 318 < box.y2


def test_phone_screening_keeps_separate_glass_and_assembly_findings(image):
    features = np.tile([[.30, 0], [.27, 0]], (len(ALL_CHECKS), 1))
    for check in (GLASS, SEPARATION):
        features[2 * ALL_CHECKS.index(check) + 1, 0] = .34
    status, findings, _ = screen(image, confirmed_recognition("phone"),
                                 lambda _: np.array([1., 0.]), features)
    assert status == "flagged"
    assert [f.defect.name for f in findings] == ["Possible detached screen assembly", "Possible cracked glass"]
    assert all(f.verdict == "uncertain" for f in findings)


@pytest.mark.parametrize("positive", [True, False])
def test_fallback_is_explicit_and_cannot_assign_grade(image, tmp_path, monkeypatch, positive):
    monkeypatch.setattr(product_label, "scan", lambda *_: {})
    features = np.zeros((len(ALL_CHECKS)*2, 2))
    features[::2, 0] = .28
    features[1::2, 0] = .32 if positive else .24
    inspector = SimpleNamespace(defect_models=None, recognize=lambda _: confirmed_recognition("usb_cable"),
        screen_damage=lambda im, rec: screen(im, rec, lambda _: np.array([1., 0.]), features))
    result = inspect_vision_image(image, inspector, Settings(data_dir=tmp_path))
    assert not result.analysis.complete
    assert result.assessment.grade == "Insufficient Evidence"
    assert result.screening == ("flagged" if positive else "no_signal")
    assert report_view(result)["possible"] == int(positive)
    assert report_view(result)["supported"] == 0
    assert report_view(result)["grade"] == "Ungraded"
    assert generate_pdf("report", "2026-12-28", image, result).startswith(b"%PDF-")


def test_empty_detector_cannot_overrule_a_preliminary_finding(tmp_path, image, monkeypatch):
    monkeypatch.setattr(product_label, "scan", lambda *_: {})
    profile_file(tmp_path, match_terms=["cable"], patchcore_checkpoint=None)
    features = np.tile([[.28, 0], [.32, 0]], (len(ALL_CHECKS), 1))
    inspector = SimpleNamespace(defect_models=SimpleNamespace(detect=lambda *_: []),
        recognize=lambda _: confirmed_recognition("usb_cable"),
        screen_damage=lambda im, rec: screen(im, rec, lambda _: np.array([1., 0.]), features))
    result = inspect_vision_image(image, inspector, Settings(data_dir=tmp_path))
    assert result.model_config_used["yolo_ran"]
    assert result.screening == "flagged" and report_view(result)["grade"] == "Ungraded"
    assert result.findings[0].verdict == "uncertain"


def test_label_revision_checks_original_and_preserves_history(tmp_path, image, result, monkeypatch):
    settings = Settings(data_dir=tmp_path)
    db = DatabaseManager(tmp_path)
    previous = db.save(image, result)
    seen = []
    def fake_scan(photo, closeup):
        seen.append((photo.size, closeup))
        return {"manufacturer": "Read Ltd", "made_in": "Vietnam", "brand": "Label brand"}
    monkeypatch.setattr(product_label, "scan", fake_scan)
    label = base64.b64encode(png(Image.new("RGB", (240, 120)))).decode()
    payload = {"label": "data:image/png;base64," + label, "product": "laptop", "details": {"brand": "My correction"}}
    with TestClient(create_app(settings, FlorenceInspector(settings), db)) as client:
        url = f"/api/inspections/{previous}/revise"
        assert client.post(url, json=payload, headers={"Origin": "https://unknown.example"}).status_code == 403
        assert client.post(url, json={**payload, "product": "unknown"}).status_code == 422
        assert client.post(url, json={**payload, "label": "data:image/png;base64,???!"}).status_code == 422
        assert client.post(url, json={**payload, "details": {"made_in": "x"*121}}).status_code == 422
        resp = client.post(url, json=payload)
        assert resp.status_code == 202
        job = wait_job(client, resp.json()["job_id"])
        new_id = job["result"]["inspection_id"]
        rec = client.get("/api/inspections/" + new_id).json()
        assert rec["result"]["recognition"]["made_in"] == "Vietnam"
        assert rec["result"]["recognition"]["brand"] == "My correction"
        assert rec["result"]["recognition"]["sources"]["brand"] == "User entry"
        assert rec["result"]["recognition"]["sources"]["manufacturer"] == "Label photo"
        assert seen == [((240, 120), True)]
        assert db.get(new_id)[1].size == image.size
        assert db.get(previous)[2] == result
        assert client.get(rec["report_url"]).content.startswith(b"%PDF-")
