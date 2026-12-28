"""Adapters for locally trained YOLO and Anomalib PatchCore checkpoints."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import base64
import numpy as np
from PIL import Image


def restore_anomaly_map(anomaly_map, pre_processor):
    """Map the standard Resize/CenterCrop transform back to the full image."""
    transforms = getattr(getattr(pre_processor, "transform", None), "transforms", [])
    resize = next((t for t in transforms if type(t).__name__ == "Resize"), None)
    crop = next((t for t in transforms if type(t).__name__ == "CenterCrop"), None)
    if resize is None or crop is None:
        raise ValueError("Unsupported PatchCore preprocessing for heatmap alignment.")
    resized = getattr(resize, "size", None)
    cropped = getattr(crop, "size", None)
    if not isinstance(resized, (tuple, list)) or not isinstance(cropped, (tuple, list)) or len(resized) != 2 or len(cropped) != 2:
        raise ValueError("Unsupported PatchCore resize or crop dimensions.")
    height, width = map(int, resized)
    crop_h, crop_w = map(int, cropped)
    if not (0 < crop_h <= height and 0 < crop_w <= width):
        raise ValueError("Invalid PatchCore crop dimensions.")
    values = np.asarray(anomaly_map, dtype=np.float32).squeeze()
    if values.ndim != 2:
        raise ValueError("Invalid PatchCore anomaly map.")
    patch = Image.fromarray(values).resize((crop_w, crop_h), Image.Resampling.BILINEAR)
    canvas = np.zeros((height, width), dtype=np.float32)
    top, left = (height - crop_h) // 2, (width - crop_w) // 2
    canvas[top:top + crop_h, left:left + crop_w] = np.asarray(patch)
    return canvas


def anomaly_overlay(image, anomaly_map, threshold):
    values = np.asarray(anomaly_map, dtype=np.float32).squeeze()
    if values.ndim != 2 or not np.isfinite(values).all():
        raise ValueError("PatchCore returned an invalid anomaly map.")
    base = image.copy().convert("RGB")
    base.thumbnail((640, 640))
    heat = Image.fromarray(values, mode="F").resize(base.size, Image.Resampling.BILINEAR)
    strength = np.clip(np.asarray(heat) / threshold, 0, 1)
    pixels = np.asarray(base).astype(np.float32)
    alpha = (strength * 0.65)[..., None]
    red = np.zeros_like(pixels)
    red[..., 0] = 255
    blended = np.clip(pixels * (1 - alpha) + red * alpha, 0, 255).astype(np.uint8)
    out = BytesIO()
    Image.fromarray(blended).save(out, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


class DefectModels:
    def __init__(self, device="cpu"):
        self.device = device
        self._yolo = {}
        self._patchcore = {}

    def detect(self, image, weights, confidence):
        path = Path(weights).resolve()
        if not path.is_file():
            raise ValueError("YOLO weights file does not exist.")
        if path not in self._yolo:
            from ultralytics import YOLO
            self._yolo[path] = YOLO(str(path))
        result = self._yolo[path].predict(source=image, conf=confidence, device=self.device,
                                         verbose=False, save=False, max_det=20)[0]
        detections = []
        if result.boxes is None:
            return detections
        w, h = image.size
        for box, score, cls in zip(result.boxes.xyxy.cpu().tolist(),
                                   result.boxes.conf.cpu().tolist(), result.boxes.cls.cpu().tolist()):
            x1, y1, x2, y2 = box
            coords = [max(0, min(1000, round(v))) for v in
                      (x1 / w * 1000, y1 / h * 1000, x2 / w * 1000, y2 / h * 1000)]
            if coords[0] >= coords[2] or coords[1] >= coords[3]:
                continue
            detections.append((str(result.names[int(cls)]), float(score), coords))
        return detections[:20]

    def anomaly(self, image, checkpoint):
        path = Path(checkpoint).resolve()
        if not path.is_file():
            raise ValueError("PatchCore checkpoint does not exist.")
        if path not in self._patchcore:
            from anomalib.models import Patchcore
            self._patchcore[path] = Patchcore.load_from_checkpoint(str(path), map_location="cpu")
        from models.patchcore_engine import make_patchcore_engine
        engine = make_patchcore_engine(accelerator="cpu" if self.device == "cpu" else "gpu", devices=1,
                        logger=False, enable_progress_bar=False, enable_checkpointing=False)
        with TemporaryDirectory(prefix="product-inspection-") as folder:
            file = Path(folder) / "image.png"
            image.save(file)
            predictions = engine.predict(model=self._patchcore[path], data_path=file, return_predictions=True)
        if not predictions:
            raise ValueError("PatchCore returned no prediction.")
        prediction = predictions[0]
        score = float(prediction.pred_score.detach().cpu().reshape(-1)[0])
        heat = prediction.anomaly_map.detach().float().cpu().numpy().squeeze()
        if not np.isfinite(score):
            raise ValueError("PatchCore returned an invalid score.")
        return score, restore_anomaly_map(heat, self._patchcore[path].pre_processor)
