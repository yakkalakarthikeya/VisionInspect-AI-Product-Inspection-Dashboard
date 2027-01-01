"""Local FastAPI service for the React product inspection dashboard."""
import asyncio
import base64
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from io import BytesIO
from ipaddress import ip_address
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from config import ROOT, Settings
from database.db_manager import DatabaseManager
from inspection.inspection_pipeline import inspect_image
from inspection.multiple_views import combine_views
from models.qwen_inspector import QwenInspector
from models.florence_inspector import FlorenceInspector
from models.clip_inspector import ClipInspector, confirmed_recognition
from models.product_catalog import CATALOG
from inspection.profiles import load_profiles
from inspection.schemas import Contract, ProductDetails
from inspection.vision_pipeline import inspect_vision_image
from models.download_progress import download_progress
from models.model_loader import runtime_warning
from preprocessing.image_quality import assess_quality
from preprocessing.image_utils import decode_image
from reporting.pdf_generator import generate_pdf
from reporting.summary import report_view
from utils.logging_utils import get_logger

log = get_logger(__name__)
MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
SESSION_COOKIE = "inspection_wifi_session"


class Revision(Contract):
    product: str
    details: ProductDetails
    profile: str | None = None
    label: str | None = None


class Angles(Contract):
    images: list[str]


def decode_angles(body, max_bytes):
    payload = Angles.model_validate_json(body)
    if not 2 <= len(payload.images) <= 4:
        raise ValueError("Choose two to four views of the same product.")
    images = []
    total = 0
    for encoded in payload.images:
        prefix, _, data = encoded.partition(",")
        if prefix not in {f"data:{mime};base64" for mime in MIME_TYPES}:
            raise ValueError("Choose JPEG, PNG or WEBP photos.")
        raw = base64.b64decode(data, validate=True)
        total += len(raw)
        if total > max_bytes:
            raise ValueError("The photos must be under 20 MB combined.")
        photo = decode_image(raw, max_bytes)
        photo.thumbnail((1600, 1600))
        if assess_quality(photo).status == "unsuitable":
            raise ValueError("One of the photos is too small to inspect.")
        images.append(photo)
    return images


def check_origin(request, wifi_origin=None):
    origin = request.headers.get("origin")
    allowed = {"http://localhost:5173", "http://127.0.0.1:5173",
               "http://localhost:8000", "http://127.0.0.1:8000"}
    if wifi_origin:
        allowed = {wifi_origin}
    if origin and origin not in allowed:
        raise HTTPException(403, "Unrecognized dashboard origin.")


async def read_body(request, limit):
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > limit:
            raise HTTPException(413, "Image exceeds the upload size limit.")
        content.extend(chunk)
    return bytes(content)


def is_vision(inspector):
    return isinstance(inspector, (FlorenceInspector, ClipInspector))


