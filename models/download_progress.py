"""Best-effort local Hugging Face weight-cache progress, without network requests."""
import json
from pathlib import Path
import re


def download_progress(checkpoint: str, cache_dir: Path | None = None) -> dict | None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", checkpoint):
        return None
    if cache_dir is None:
        from huggingface_hub.constants import HF_HUB_CACHE
        cache_dir = Path(HF_HUB_CACHE)
    repo = cache_dir / ("models--" + checkpoint.replace("/", "--"))
    try:
        indexes = list((repo / "snapshots").glob("*/model.safetensors.index.json"))
        if not indexes:
            return None
        index = max(indexes, key=lambda p: p.stat().st_mtime)
        total = int(json.loads(index.read_text(encoding="utf-8"))["metadata"]["total_size"])
        if total <= 0:
            return None
        complete = sum(p.stat().st_size for p in index.parent.glob("*.safetensors") if p.is_file())
        partial = sum(p.stat().st_size for p in (repo / "blobs").glob("*.incomplete") if p.is_file())
        downloaded = min(total, complete + partial)
        return {"downloaded_bytes": downloaded, "total_bytes": total,
                "percent": round(100 * downloaded / total, 1)}
    except (OSError, ValueError, KeyError, TypeError):
        return None
