"""Application settings. Environment variables are read when the process starts."""
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from ipaddress import IPv4Interface
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent


def default_florence_checkpoint(data_dir):
    local = Path(data_dir) / ".runtime" / "models" / "Florence-2-base-ft"
    return str(local) if (local / "model.safetensors").is_file() and (local / "config.json").is_file() else "florence-community/Florence-2-base-ft"


def has_cuda_quantization() -> bool:
    """Enable 4-bit by default when the Windows CUDA wheel and bitsandbytes are installed."""
    try:
        return "+cu" in version("torch") and bool(version("bitsandbytes"))
    except PackageNotFoundError:
        return False


@dataclass(frozen=True)
class Settings:
    data_dir: Path = ROOT / "data"
    checkpoint: str = "Qwen/Qwen2.5-VL-3B-Instruct"
    device: str = "auto"
    quantize: bool = False
    gpu_memory_gib: int = 5
    max_pixels: int = 768 * 28 * 28
    max_new_tokens: int = 1200
    local_files_only: bool = False
    allow_low_ram: bool = False
    max_upload_bytes: int = 20 * 1024 * 1024
    vision_backend: str = "clip"
    florence_checkpoint: str = "florence-community/Florence-2-base-ft"
    vision_device: str = "cpu"
    wifi_interface: IPv4Interface | None = None
    wifi_port: int = 8000

    @classmethod
    def from_env(cls):
        device = os.getenv("INSPECT_DEVICE", "auto").lower()
        if device not in {"auto", "cuda", "cpu"}:
            raise ValueError("INSPECT_DEVICE must be auto, cuda or cpu")
        vision_device = os.getenv("VISION_DEVICE", "cpu").lower()
        if vision_device not in {"cpu", "cuda", "auto"}:
            raise ValueError("VISION_DEVICE must be cpu, cuda or auto")
        backend = os.getenv("VISION_BACKEND", "clip").lower()
        if backend not in {"clip", "florence", "qwen"}:
            raise ValueError("VISION_BACKEND must be clip, florence or qwen")
        def positive(name, default):
            value = int(os.getenv(name, str(default)))
            if value <= 0:
                raise ValueError(f"{name} must be positive")
            return value
        def flag(name):
            return os.getenv(name, "0").lower() in {"1", "true", "yes"}
        data_dir = Path(os.getenv("INSPECT_DATA_DIR", str(ROOT / "data"))).resolve()
        wifi_address = os.getenv("INSPECT_WIFI_INTERFACE")
        wifi_interface = IPv4Interface(wifi_address) if wifi_address else None
        wifi_port = positive("INSPECT_WIFI_PORT", cls.wifi_port)
        if wifi_port > 65535:
            raise ValueError("INSPECT_WIFI_PORT must be at most 65535")
        return cls(
            vision_backend=backend,
            vision_device=vision_device,
            florence_checkpoint=os.getenv("FLORENCE_CHECKPOINT", default_florence_checkpoint(data_dir)),
            data_dir=data_dir,
            checkpoint=os.getenv("INSPECT_CHECKPOINT", cls.checkpoint),
            device=device, quantize=(flag("INSPECT_4BIT") if "INSPECT_4BIT" in os.environ
                                     else device != "cpu" and has_cuda_quantization()),
            gpu_memory_gib=positive("INSPECT_GPU_GIB", 5),
            max_pixels=positive("INSPECT_MAX_PIXELS", 768 * 28 * 28),
            max_new_tokens=positive("INSPECT_MAX_NEW_TOKENS", 1200),
            local_files_only=flag("INSPECT_OFFLINE"),
            allow_low_ram=flag("INSPECT_ALLOW_LOW_RAM"),
            wifi_interface=wifi_interface,
            wifi_port=wifi_port,
        )
