import base64
from io import BytesIO
from ipaddress import IPv4Interface
from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient
from app import create_app
from config import Settings
from database.db_manager import DatabaseManager
from conftest import FakeInspector, make_defect


class ApiInspector(FakeInspector):
    status = "Test inspector"

    def load(self):
        return self.status


def png(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def wait_job(client, identifier):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        job = client.get(f"/api/jobs/{identifier}").json()
        if job["state"] in {"completed", "failed"}:
            return job
        sleep(.02)
    raise AssertionError("Job did not finish")


def test_recognition_inspection_and_report(tmp_path, image):
    api = create_app(Settings(data_dir=tmp_path), ApiInspector())
    with TestClient(api) as client:
        assert client.get("/api/health").json()["status"] == "online"
        data = png(image)
        response = client.post("/api/jobs?mode=recognize", content=data, headers={"Content-Type": "image/png"})
        assert response.status_code == 202
        job = wait_job(client, response.json()["job_id"])
        assert job["result"]["recognition"]["product_name"] == "Laptop"
        assert client.get("/api/inspections").json() == []
        response = client.post("/api/jobs?mode=inspect", content=data, headers={"Content-Type": "image/png"})
        job = wait_job(client, response.json()["job_id"])
        assert job["state"] == "completed"
        identifier = job["result"]["inspection_id"]
        record = client.get(f"/api/inspections/{identifier}").json()
        assert record["result"]["assessment"]["grade"] == "Good"
        assert client.get(record["image_url"]).headers["content-type"] == "image/png"
        assert client.get(record["report_url"]).content.startswith(b"%PDF-")
        assert client.get("/api/inspections").json()[0]["id"] == identifier
        assert client.get("/api/inspections/missing").status_code == 404


def test_invalid_requests(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path), ApiInspector())) as client:
        assert client.post("/api/jobs", content=b"x").status_code == 415
        assert client.post("/api/jobs", content=b"x", headers={"Content-Type": "image/png"}).status_code == 422
        assert client.post("/api/jobs", content=b"x", headers={
            "Content-Type": "image/png", "Origin": "https://untrusted.example"}).status_code == 403
        assert client.get("/api/health", headers={"Host": "untrusted.example"}).status_code == 400
        assert client.get("/api/jobs/missing").status_code == 404


def test_second_angle_contributes_damage_and_report(tmp_path, image):
    class SecondAngleDamage(ApiInspector):
        def analyze(self, view, recognition, criteria):
            analysis = super().analyze(view, recognition, criteria)
            defects = [] if view.width == 640 else [
                make_defect(box={"x1": 100, "y1": 100, "x2": 300, "y2": 300})]
            return analysis.model_copy(update={"defects": defects})

    def payload(view):
        return "data:image/png;base64," + base64.b64encode(png(view)).decode()

    with TestClient(create_app(Settings(data_dir=tmp_path), SecondAngleDamage())) as client:
        response = client.post("/api/jobs", json={"images": [payload(image), payload(image.crop((0, 0, 480, 480)))]})
        assert response.status_code == 202
        job = wait_job(client, response.json()["job_id"])
        record = client.get("/api/inspections/" + job["result"]["inspection_id"]).json()
        result = record["result"]
        assert len(result["view_rects"]) == 2
        defect = result["findings"][0]["defect"]
        assert defect["location"].startswith("Angle 2")
        assert defect["box"]["x1"] > 500
        assert client.get(record["report_url"]).content.startswith(b"%PDF-")


def test_wifi_sharing_isolates_local_history_and_each_visitor(tmp_path, image, result):
    wifi = IPv4Interface("192.168.1.10/24")
    origin = f"http://{wifi.ip}:8000"
    existing = DatabaseManager(tmp_path).save(image, result)
    api = create_app(Settings(data_dir=tmp_path, wifi_interface=wifi), ApiInspector())
    guest = TestClient(api, base_url=origin, client=("192.168.1.22", 50000))
    elsewhere = TestClient(api, base_url=origin, client=("192.168.2.22", 50000))
    assert elsewhere.get("/api/health").status_code == 403
    with TestClient(api, base_url=origin, client=("192.168.1.21", 50000)) as visitor:
        response = visitor.get("/api/health")
        assert response.json()["shared"] is True
        assert "HttpOnly" in response.headers["set-cookie"]
        assert "SameSite=strict" in response.headers["set-cookie"]
        assert visitor.get(f"/api/inspections/{existing}/report").status_code == 404
        assert visitor.get("/api/inspections").json() == []
        assert visitor.post("/api/jobs", headers={"Origin": "http://127.0.0.1:8000"}).status_code == 403
        headers = {"Origin": origin, "Content-Type": "image/png"}
        submit = visitor.post("/api/jobs", headers=headers, content=png(image))
        assert submit.status_code == 202
        job_id = submit.json()["job_id"]
        assert guest.get(f"/api/jobs/{job_id}").status_code == 404
        inspection_id = wait_job(visitor, job_id)["result"]["inspection_id"]
        record_url = f"/api/inspections/{inspection_id}"
        assert guest.get("/api/inspections").json() == []
        assert guest.get(record_url).status_code == 404
        assert guest.get(record_url + "/image").status_code == 404
        assert guest.get(record_url + "/report").status_code == 404
        report = visitor.get(record_url + "/report")
        assert report.content.startswith(b"%PDF-")
        assert report.headers["cache-control"] == "private, no-store"


def test_busy_and_failed_job(tmp_path, image):
    started, release = Event(), Event()

    class SlowInspector(ApiInspector):
        def recognize(self, image):
            started.set()
            release.wait(timeout=5)
            raise RuntimeError("Model unavailable")

    with TestClient(create_app(Settings(data_dir=tmp_path), SlowInspector())) as client:
        headers = {"Content-Type": "image/png"}
        data = png(image)
        first = client.post("/api/jobs?mode=recognize", content=data, headers=headers)
        try:
            assert started.wait(timeout=5)
            assert client.post("/api/jobs?mode=recognize", content=data, headers=headers).status_code == 409
        finally:
            release.set()
        assert wait_job(client, first.json()["job_id"])["state"] == "failed"
