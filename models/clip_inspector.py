"""Fast, local zero-shot product suggestions using quantized CLIP encoders."""
import hashlib
import json
from threading import Lock

import numpy as np
from PIL import Image

from inspection.schemas import ProductCandidate, Recognition
from models.defect_models import DefectModels
from models.model_loader import ModelError
from models.product_catalog import CATALOG, overview_for
from models import damage_screen

MODEL_REVISION = "6ef1ebc8b0766a7a8d11b146462c99cdf74dd22d"


def confirmed_recognition(product_id, manufacturer=None, model_name=None):
    if product_id not in CATALOG or product_id == "other":
        raise ValueError("Unknown product selection.")
    label, category, _ = CATALOG[product_id]
    manufacturer = str(manufacturer or "").strip() or None
    model_name = str(model_name or "").strip() or None
    if manufacturer and len(manufacturer) > 120:
        raise ValueError("Company name must be 120 characters or less.")
    if model_name and len(model_name) > 120:
        raise ValueError("Model number must be 120 characters or less.")
    return Recognition(product_name=label, category=category, visible_components=[],
        uncertainty="Product type selected by the user. Visual condition still requires inspection.",
        method="User selected", user_confirmed=True, manufacturer=manufacturer, model_name=model_name,
        product_id=product_id, product_overview=overview_for(product_id),
        sources={k: "User entry" for k, v in (("manufacturer", manufacturer), ("model_name", model_name)) if v})


def image_tensor(image):
    # Preserve the whole product, including plug pins near the image edges.
    scale = 224 / max(image.size)
    resized = image.resize(tuple(max(1, round(v * scale)) for v in image.size), Image.Resampling.BICUBIC).convert("RGB")
    canvas = Image.new("RGB", (224, 224), (123, 117, 104))
    canvas.paste(resized, ((224 - resized.width) // 2, (224 - resized.height) // 2))
    pixels = np.asarray(canvas, dtype=np.float32) / 255
    pixels = (pixels - np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)) / np.array(
        [0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
    return pixels.transpose(2, 0, 1)[None].copy()


def normalize(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-12)


def embedding(session, inputs, preferred):
    outputs = session.run(None, {item.name: inputs[item.name] for item in session.get_inputs()})
    names = [item.name for item in session.get_outputs()]
    for name, output in zip(names, outputs):
        if name == preferred:
            return np.asarray(output)
    # Some exported models call the projected output pooler_output.
    for name, output in zip(names, outputs):
        if name == "pooler_output" and output.ndim == 2 and output.shape[-1] == 512:
            return np.asarray(output)
    raise ModelError(f"CLIP export has unexpected outputs: {names}")


class ClipInspector:
    def __init__(self, settings):
        self.settings = settings
        self.defect_models = DefectModels(settings.vision_device if settings.vision_device != "auto" else "cpu")
        self.status = "Not loaded"
        self._lock = Lock()
        self._vision = None
        self._features = None
        self._ids = list(CATALOG)

    def load(self):
        with self._lock:
            if self._vision is not None:
                return self.status
            folder = self.settings.data_dir / ".runtime" / "models" / "clip-int8"
            required = [folder / "onnx" / "vision_model_quantized.onnx",
                        folder / "onnx" / "text_model_quantized.onnx", folder / "tokenizer.json"]
            if not all(path.is_file() for path in required):
                self.status = "Model setup required"
                raise ModelError("CLIP files are missing. Run python -m scripts.download_clip from the project directory.")
            self.status = "Loading local CLIP"
            try:
                import os
                import onnxruntime as ort
                from tokenizers import Tokenizer
                options = ort.SessionOptions()
                options.intra_op_num_threads = max(1, int(os.getenv("VISION_CPU_THREADS", "4")))
                options.inter_op_num_threads = 1
                def session(path):
                    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
                prompts = [[f"a photo of a {CATALOG[key][2]}.",
                            f"a close-up photo of a {CATALOG[key][2]}."] for key in self._ids]
                prompts.extend(damage_screen.prompts())
                fingerprint = hashlib.sha256(json.dumps([MODEL_REVISION, prompts]).encode()).hexdigest()[:16]
                cache = folder / f"catalog-{fingerprint}.npy"
                if cache.exists():
                    features = np.load(cache, allow_pickle=False)
                else:
                    tokenizer = Tokenizer.from_file(str(required[2]))
                    tokenizer.enable_truncation(max_length=77)
                    tokenizer.enable_padding(length=77, pad_id=49407, pad_token="<|endoftext|>")
                    text = session(required[1])
                    flat = [prompt for group in prompts for prompt in group]
                    vectors = []
                    for start in range(0, len(flat), 16):
                        encoded = tokenizer.encode_batch(flat[start:start + 16])
                        ids = np.asarray([e.ids for e in encoded], dtype=np.int64)
                        mask = np.asarray([e.attention_mask for e in encoded], dtype=np.int64)
                        vectors.append(embedding(text, {"input_ids": ids, "attention_mask": mask,
                            "position_ids": np.broadcast_to(np.arange(ids.shape[1]), ids.shape).copy()}, "text_embeds"))
                    features = normalize(normalize(np.concatenate(vectors)).reshape(len(prompts), 2, -1).mean(axis=1))
                    np.save(cache, features)
                    del text
                vision = session(required[0])
                self._features = features[:len(self._ids)]
                self._damage_features = features[len(self._ids):]
                self._vision = vision
                self.status = "CLIP on CPU"
            except Exception as exc:
                self.status = "Load failed"
                raise ModelError("Local CLIP could not load. Check the model files and dependencies. " + str(exc)) from exc
            return self.status

    def _encode(self, image):
        self.load()
        pixels = image_tensor(image)
        with self._lock:
            # Product identification and damage screening both use the original view.
            cached = getattr(self, "_last_encoding", None)
            if cached is not None and np.array_equal(pixels, cached[0]):
                return cached[1]
            vector = normalize(embedding(self._vision, {"pixel_values": pixels}, "image_embeds"))[0]
            self._last_encoding = (pixels, vector)
            return vector

    def screen_damage(self, image, recognition):
        # Revisions can supply a confirmed product without calling recognize first.
        self.load()
        return damage_screen.screen(image, recognition, self._encode, self._damage_features)

    def recognize(self, image):
        scores = self._encode(image) @ self._features.T
        order = np.argsort(scores)[::-1][:5]
        candidates = [ProductCandidate(id=self._ids[i], label=CATALOG[self._ids[i]][0],
                                       similarity=round(float(scores[i]), 4)) for i in order]
        best = candidates[0]
        label, category, _ = CATALOG[best.id]
        return Recognition(product_name=label, category=category, visible_components=[],
            uncertainty="CLIP ranks a fixed product catalog. Similarity is not a calibrated confidence score. Confirm the product if needed.",
            candidates=candidates, needs_confirmation=True, method="CLIP catalog match",
            product_id=best.id, product_overview=overview_for(best.id))