class JobManager:
    """Serialize model work and keep short-lived progress in memory."""
    def __init__(self, inspector, settings, db):
        self.inspector, self.settings, self.db = inspector, settings, db
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inspection")
        self.lock = Lock()
        self.jobs = {}
        self.active = None

    def submit(self, image, mode, profile_id=None, recognition_override=None, label_image=None, owner=None):
        with self.lock:
            if self.active is not None:
                raise HTTPException(409, "The model is busy. Try again when the current job finishes.")
            now = monotonic()
            self.jobs = {key: value for key, value in self.jobs.items() if now - value["updated"] < 1800}
            identifier = uuid4().hex
            self.jobs[identifier] = {"id": identifier, "mode": mode, "state": "queued",
                                     "stage": "Waiting for model", "updated": now, "started": now, "owner": owner}
            self.active = identifier
            self.executor.submit(self._run, identifier, image, mode, profile_id, recognition_override, label_image, owner)
            return identifier

    def _run(self, identifier, image, mode, profile_id, recognition_override, label_image, owner):
        def stage(message):
            with self.lock:
                self.jobs[identifier].update(state="running", stage=message, updated=monotonic())
        try:
            if not recognition_override:
                stage("Loading local vision model if needed" if is_vision(self.inspector) else "Loading Qwen if needed")
                self.inspector.load()
            if mode == "recognize":
                stage("Identifying product")
                quality = assess_quality(image)
                recognition = recognition_override or self.inspector.recognize(image)
                result = {"recognition": recognition.model_dump(), "quality": quality.model_dump()}
            else:
                views = image if isinstance(image, list) else [image]
                results = []
                for index, view in enumerate(views):
                    def view_stage(message):
                        stage(f"Angle {index + 1}/{len(views)} · {message}" if len(views) > 1 else message)

                    if is_vision(self.inspector):
                        override = recognition_override
                        if index and not override and results[0].recognition.product_id not in (None, "other"):
                            override = results[0].recognition
                        results.append(inspect_vision_image(
                            view, self.inspector, self.settings, profile_id, on_stage=view_stage,
                            recognition_override=override, label_image=label_image if not index else None))
                    else:
                        results.append(inspect_image(view, self.inspector, self.settings, on_stage=view_stage))
                image, inspection = combine_views(views, results) if len(views) > 1 else (views[0], results[0])
                stage("Saving inspection")
                record_id = self.db.save(image, inspection, owner=owner)
                result = {"inspection_id": record_id}
            with self.lock:
                self.jobs[identifier].update(state="completed", stage="Complete", result=result, updated=monotonic())
        except Exception as exc:
            log.exception("Inspection job failed")
            with self.lock:
                error = "The inspection could not finish. Try again with a clear product photo." if owner else str(exc)[:500]
                self.jobs[identifier].update(state="failed", stage="Failed", error=error,
                                             updated=monotonic())
        finally:
            with self.lock:
                self.active = None

    def get(self, identifier, owner=None):
        with self.lock:
            job = self.jobs.get(identifier)
            if job is None or job["owner"] != owner:
                raise HTTPException(404, "Job not found or expired.")
            result = {key: value for key, value in job.items() if key not in {"updated", "started", "owner"}}
            result["elapsed_seconds"] = round(monotonic() - job["started"], 1)
        if result["state"] == "running" and result["stage"] == "Loading Qwen if needed":
            progress = download_progress(self.settings.florence_checkpoint if isinstance(self.inspector, FlorenceInspector) else self.settings.checkpoint)
            if progress and progress["downloaded_bytes"] < progress["total_bytes"]:
                result["progress"] = progress
                result["stage"] = "Downloading model files"
        return result

    def close(self):
        self.executor.shutdown(wait=True)


