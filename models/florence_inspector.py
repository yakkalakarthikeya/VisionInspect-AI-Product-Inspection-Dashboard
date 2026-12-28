"""Local Florence-2 product recognition and captioning."""
from threading import Lock
from config import Settings
from models.model_loader import ModelError

# Broad categories used for display, with unknown labels kept as Other.
GROUPS = {
    "Electronics": ("laptop", "computer", "phone", "tablet", "monitor", "keyboard", "mouse",
                    "camera", "television", "tv", "charger", "cable", "headphone", "speaker"),
    "Footwear": ("shoe", "sneaker", "boot", "sandal"),
    "Furniture": ("chair", "table", "desk", "sofa", "cabinet"),
    "Appliances": ("kettle", "refrigerator", "microwave", "toaster", "washer", "fan"),
}
BACKGROUND = {"wall", "floor", "table", "background", "person", "hand", "room", "window"}


def category_for(label):
    label = label.lower()
    for category, terms in GROUPS.items():
        if any(term in label for term in terms):
            return category
    return "Other"


def select_product(detection, caption):
    labels = detection.get("labels", [])
    boxes = detection.get("bboxes", [])
    candidates = []
    for label, box in zip(labels, boxes):
        name = str(label).strip()
        if not name or name.lower() in BACKGROUND or len(box) != 4:
            continue
        x1, y1, x2, y2 = map(float, box)
        area = max(0, x2 - x1) * max(0, y2 - y1)
        # Prefer a recognized product category when several objects are visible.
        candidates.append((category_for(name) != "Other", area, name))
    if not candidates:
        return "Unidentified product", "Other / Unknown", []
    name = max(candidates, key=lambda x: (x[0], x[1]))[2]
    components = list(dict.fromkeys(str(x).strip() for x in labels
        if str(x).strip() and str(x).strip().lower() not in BACKGROUND | {name.lower()}))[:20]
    return name[:200], category_for(name), components


class FlorenceInspector:
    def __init__(self, settings: Settings):
        from models.defect_models import DefectModels
        self.defect_models = DefectModels(settings.vision_device if settings.vision_device != "auto" else "cpu")
        self.settings = settings
        self.status = "Not loaded"
        self._model = None
        self._processor = None
        self._device = None
        self._lock = Lock()

    def load(self):
        with self._lock:
            if self._model is not None:
                return self.status
            from models.vision_cache import configure_vision_cache
            configure_vision_cache(self.settings.data_dir)
            self.status = "Loading Florence-2"
            try:
                import torch
                from transformers import AutoProcessor, Florence2ForConditionalGeneration
                requested = self.settings.vision_device
                if requested == "cuda" and not torch.cuda.is_available():
                    raise RuntimeError("CUDA is unavailable")
                device = "cuda" if requested == "cuda" or (requested == "auto" and torch.cuda.is_available()) else "cpu"
                if device == "cpu":
                    import os
                    torch.set_num_threads(max(1, int(os.getenv("VISION_CPU_THREADS", "4"))))
                dtype = torch.float16 if device == "cuda" else torch.float32
                processor = AutoProcessor.from_pretrained(self.settings.florence_checkpoint,
                    local_files_only=self.settings.local_files_only, trust_remote_code=False)
                model = Florence2ForConditionalGeneration.from_pretrained(self.settings.florence_checkpoint,
                    dtype=dtype, local_files_only=self.settings.local_files_only).to(device).eval()
                self._processor, self._model, self._device = processor, model, device
                self.status = "Florence-2 on " + device
            except Exception as exc:
                self.status = "Load failed"
                raise ModelError("Florence-2 could not load. Check the vision dependencies and model download. " + str(exc)) from exc
            return self.status

    def _task(self, image, task):
        import torch
        with self._lock:
            inputs = self._processor(text=task, images=image, return_tensors="pt")
            inputs = inputs.to(self._device)
            if "pixel_values" in inputs:
                inputs["pixel_values"] = inputs["pixel_values"].to(self._model.dtype)
            with torch.inference_mode():
                output = self._model.generate(**inputs, max_new_tokens=256, num_beams=3, do_sample=False)
            text = self._processor.batch_decode(output, skip_special_tokens=False)[0]
            return self._processor.post_process_generation(text, task=task, image_size=image.size).get(task, {})

    def recognize(self, image):
        from inspection.schemas import Recognition
        self.load()
        detection = self._task(image, "<OD>")
        caption = self._task(image, "<DETAILED_CAPTION>")
        caption = caption if isinstance(caption, str) else str(caption)
        name, category, components = select_product(detection, caption)
        return Recognition(product_name=name, category=category, visible_components=components,
            uncertainty=("Florence-2 caption: " + caption)[:1000] or "Recognition from one image.")
