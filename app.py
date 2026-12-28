"""Local FastAPI service for the React product inspection dashboard."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from io import BytesIO
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from config import ROOT, Settings
from database.db_manager import DatabaseManager
from inspection.inspection_pipeline import inspect_image
from models.qwen_inspector import QwenInspector
from models.florence_inspector import FlorenceInspector
from inspection.profiles import load_profiles
from inspection.vision_pipeline import inspect_vision_image
from models.download_progress import download_progress
from models.model_loader import runtime_warning
from preprocessing.image_quality import assess_quality
from preprocessing.image_utils import decode_image
from reporting.pdf_generator import generate_pdf
from utils.logging_utils import get_logger

log = get_logger(__name__)
MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}


class JobManager:
    """Serialize model work and keep short-lived progress in memory."""
    def __init__(self, inspector, settings, db):
        self.inspector, self.settings, self.db = inspector, settings, db
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inspection")
        self.lock = Lock()
        self.jobs = {}
        self.active = None

    def submit(self, image, mode, profile_id=None):
        with self.lock:
            if self.active is not None:
                raise HTTPException(409, "The model is busy. Try again when the current job finishes.")
            now = monotonic()
            self.jobs = {key: value for key, value in self.jobs.items() if now - value["updated"] < 1800}
            identifier = uuid4().hex
            self.jobs[identifier] = {"id": identifier, "mode": mode, "state": "queued",
                                     "stage": "Waiting for model", "updated": now, "started": now}
            self.active = identifier
            self.executor.submit(self._run, identifier, image, mode, profile_id)
            return identifier

    def _run(self, identifier, image, mode, profile_id):
        def stage(message):
            with self.lock:
                self.jobs[identifier].update(state="running", stage=message, updated=monotonic())
        try:
            stage("Loading Florence-2 if needed" if isinstance(self.inspector, FlorenceInspector) else "Loading Qwen if needed")
            self.inspector.load()
            if mode == "recognize":
                stage("Identifying product")
                quality = assess_quality(image)
                recognition = self.inspector.recognize(image)
                result = {"recognition": recognition.model_dump(), "quality": quality.model_dump()}
            else:
                if isinstance(self.inspector, FlorenceInspector):
                    inspection = inspect_vision_image(image, self.inspector, self.settings, profile_id, on_stage=stage)
                else:
                    inspection = inspect_image(image, self.inspector, self.settings, on_stage=stage)
                stage("Saving inspection")
                record_id = self.db.save(image, inspection)
                result = {"inspection_id": record_id}
            with self.lock:
                self.jobs[identifier].update(state="completed", stage="Complete", result=result, updated=monotonic())
        except Exception as exc:
            log.exception("Inspection job failed")
            with self.lock:
                self.jobs[identifier].update(state="failed", stage="Failed", error=str(exc)[:500],
                                             updated=monotonic())
        finally:
            with self.lock:
                self.active = None

    def get(self, identifier):
        with self.lock:
            job = self.jobs.get(identifier)
            if job is None:
                raise HTTPException(404, "Job not found or expired.")
            result = {key: value for key, value in job.items() if key not in {"updated", "started"}}
            result["elapsed_seconds"] = round(monotonic() - job["started"], 1)
        if result["state"] == "running" and result["stage"] in {"Loading Qwen if needed", "Loading Florence-2 if needed"}:
            progress = download_progress(self.settings.florence_checkpoint if isinstance(self.inspector, FlorenceInspector) else self.settings.checkpoint)
            if progress and progress["downloaded_bytes"] < progress["total_bytes"]:
                result["progress"] = progress
                result["stage"] = "Downloading model files"
        return result

    def close(self):
        self.executor.shutdown(wait=True)


def create_app(settings=None, inspector=None, db=None):
    settings = settings or Settings.from_env()
    inspector = inspector or (FlorenceInspector(settings) if settings.vision_backend == "florence" else QwenInspector(settings))
    if isinstance(inspector, FlorenceInspector):
        from models.vision_cache import configure_vision_cache
        configure_vision_cache(settings.data_dir)
    db = db or DatabaseManager(settings.data_dir)
    jobs = JobManager(inspector, settings, db)

    @asynccontextmanager
    async def lifespan(_api):
        yield
        jobs.close()

    api = FastAPI(title="Product Inspection API", lifespan=lifespan)
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    api.state.jobs = jobs

    @api.get("/api/health")
    def health():
        vision = isinstance(inspector, FlorenceInspector)
        warning = runtime_warning(settings) if not vision and inspector.status in {"Not loaded", "Load failed"} else None
        profiles, profile_error = [], None
        if vision:
            try:
                profiles = [{"id": p.id, "label": p.label, "yolo": bool(p.yolo_weights),
                             "patchcore": bool(p.patchcore_checkpoint)} for p in load_profiles(settings.data_dir).values()]
            except (ValueError, OSError) as exc:
                profile_error = str(exc)[:300]
        return {"status": "online", "model": settings.florence_checkpoint if vision else settings.checkpoint,
                "engine": "Florence-2" if vision else "Qwen2.5-VL", "model_status": inspector.status,
                "profiles": profiles, "profile_error": profile_error,
                "warning": warning, "blocked": bool(warning and (not settings.allow_low_ram or settings.device == "cuda"))}

    @api.post("/api/jobs", status_code=202)
    async def submit_job(request: Request, mode: Literal["recognize", "inspect"] = "inspect", profile: str | None = None):
        origin = request.headers.get("origin")
        allowed = {"http://localhost:5173", "http://127.0.0.1:5173",
                   "http://localhost:8000", "http://127.0.0.1:8000"}
        if origin and origin not in allowed:
            raise HTTPException(403, "Unrecognized dashboard origin.")
        mime = request.headers.get("content-type", "").split(";")[0].lower()
        if mime not in MIME_TYPES:
            raise HTTPException(415, "Send a JPEG, PNG or WEBP image as the request body.")
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > settings.max_upload_bytes:
                raise HTTPException(413, "Image exceeds the upload size limit.")
            content.extend(chunk)
        try:
            image = await asyncio.to_thread(decode_image, bytes(content), settings.max_upload_bytes)
            quality = await asyncio.to_thread(assess_quality, image)
            if quality.status == "unsuitable":
                raise ValueError("Image is too small to inspect.")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if profile and isinstance(inspector, FlorenceInspector):
            try:
                if profile not in load_profiles(settings.data_dir):
                    raise ValueError("Unknown inspection profile.")
            except (ValueError, OSError) as exc:
                raise HTTPException(422, str(exc)[:300]) from exc
        return {"job_id": jobs.submit(image, mode, profile)}

    @api.get("/api/jobs/{identifier}")
    def job_status(identifier: str):
        return jobs.get(identifier)

    @api.get("/api/inspections")
    def history():
        return db.list_inspections()

    def record(identifier):
        try:
            return db.get(identifier)
        except (KeyError, FileNotFoundError, ValueError) as exc:
            raise HTTPException(404, "Inspection or image not found.") from exc

    @api.get("/api/inspections/{identifier}")
    def get_inspection(identifier: str):
        row, _, result = record(identifier)
        return {"id": row["id"], "created_at": row["created_at"], "result": result.model_dump(mode="json"),
                "image_url": f"/api/inspections/{identifier}/image",
                "report_url": f"/api/inspections/{identifier}/report"}

    @api.get("/api/inspections/{identifier}/image")
    def get_image(identifier: str):
        _, image, _ = record(identifier)
        output = BytesIO()
        image.save(output, format="PNG")
        return Response(output.getvalue(), media_type="image/png")

    @api.get("/api/inspections/{identifier}/report")
    def get_report(identifier: str):
        row, image, result = record(identifier)
        pdf = generate_pdf(identifier, row["created_at"], image, result)
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="inspection-{identifier}.pdf"'})

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        api.mount("/", StaticFiles(directory=dist, html=True), name="dashboard")
    return api


app = create_app()