def create_app(settings=None, inspector=None, db=None):
    settings = settings or Settings.from_env()
    inspector = inspector or (ClipInspector(settings) if settings.vision_backend == "clip" else
                              FlorenceInspector(settings) if settings.vision_backend == "florence" else QwenInspector(settings))
    if is_vision(inspector):
        from models.vision_cache import configure_vision_cache
        configure_vision_cache(settings.data_dir)
    wifi = settings.wifi_interface
    def wifi_origin(request):
        return f"{request.url.scheme}://{wifi.ip}:{settings.wifi_port}" if wifi else None
    records_dir = settings.data_dir / ".runtime" / "wifi-inspections" if wifi else settings.data_dir
    db = db or DatabaseManager(records_dir)
    jobs = JobManager(inspector, settings, db)

    @asynccontextmanager
    async def lifespan(_api):
        warmup = None
        if isinstance(inspector, ClipInspector):
            async def preload():
                try:
                    await asyncio.to_thread(inspector.load)
                except Exception:
                    log.exception("Local CLIP warm-up failed")
            warmup = asyncio.create_task(preload())
        yield
        if warmup:
            await warmup
        jobs.close()

    api = FastAPI(title="Product Inspection API", lifespan=lifespan,
                  docs_url=None if wifi else "/docs",
                  redoc_url=None if wifi else "/redoc",
                  openapi_url=None if wifi else "/openapi.json")
    api.state.jobs = jobs

    if wifi:
        @api.middleware("http")
        async def wifi_session(request, call_next):
            try:
                client_ip = ip_address(request.client.host) if request.client else None
            except ValueError:
                client_ip = None
            if client_ip is None or client_ip not in wifi.network:
                return Response("Connect to the same local network.", status_code=403)
            if request.url.path != "/" and not request.url.path.startswith("/api/"):
                return await call_next(request)
            https = request.url.scheme == "https"
            cookie_name = f"__Host-{SESSION_COOKIE}" if https else SESSION_COOKIE
            owner = request.cookies.get(cookie_name, "")
            new_session = not re.fullmatch(r"[A-Za-z0-9_-]{32}", owner)
            if new_session:
                owner = token_urlsafe(24)
            request.state.owner = owner
            response = await call_next(request)
            response.headers["Cache-Control"] = "private, no-store"
            if new_session:
                response.set_cookie(cookie_name, owner, secure=https, httponly=True, samesite="strict")
            return response
        api.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=[str(wifi.ip)] if wifi else
                       ["localhost", "127.0.0.1", "testserver"])

    def owner_of(request):
        return request.state.owner if wifi else None

    @api.get("/api/health")
    def health():
        vision = is_vision(inspector)
        warning = runtime_warning(settings) if not vision and inspector.status in {"Not loaded", "Load failed"} else None
        profiles, profile_error = [], None
        if vision:
            try:
                profiles = [{"id": p.id, "label": p.label, "yolo": bool(p.yolo_weights),
                             "patchcore": bool(p.patchcore_checkpoint)} for p in load_profiles(settings.data_dir).values()]
            except (ValueError, OSError) as exc:
                profile_error = str(exc)[:300]
        return {"status": "online", "shared": bool(wifi), "model": ("CLIP ViT-B/32 INT8" if isinstance(inspector, ClipInspector) else
                settings.florence_checkpoint if vision else settings.checkpoint),
                "engine": "CLIP" if isinstance(inspector, ClipInspector) else "Florence-2" if vision else "Qwen2.5-VL",
                "model_status": inspector.status,
                "profiles": profiles, "profile_error": ("Inspection profile unavailable." if profile_error and wifi else profile_error),
                "warning": warning, "blocked": bool(warning and (not settings.allow_low_ram or settings.device == "cuda"))}

    @api.get("/api/products")
    def products():
        return [{"id": key, "label": value[0]} for key, value in CATALOG.items() if key != "other"]

    @api.post("/api/jobs", status_code=202)
    async def submit_job(request: Request, mode: Literal["recognize", "inspect"] = "inspect",
                         profile: str | None = None, product: str | None = None,
                         manufacturer: str | None = None, model_name: str | None = None):
        check_origin(request, wifi_origin(request))
        override = None
        if product:
            if not is_vision(inspector):
                raise HTTPException(422, "Product selection requires a vision backend.")
            try:
                override = confirmed_recognition(product, manufacturer, model_name)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        mime = request.headers.get("content-type", "").split(";")[0].lower()
        multi_view = mime == "application/json" and mode == "inspect"
        if mime not in MIME_TYPES and not multi_view:
            raise HTTPException(415, "Send a JPEG, PNG or WEBP image as the request body.")
        limit = settings.max_upload_bytes
        content = await read_body(request, 4 * ((limit + 2) // 3) + 4096 if multi_view else limit)
        try:
            if multi_view:
                image = await asyncio.to_thread(decode_angles, content, limit)
            else:
                image = await asyncio.to_thread(decode_image, content, limit)
                quality = await asyncio.to_thread(assess_quality, image)
                if quality.status == "unsuitable":
                    raise ValueError("Image is too small to inspect.")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if profile and is_vision(inspector):
            try:
                if profile not in load_profiles(settings.data_dir):
                    raise ValueError("Unknown inspection profile.")
            except (ValueError, OSError) as exc:
                raise HTTPException(422, str(exc)[:300]) from exc
        return {"job_id": jobs.submit(image, mode, profile, override, owner=owner_of(request))}

    @api.get("/api/jobs/{identifier}")
    def job_status(identifier: str, request: Request):
        return jobs.get(identifier, owner=owner_of(request))

    @api.get("/api/inspections")
    def history(request: Request):
        return db.list_inspections(owner=owner_of(request))

    def record(identifier, owner):
        try:
            return db.get(identifier, owner=owner)
        except (KeyError, FileNotFoundError, ValueError) as exc:
            raise HTTPException(404, "Inspection or image not found.") from exc

    @api.get("/api/inspections/{identifier}")
    def get_inspection(identifier: str, request: Request):
        row, _, result = record(identifier, owner_of(request))
        return {"id": row["id"], "created_at": row["created_at"], "result": result.model_dump(mode="json"),
                "report": report_view(result),
                "image_url": f"/api/inspections/{identifier}/image",
                "report_url": f"/api/inspections/{identifier}/report"}

    @api.post("/api/inspections/{identifier}/revise", status_code=202)
    async def revise(identifier: str, request: Request):
        """Rerun the original product photo. A label close-up is only used for OCR."""
        check_origin(request, wifi_origin(request))
        if not is_vision(inspector):
            raise HTTPException(422, "Product revision requires a vision backend.")
        body = await read_body(request, 4 * ((settings.max_upload_bytes + 2) // 3) + 16384)
        try:
            revision = Revision.model_validate_json(body)
        except ValueError as exc:
            raise HTTPException(422, "Invalid product details or label. Check the field lengths.") from exc
        owner = owner_of(request)
        _, image, previous = await asyncio.to_thread(record, identifier, owner)
        label = None
        try:
            if revision.profile and revision.profile not in load_profiles(settings.data_dir):
                raise ValueError("Unknown inspection profile.")
            rec = confirmed_recognition(revision.product)
            if revision.label:
                prefix, _, data = revision.label.partition(",")
                if prefix not in {f"data:{mime};base64" for mime in MIME_TYPES}:
                    raise ValueError("Choose a JPEG, PNG or WEBP label photo.")
                label = await asyncio.to_thread(decode_image, base64.b64decode(data, validate=True),
                                                settings.max_upload_bytes)
                if min(label.size) < 64:
                    raise ValueError("The label image is too small to read.")
        except ValueError as exc:
            raise HTTPException(422, str(exc)[:200]) from exc
        original = previous.recognition
        if revision.product == report_view(previous)["product_id"]:
            rec.label_status = original.label_status
            for field in ProductDetails.model_fields:
                value = getattr(original, field)
                source = original.sources.get(field, "User entry")
                if value:
                    setattr(rec, field, value)
                    rec.sources[field] = source
        for field, value in revision.details.model_dump(exclude_unset=True).items():
            setattr(rec, field, value or None)
            if value:
                rec.sources[field] = "User entry"
            else:
                rec.sources.pop(field, None)
        views = [image.crop((x, y, x+w, y+h)) for x, y, w, h in previous.view_rects]
        return {"job_id": jobs.submit(views or image, "inspect", revision.profile, rec, label, owner=owner)}

    @api.get("/api/inspections/{identifier}/image")
    def get_image(identifier: str, request: Request):
        _, image, _ = record(identifier, owner_of(request))
        output = BytesIO()
        image.save(output, format="PNG")
        return Response(output.getvalue(), media_type="image/png")

    @api.get("/api/inspections/{identifier}/report")
    def get_report(identifier: str, request: Request):
        row, image, result = record(identifier, owner_of(request))
        pdf = generate_pdf(identifier, row["created_at"], image, result)
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="inspection-{identifier}.pdf"'})

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        api.mount("/", StaticFiles(directory=dist, html=True), name="dashboard")
    return api


app = create_app()
