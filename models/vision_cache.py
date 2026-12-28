"""Keep model and library caches in the local workspace by default."""
import os
from pathlib import Path


def configure_vision_cache(data_dir):
    threads = os.getenv("VISION_CPU_THREADS", "4")
    os.environ.setdefault("OMP_NUM_THREADS", threads)
    os.environ.setdefault("MKL_NUM_THREADS", threads)
    root = Path(data_dir).resolve() / ".runtime"
    for key, folder in (("YOLO_CONFIG_DIR", "ultralytics"), ("MPLCONFIGDIR", "matplotlib"),
                        ("TORCH_HOME", "torch"), ("HF_HOME", "huggingface")):
        if key not in os.environ:
            path = root / folder
            path.mkdir(parents=True, exist_ok=True)
            os.environ[key] = str(path)
