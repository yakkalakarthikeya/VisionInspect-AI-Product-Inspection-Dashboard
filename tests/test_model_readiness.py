import json
from config import Settings
from models.download_progress import download_progress
from models.model_loader import cpu_memory_warning


def test_cpu_preflight():
    settings = Settings()
    assert cpu_memory_warning(settings, False, 1.0)
    assert cpu_memory_warning(settings, False, 16) is None
    assert cpu_memory_warning(settings, True, 1) is None
    assert cpu_memory_warning(Settings(checkpoint="custom/model"), False, 1) is None


def test_cached_download_progress(tmp_path):
    repo = tmp_path / "models--Qwen--example"
    snapshot = repo / "snapshots" / "revision"
    snapshot.mkdir(parents=True)
    (snapshot / "model.safetensors.index.json").write_text(
        json.dumps({"metadata": {"total_size": 100}}), encoding="utf-8")
    (snapshot / "part.safetensors").write_bytes(b"x" * 30)
    blobs = repo / "blobs"
    blobs.mkdir()
    (blobs / "hash.incomplete").write_bytes(b"x" * 20)
    progress = download_progress("Qwen/example", tmp_path)
    assert progress == {"downloaded_bytes": 50, "total_bytes": 100, "percent": 50.0}
    assert download_progress("missing/model", tmp_path) is None


def test_progress_without_index(tmp_path):
    assert download_progress("Qwen/example", tmp_path) is None
