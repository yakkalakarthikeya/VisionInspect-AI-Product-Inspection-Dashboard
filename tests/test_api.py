from io import BytesIO
from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient
from app import create_app
from config import Settings
from conftest import FakeInspector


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
