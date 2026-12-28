from unittest.mock import patch
from config import Settings
from models.model_loader import resolve_checkpoint


def test_offline_local_directory(tmp_path):
    settings = Settings(checkpoint=str(tmp_path), local_files_only=True)
    assert resolve_checkpoint(settings) == str(tmp_path)


def test_offline_hub_snapshot():
    settings = Settings(checkpoint="Qwen/example", local_files_only=True)
    with patch("huggingface_hub.snapshot_download", return_value="cached-snapshot") as download:
        assert resolve_checkpoint(settings) == "cached-snapshot"
    download.assert_called_once_with(repo_id="Qwen/example", local_files_only=True)
