"""Lazy Qwen loading. Importing the application does not load model weights."""
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from config import Settings
from utils.logging_utils import get_logger

log = get_logger(__name__)


class ModelError(RuntimeError):
    pass


def cpu_memory_warning(settings: Settings, use_cuda: bool, available_gib=None) -> str | None:
    """Conservative preflight for the default checkpoint's float32 CPU load."""
    if use_cuda or settings.checkpoint != "Qwen/Qwen2.5-VL-3B-Instruct":
        return None
    if available_gib is None:
        import psutil
        available_gib = psutil.virtual_memory().available / 1024**3
    if available_gib < 15:
        return (f"Only {available_gib:.1f} GiB of system RAM is available. The default Qwen 3B "
                "CPU load may need about 15 GiB or more. Install a CUDA PyTorch build and use "
                "a compatible memory-saving configuration, or free RAM before retrying.")
    return None


def runtime_warning(settings: Settings) -> str | None:
    try:
        torch_version = version("torch")
    except PackageNotFoundError:
        return "PyTorch is not installed in the backend environment."
    cpu_build = "+cpu" in torch_version
    if settings.device == "cuda" and cpu_build:
        return "CUDA was requested, but this environment has a CPU-only PyTorch build."
    if settings.device == "cpu" or cpu_build:
        return cpu_memory_warning(settings, False)
    return None


@dataclass
class LoadedModel:
    model: object
    processor: object
    input_device: str
    description: str


def resolve_checkpoint(settings: Settings) -> str:
    """Use a local snapshot directory for offline loading, including processor files."""
    checkpoint = settings.checkpoint
    if settings.local_files_only and not Path(checkpoint).is_dir():
        from huggingface_hub import snapshot_download
        return snapshot_download(repo_id=checkpoint, local_files_only=True)
    return checkpoint


def load_qwen(settings: Settings) -> LoadedModel:
    try:
        warning = runtime_warning(settings)
        if warning and (not settings.allow_low_ram or settings.device == "cuda"):
            raise ModelError(warning + " Loading was stopped before downloading the checkpoint. "
                             "Use INSPECT_ALLOW_LOW_RAM=1 only to override the RAM check.")
        import torch
        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
        from accelerate.utils import get_max_memory

        cuda = torch.cuda.is_available()
        if settings.device == "cuda" and not cuda:
            raise ModelError("CUDA was requested but PyTorch cannot access a CUDA GPU.")
        use_cuda = cuda and settings.device != "cpu"
        warning = cpu_memory_warning(settings, use_cuda)
        if warning and not settings.allow_low_ram:
            raise ModelError(warning + " Loading was stopped before downloading the checkpoint. "
                             "Set INSPECT_ALLOW_LOW_RAM=1 only to attempt loading anyway.")
        checkpoint = resolve_checkpoint(settings)
        if settings.quantize and not use_cuda:
            raise ModelError("4-bit loading requires a compatible CUDA GPU.")
        kwargs = {"local_files_only": settings.local_files_only, "torch_dtype": torch.float16 if use_cuda else torch.float32,
                  "low_cpu_mem_usage": True}
        if settings.quantize:
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True)
            kwargs["device_map"] = {"": 0}
        elif use_cuda:
            memory = get_max_memory()
            memory[0] = min(memory.get(0, settings.gpu_memory_gib * 1024**3),
                            settings.gpu_memory_gib * 1024**3)
            kwargs.update(device_map="auto", max_memory=memory)
        else:
            kwargs["device_map"] = {"": "cpu"}
        log.info("Loading %s, CUDA=%s, 4-bit=%s", settings.checkpoint, use_cuda, settings.quantize)
        processor = AutoProcessor.from_pretrained(checkpoint, max_pixels=settings.max_pixels,
                                                  local_files_only=settings.local_files_only)
        model = Qwen2_5_VLForConditionalGeneration.from_pretrained(checkpoint, **kwargs)
        model.eval()
        mapping = getattr(model, "hf_device_map", {})
        description = "CUDA with automatic placement" if use_cuda else "CPU float32"
        if settings.quantize:
            description = "CUDA 4-bit NF4"
        elif use_cuda and "cpu" in mapping.values():
            description += " and CPU offload"
        return LoadedModel(model, processor, "cuda:0" if use_cuda else "cpu", description)
    except ModelError:
        raise
    except Exception as exc:
        log.exception("Qwen initialization failed")
        raise ModelError("Qwen could not be loaded. Check the checkpoint, available RAM/VRAM, "
                         "PyTorch installation and model setup in the README. " + str(exc)) from exc
